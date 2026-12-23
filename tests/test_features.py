"""Runner, health check, backups, templates and library. No window needed."""
import os
import tempfile
import time
import unittest
import urllib.request
import zipfile
from pathlib import Path
from unittest.mock import patch

from omni_agent import insight, project, runner, templates
from omni_agent.library import Library


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def write(self, name, text="v\n"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, "utf-8")
        return path


class Running(Base):
    def wait(self, condition, seconds=20):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if condition():
                return True
            time.sleep(0.1)
        return False

    def test_wrapped_static_zip_is_served_and_stopped(self):
        archive = self.root / "site.zip"
        with zipfile.ZipFile(archive, "w") as z:
            z.writestr("my-site/index.html", "<h1>it works</h1>")
        with patch.object(project, "APP_DIR", self.root):
            folder = project.open_source(archive)
        plan = runner.inspect_project(folder)
        self.assertEqual(plan["kind"], "static")
        server = runner.ProjectRunner()
        self.addCleanup(server.stop)
        server.start(plan)
        self.assertTrue(self.wait(lambda: server.url), server.drain())
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self.assertTrue(self.wait(lambda: server._listening(plan["port"])))
        self.assertIn(b"it works", opener.open(server.url, timeout=5).read())
        server.stop()
        self.assertFalse(server.running)
        self.assertFalse(server._listening(plan["port"]))

    def test_script_runs_without_app_keys(self):
        self.write("main.py", "import os\nprint('key=' + str(os.getenv('GROQ_API_KEY')))\n")
        plan = runner.inspect_project(self.root)
        self.assertEqual((plan["kind"], plan["install"]), ("script", []))
        with patch.dict(os.environ, {"GROQ_API_KEY": "should-not-leak"}):
            server = runner.ProjectRunner()
            server.start(plan)
            self.assertTrue(self.wait(lambda: not server.running))
        self.assertIn("key=None", server.drain())

    def test_detection(self):
        self.write("web/app.py", "from flask import Flask\napp = Flask(__name__)\n")
        self.write("web/requirements.txt", "flask\n")
        self.write("web/other.txt")
        with patch.object(runner, "APP_DIR", self.root / "appdata"):
            plan = runner.inspect_project(self.root / "web")
        self.assertEqual(plan["kind"], "flask")
        self.assertIn("requirements.txt", runner.describe(plan))
        self.assertEqual(runner.inspect_project(self.write("empty/a.txt").parent)["kind"], "none")


class Checks(Base):
    def test_health_and_search(self):
        self.write("bad.py", "def (:\n# TODO fix\n")
        self.write("c.json", "{")
        self.write("requirements.txt", "flask\n")
        result = insight.health(self.root)
        messages = " ".join(m for _, m in result["issues"])
        for expected in ("bad.py", "c.json", "README"):
            self.assertIn(expected, messages)
        self.assertEqual(result["dependencies"], ["flask"])
        self.assertEqual(len(result["todos"]), 1)
        self.assertIn("Problems found", insight.report_text(result))
        self.assertEqual(insight.search(self.root, "todo")[0][:2], ("bad.py", 2))

    def test_restore_backup_is_reversible(self):
        path = self.write("a.txt", "one")
        project.apply(self.root, [(path, "two", "")])
        name = insight.list_backups(self.root)[0][0]
        self.assertEqual(insight.restore_backup(self.root, name), 1)
        self.assertEqual(path.read_text(), "one")
        self.assertEqual(len(insight.list_backups(self.root)), 2)
        with self.assertRaises(ValueError):
            insight.restore_backup(self.root, "../..")

    def test_cleanup_keeps_open_project(self):
        self.write("workspace/old/a")
        current = self.write("workspace/open/sub/b").parent
        with patch.object(insight, "APP_DIR", self.root):
            items = insight.old_workspaces(current)
            insight.delete_workspaces(items)
        self.assertEqual([p.name for p in (self.root / "workspace").iterdir()], ["open"])

    def test_templates_and_library(self):
        for number, name in enumerate(templates.TEMPLATES):
            folder = templates.create(name, self.root / f"t{number}")
            self.assertNotEqual(runner.inspect_project(folder)["kind"], "none", name)
        with self.assertRaises(ValueError):
            templates.create(name, self.root / "t0")
        store = Library(self.root / "lib.json")
        self.assertTrue(store.toggle_favorite("p"))
        store.set("theme", "dark")
        self.assertEqual(Library(self.root / "lib.json").data["theme"], "dark")
        (self.root / "lib.json").write_text("{bad")
        Library(self.root / "lib.json")
        self.assertTrue((self.root / "lib.broken").exists())

    def test_code_blocks(self):
        self.assertEqual(insight.code_blocks("x\n```py\nprint(1)\n```\n"), [("py", "print(1)\n")])


if __name__ == "__main__":
    unittest.main()
