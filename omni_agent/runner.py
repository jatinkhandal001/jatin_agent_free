"""Detect how a project starts, run it locally and report its address."""
import hashlib
import json
import os
import queue
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

from .config import APP_DIR

URL = re.compile(r"https?://(?:localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1?\]):\d+[^\s\"'<>\x1b]*")
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
PRIVATE = re.compile(r"(?i)(api_?key|secret|token|passw|_model$|_base_url$|^custom_instructions$)")


def clean_env():
    """The project being run must not inherit this app's API keys."""
    env = {k: v for k, v in os.environ.items() if not PRIVATE.search(k)}
    env.update(PYTHONUNBUFFERED="1", BROWSER="none")
    return env


def python_exe():
    if not getattr(sys, "frozen", False):
        return sys.executable
    return shutil.which("python") or shutil.which("python3") or shutil.which("py")


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _read(path):
    try:
        return path.read_text("utf-8", errors="replace")[:200_000]
    except OSError:
        return ""


def project_dir(root):
    """ZIPs often wrap everything in one folder; step into it."""
    root = Path(root).resolve()
    for _ in range(3):
        items = [p for p in root.iterdir() if p.name not in {".omni_backup", "__MACOSX"}]
        if len(items) != 1 or not items[0].is_dir():
            break
        root = items[0]
    return root


def _plan(kind, label, cwd, command=None, install=(), port=None, web=True, note=""):
    return {"kind": kind, "label": label, "cwd": Path(cwd), "command": command,
            "install": list(install), "port": port, "web": web, "note": note}


def _node(folder, port):
    try:
        package = json.loads(_read(folder / "package.json"))
        scripts = package.get("scripts", {})
    except (ValueError, AttributeError):
        return _plan("none", "package.json is not valid JSON", folder)
    name = next((s for s in ("dev", "start", "serve", "preview") if s in scripts), None)
    if not name:
        return None
    npm = shutil.which("npm")
    if not npm:
        return _plan("none", "Node.js project, but npm is not installed (get it from nodejs.org)", folder)
    install = [] if (folder / "node_modules").is_dir() else [[npm, "install"]]
    return _plan("node", f"Node.js (npm run {name}: {scripts[name]})", folder, [npm, "run", name], install, port)


def _python(folder, port):
    python = python_exe()
    sources = {p: _read(p) for p in sorted(folder.glob("*.py"))}
    if not sources and not (folder / "manage.py").exists():
        return None
    if not python:
        return _plan("none", "Python project, but Python is not installed", folder)
    requirements = folder / "requirements.txt"
    web = None
    if (folder / "manage.py").exists():
        web = ("django", "Django", ["manage.py", "runserver", f"127.0.0.1:{port}"], "django")
    for path, text in sources.items():
        if web:
            break
        if re.search(r"^\s*(import|from) streamlit\b", text, re.M):
            web = ("streamlit", "Streamlit", ["-m", "streamlit", "run", path.name, "--server.port", str(port),
                                              "--server.address", "127.0.0.1", "--server.headless", "true"], "streamlit")
            continue
        app = re.search(r"^(\w+)\s*=\s*(FastAPI|Flask)\(", text, re.M)
        if app and app[2] == "FastAPI":
            web = ("fastapi", "FastAPI", ["-m", "uvicorn", f"{path.stem}:{app[1]}", "--port", str(port)],
                   "fastapi uvicorn")
        elif app:
            web = ("flask", "Flask", ["-m", "flask", "--app", f"{path.stem}:{app[1]}", "run",
                                      "--port", str(port)], "flask")
    if not web:
        entry = next((folder / n for n in ("main.py", "app.py", "run.py") if (folder / n) in sources), None)
        if not entry:
            return None
    install, packages = [], web[3].split() if web else []
    if requirements.exists() or packages:
        stamp = str(folder) + _read(requirements)
        env = APP_DIR / "run_envs" / hashlib.sha256(stamp.encode()).hexdigest()[:12]
        inside = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        if not (env / ".ready").exists():
            install.append([python, "-m", "venv", str(env)])
            args = ["-r", "requirements.txt"] if requirements.exists() else packages
            install.append([str(inside), "-m", "pip", "install", *args])
        python = str(inside)
    if web:
        plan = _plan(web[0], web[1], folder, [python, *web[2]], install, port)
    else:
        plan = _plan("script", f"Python script ({entry.name})", folder, [python, entry.name], install,
                     web=False, note="Output appears in the log. Scripts that wait for typed input will not work.")
    if install:
        plan["ready"] = env / ".ready"
    return plan


def _static(folder, port):
    for site in (folder, folder / "dist", folder / "build", folder / "public", folder / "docs"):
        if (site / "index.html").is_file():
            python = python_exe()
            if not python:
                return _plan("none", "Website found, but Python is not installed to serve it", folder)
            return _plan("static", "Static website", site,
                         [python, "-m", "http.server", str(port), "--bind", "127.0.0.1"], port=port)
    return None


def inspect_project(root):
    """Return a run plan. Nothing is executed here."""
    folder = project_dir(root)
    port = free_port()
    candidates = [folder] + [folder / n for n in ("frontend", "client", "web", "app", "backend", "server")]
    for place in candidates:
        if not place.is_dir():
            continue
        for detect in (_node if (place / "package.json").is_file() else None, _python, _static):
            plan = detect(place, port) if detect else None
            if plan:
                return plan
    return _plan("none", "No runnable entry point found (package.json, a Python app or index.html)", folder)


def describe(plan):
    steps = plan["install"] + ([plan["command"]] if plan["command"] else [])
    return "\n".join(subprocess.list2cmdline(step) for step in steps)


class ProjectRunner:
    def __init__(self):
        self.lines = queue.Queue()
        self.process, self.thread, self.url = None, None, ""
        self._stop = threading.Event()

    @property
    def running(self):
        return bool(self.thread and self.thread.is_alive())

    def start(self, plan):
        if self.running:
            raise RuntimeError("A project is already running. Stop it first.")
        self._stop.clear()
        self.url, self.lines = "", queue.Queue()
        self.thread = threading.Thread(target=self._run, args=(plan,), daemon=True)
        self.thread.start()

    def _spawn(self, command, cwd):
        extra = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW}
                 if os.name == "nt" else {"start_new_session": True})
        return subprocess.Popen(command, cwd=cwd, env=clean_env(), stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                encoding="utf-8", errors="replace", **extra)

    def _pump(self, process):
        for line in process.stdout:
            line = ANSI.sub("", line.rstrip())
            self.lines.put(line)
            found = URL.search(line)
            if found and process is self.process and not self.url and self._serving:
                self.url = found[0].replace("0.0.0.0", "127.0.0.1").rstrip(".,)")
        process.stdout.close()

    def _listening(self, port):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.3):
                return True
        except OSError:
            return False

    def _run(self, plan):
        try:
            self._serving = False
            for step in plan["install"]:
                if self._stop.is_set():
                    return
                self.lines.put("$ " + subprocess.list2cmdline(step))
                self.process = self._spawn(step, plan["cwd"])
                self._pump(self.process)
                if self.process.wait() != 0:
                    self.lines.put("Setup failed. Read the messages above.")
                    return
            if plan.get("ready") and not self._stop.is_set():
                plan["ready"].touch()
            if self._stop.is_set():
                return
            self.lines.put("$ " + subprocess.list2cmdline(plan["command"]))
            self._serving = True  # a script may also print a local address
            self.process = self._spawn(plan["command"], plan["cwd"])
            reader = threading.Thread(target=self._pump, args=(self.process,), daemon=True)
            reader.start()
            started = time.monotonic()
            while self.process.poll() is None and not self._stop.is_set():
                # Fall back to the chosen port if the server prints no address.
                if (plan["web"] and not self.url and time.monotonic() - started > 2
                        and self._listening(plan["port"])):
                    self.url = f"http://127.0.0.1:{plan['port']}"
                time.sleep(0.2)
            code = self.process.wait()
            reader.join(timeout=2)
            if not self._stop.is_set():
                self.lines.put(f"Process ended with code {code}.")
        except (OSError, ValueError) as exc:
            self.lines.put(f"Could not start: {exc}")

    def stop(self):
        self._stop.set()
        process = self.process
        if process and process.poll() is None:
            try:
                if os.name == "nt":
                    subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
                else:
                    os.killpg(process.pid, signal.SIGTERM)
                    try:
                        process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        os.killpg(process.pid, signal.SIGKILL)
            except (OSError, ProcessLookupError):
                pass
        if self.thread:
            self.thread.join(timeout=5)
        self.url = ""

    def drain(self, limit=300):
        out = []
        while len(out) < limit and not self.lines.empty():
            out.append(self.lines.get())
        return out
