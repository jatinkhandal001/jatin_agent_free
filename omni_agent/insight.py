"""Local project checks, search, comparison, backups and clean-up. No AI calls."""
import ast
import difflib
import json
import re
import shutil
import time
from collections import Counter
from pathlib import Path

from . import project
from .config import APP_DIR
from .extras import redact


def _texts(root, cancel=None):
    root = Path(root).resolve()
    for path in project.iter_files(root, cancel):
        if project._safe_text_file(root, path):
            yield path.relative_to(root).as_posix(), path.read_text("utf-8", errors="replace")


def health(root, cancel=None):
    """Return counts and a list of (severity, message)."""
    root = Path(root).resolve()
    everything = project.files(root, cancel)
    types = Counter(p.suffix.lower() or "(none)" for p in everything)
    issues, lines, todos, deps = [], 0, [], []
    for name, text in _texts(root, cancel):
        lines += len(text.splitlines())
        try:
            if name.endswith(".py"):
                ast.parse(text)
            elif name.endswith(".json") and not Path(name).name.startswith(("tsconfig", "jsconfig")):
                json.loads(text.lstrip("\ufeff"))
        except (SyntaxError, ValueError) as exc:
            issues.append(("Error", f"{name}: {exc}"))
        if re.search(r"^<<<<<<< ", text, re.M):
            issues.append(("Error", f"{name}: unresolved merge conflict"))
        if redact(text)[1]:
            issues.append(("Warning", f"{name}: may contain a password or API key"))
        for number, line in enumerate(text.splitlines(), 1):
            if re.search(r"(#|//|<!--|/\*)\s*(TODO|FIXME)\b", line) and len(todos) < 200:
                todos.append(f"{name}:{number}: {redact(line.strip())[0][:120]}")
        if Path(name).name == "requirements.txt":
            deps += [s.strip() for s in text.splitlines() if s.strip() and not s.startswith(("#", "-"))]
        if Path(name).name == "package.json":
            try:
                data = json.loads(text)
                for key in ("dependencies", "devDependencies"):
                    deps += [f"{k} {v}" for k, v in data.get(key, {}).items()]
            except (ValueError, AttributeError):
                pass
    if not any(p.name.lower().startswith("readme") for p in everything):
        issues.append(("Info", "No README file"))
    return {"files": len(everything), "lines": lines, "types": types.most_common(8),
            "issues": issues[:300], "todos": todos, "dependencies": deps}


def report_text(result):
    out = [f"Files: {result['files']:,}    Lines of text: {result['lines']:,}",
           "Types: " + ", ".join(f"{k} {v}" for k, v in result["types"]), ""]
    out.append(f"Problems found: {len(result['issues'])}")
    out += [f"  [{level}] {message}" for level, message in result["issues"]] or ["  None"]
    out += ["", f"Dependencies: {len(result['dependencies'])}"] + [f"  {d}" for d in result["dependencies"]]
    out += ["", f"TODO notes: {len(result['todos'])}"] + [f"  {t}" for t in result["todos"]]
    return "\n".join(out)


def search(root, term, cancel=None, limit=500):
    term, found = term.casefold(), []
    if not term:
        return found
    for name, text in _texts(root, cancel):
        for number, line in enumerate(text.splitlines(), 1):
            if term in line.casefold():
                found.append((name, number, redact(line.strip())[0][:160]))
                if len(found) >= limit:
                    return found
    return found


def compare(first, second):
    a, b = (Path(p).read_text("utf-8", errors="replace").splitlines(True) for p in (first, second))
    return "".join(difflib.unified_diff(a, b, Path(first).name, Path(second).name)) or "The files are identical."


def list_backups(root):
    """Newest first: [(name, [relative paths])]."""
    folder = Path(root) / ".omni_backup"
    if not folder.is_dir():
        return []
    return [(d.name, sorted(p.relative_to(d).as_posix() for p in d.rglob("*") if p.is_file()))
            for d in sorted(folder.iterdir(), reverse=True) if d.is_dir()]


def restore_backup(root, name):
    """Restore one snapshot, saving the current versions first so this can be reversed."""
    root = Path(root).resolve()
    source = (root / ".omni_backup" / name).resolve()
    if source.parent != (root / ".omni_backup").resolve() or not source.is_dir():
        raise ValueError("Unknown backup")
    pairs = []
    for path in source.rglob("*"):
        if path.is_file() and not path.is_symlink():
            target = (root / path.relative_to(source)).resolve()
            if not target.is_relative_to(root) or project.protected(root, target):
                raise ValueError(f"Unsafe backup entry: {path.name}")
            pairs.append((path, target))
    safety = root / ".omni_backup" / f"{time.strftime('%Y%m%d-%H%M%S')}-{time.time_ns()}"
    for _, target in pairs:
        if target.exists():
            copy = safety / target.relative_to(root)
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, copy)
    for path, target in pairs:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
    return len(pairs)


def old_workspaces(current=None):
    """Unzipped copies other than the open one: [(path, bytes)]."""
    folder = APP_DIR / "workspace"
    if not folder.is_dir():
        return []
    keep = Path(current).resolve() if current else None
    out = []
    for item in folder.iterdir():
        resolved = item.resolve()
        if item.is_dir() and not item.is_symlink() and not (keep and keep.is_relative_to(resolved)):
            out.append((item, sum(p.stat().st_size for p in item.rglob("*") if p.is_file() and not p.is_symlink())))
    return out


def delete_workspaces(items):
    for path, _ in items:
        if path.resolve().parent == (APP_DIR / "workspace").resolve():
            shutil.rmtree(path, ignore_errors=True)


def code_blocks(reply):
    """[(language, code)] from fenced blocks in a reply."""
    return re.findall(r"^```([\w+.-]*)[^\n]*\n(.*?)^```", reply, re.S | re.M)
