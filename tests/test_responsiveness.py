import os
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer, Qt
from PySide6.QtWidgets import QApplication

from omni_agent import ui
from omni_agent import project


class MemoryStub:
    def current(self, project):
        return 1

    def drop_last_reply(self, chat_id, prompt):
        pass

    def recent(self, limit, project, chat_id=None):
        return []

    def add(self, role, content, project, chat_id=None):
        pass

    def clear(self, project):
        pass


class ResponsivenessStressTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_30k_files_and_long_stream_keep_ui_callbacks_under_100ms(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            root = base / "large-project"
            root.mkdir()
            app_data = base / "app-data"
            (app_data / "data").mkdir(parents=True)

            long_reply = ("streamed response line " + "x" * 80 + "\n") * 12_000
            scan_virtual_files = [True]
            real_iter_entries = ui.project.iter_entries

            def synthetic_entries(folder, cancel=None, progress=None, **options):
                if scan_virtual_files[0]:
                    for index in range(30_000):
                        if cancel is not None and cancel.is_set():
                            raise ui.project.OperationCancelled()
                        yield Path(folder) / f"file_{index:05}.txt", False
                else:
                    yield from real_iter_entries(folder, cancel, progress, **options)

            def fake_stream(self, provider, messages, model="", cancel=None):
                for start in range(0, len(long_reply), 256):
                    if cancel is not None and cancel.is_set():
                        return
                    yield long_reply[start:start + 256]

            old_app_dir, old_memory = ui.APP_DIR, ui.ChatMemory
            ui.APP_DIR, ui.ChatMemory = app_data, MemoryStub
            last_tick = [time.perf_counter()]
            longest_gap = [0.0]
            phase, phase_gaps = ["scan"], {"scan": 0.0, "tree": 0.0, "more": 0.0, "stream": 0.0}
            slow_methods = {}
            originals = {}
            timer = QTimer()
            timer.setInterval(5)
            timer.setTimerType(Qt.TimerType.PreciseTimer)

            def record_tick():
                now = time.perf_counter()
                gap = now - last_tick[0]
                longest_gap[0] = max(longest_gap[0], gap)
                phase_gaps[phase[0]] = max(phase_gaps[phase[0]], gap)
                last_tick[0] = now

            timer.timeout.connect(record_tick)
            window = None
            try:
                for name in (
                    "project_loaded", "render", "show_recents", "_task_progress",
                    "_task_succeeded", "drain_tree_batch", "_add_tree_batch",
                    "drain_stream_batch", "_append_stream_text",
                ):
                    original = getattr(ui.MainWindow, name)
                    originals[name] = original

                    def measured(self, *args, _original=original, _name=name, **kwargs):
                        started = time.perf_counter()
                        try:
                            return _original(self, *args, **kwargs)
                        finally:
                            slow_methods[_name] = max(
                                slow_methods.get(_name, 0.0), time.perf_counter() - started
                            )

                    setattr(ui.MainWindow, name, measured)
                with patch.object(ui.LLMRouter, "stream", fake_stream), patch.object(
                    ui.project, "iter_entries", synthetic_entries
                ):
                    window = ui.MainWindow()
                    window.show()
                    timer.start()

                    def pump_until(predicate, timeout=120):
                        deadline = time.monotonic() + timeout
                        loop = QEventLoop()
                        poll = QTimer()
                        poll.setInterval(1)

                        def check():
                            if predicate() or time.monotonic() >= deadline:
                                loop.quit()

                        poll.timeout.connect(check)
                        poll.start()
                        QTimer.singleShot(0, check)
                        loop.exec()
                        poll.stop()
                        self.app.processEvents()
                        self.assertTrue(predicate(), "Background task did not finish in time")

                    window.load(str(root))
                    pump_until(
                        lambda: window._active_job_id is None
                        and window._loaded_entry_count == 30_000
                    )
                    phase[0] = "tree"
                    last_tick[0] = time.perf_counter()
                    pump_until(lambda: len(window._tree_file_items) == 100)
                    phase[0] = "more"
                    last_tick[0] = time.perf_counter()
                    window.load_more_tree()
                    pump_until(lambda: len(window._tree_file_items) >= 200)
                    scan_virtual_files[0] = False
                    phase[0] = "stream"
                    last_tick[0] = time.perf_counter()
                    window.send("Run responsiveness stress test")
                    pump_until(lambda: window._active_job_id is None and len(window.reply) == len(long_reply))

                timer.stop()
                self.assertEqual(window.reply, long_reply)
                longest_callback = max(slow_methods.values(), default=0.0)
                print(
                    f"Longest synchronous UI callback: {longest_callback * 1000:.1f} ms; "
                    f"observed event-loop timer gap: {longest_gap[0] * 1000:.1f} ms "
                    f"(scan {phase_gaps['scan'] * 1000:.1f} ms; "
                    f"tree {phase_gaps['tree'] * 1000:.1f} ms; "
                    f"more {phase_gaps['more'] * 1000:.1f} ms; "
                    f"stream {phase_gaps['stream'] * 1000:.1f} ms; "
                    f"slow callbacks { {name: round(value * 1000, 1) for name, value in slow_methods.items()} })"
                )
                self.assertLess(longest_callback, 0.1)
            finally:
                timer.stop()
                if window is not None:
                    window.close()
                    window.deleteLater()
                    self.app.processEvents()
                for name, original in originals.items():
                    setattr(ui.MainWindow, name, original)
                ui.APP_DIR, ui.ChatMemory = old_app_dir, old_memory

    def test_scanner_prunes_build_folders_and_bounds_model_context(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "src").mkdir()
            (root / "src" / "app.py").write_text("print('ok')", encoding="utf-8")
            (root / "src" / "large.py").write_text("x" * (project.MAX_FILE_BYTES + 1), encoding="utf-8")
            (root / "src" / "binary.py").write_bytes(b"\0binary")
            for name in (".git", "node_modules", ".venv", "dist", "build"):
                excluded = root / name
                excluded.mkdir()
                (excluded / "ignored.py").write_text("ignored", encoding="utf-8")

            paths = {path.relative_to(root).as_posix() for path in project.files(root)}
            context, sent = project.context(root, [], "app")
            self.assertIn("src/app.py", paths)
            self.assertFalse(any("ignored.py" in path for path in paths))
            self.assertEqual(sent, ["src/app.py"])
            self.assertLessEqual(len(context), project.LIMIT)

    def test_apply_creates_an_updated_zip_beside_the_project(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            app_data = base / "app-data"
            (app_data / "data").mkdir(parents=True)
            root = base / "demo"
            root.mkdir()
            source = root / "app.py"
            source.write_text("updated = True\n", encoding="utf-8")
            added = root / "new_file.py"
            added.write_text("added = True\n", encoding="utf-8")
            old_app_dir, old_memory = ui.APP_DIR, ui.ChatMemory
            ui.APP_DIR, ui.ChatMemory = app_data, MemoryStub
            window = ui.MainWindow()
            try:
                window.root = root
                window.changes_applied([(source, b"updated = False\n")])
                deadline = time.monotonic() + 10
                while window._active_job_id is not None and time.monotonic() < deadline:
                    self.app.processEvents()
                    time.sleep(0.001)
                self.app.processEvents()
                archive_path = base / "demo-updated.zip"
                self.assertTrue(archive_path.exists())
                with zipfile.ZipFile(archive_path) as archive:
                    contents = archive.read("app.py").replace(b"\r\n", b"\n")
                    self.assertEqual(contents, b"updated = True\n")
                    added_contents = archive.read("new_file.py").replace(b"\r\n", b"\n")
                    self.assertEqual(added_contents, b"added = True\n")
            finally:
                window.close()
                deadline = time.monotonic() + 3
                while window._jobs and time.monotonic() < deadline:
                    self.app.processEvents()
                    time.sleep(0.001)
                window.close()
                self.app.processEvents()
                ui.APP_DIR, ui.ChatMemory = old_app_dir, old_memory


if __name__ == "__main__":
    unittest.main()
