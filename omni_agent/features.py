"""Local tools (no AI calls), opened from the command palette, plus ZIP request detection."""
import ast, hashlib, json, re, time
from collections import Counter
from PySide6.QtCore import Qt, QSettings, QUrl
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QFileDialog, QInputDialog, QPlainTextEdit, QTreeWidgetItemIterator
from . import project
from .config import APP_DIR
from .extras import redact


def is_zip_request(text):
    t = text.lower().strip()
    return (len(t) < 90 and "zip" in t
            and bool(re.search(r"\b(give|send|get|download|export|provide|chahiye|do|dedo)\b", t))
            and not re.search(r"\b(add|support|upload|read|open|fix|button|code|how|why|don't|not)\b", t))


def report(cancel, progress, root, kind, term=""):
    root = project.Path(root).resolve()
    out, files, hashes = [], [], {}
    for path in project.iter_files(root, cancel):
        project.check_cancel(cancel)
        if project.secret(path) or path.is_symlink():
            continue
        name, info = path.relative_to(root).as_posix(), path.stat()
        files.append((name, info.st_size, info.st_mtime))
        if kind == "empty" and not info.st_size:
            out.append(name)
        if kind == "duplicates" and 0 < info.st_size <= 1_000_000:
            hashes.setdefault(hashlib.sha256(path.read_bytes()).digest(), []).append(name)
        if kind not in ("todo", "secrets", "search", "python", "json", "conflicts", "long"):
            continue
        if not project._safe_text_file(root, path):
            continue
        text = path.read_text("utf-8", errors="replace")
        try:
            if kind == "python" and path.suffix == ".py":
                ast.parse(text)
            if kind == "json" and path.suffix == ".json":
                json.loads(text)
        except (SyntaxError, ValueError) as exc:
            out.append(f"{name}: {exc}")
        if kind == "secrets" and redact(text)[1]:
            out.append(name)
        for number, line in enumerate(text.splitlines(), 1):
            if (kind == "todo" and re.search(r"\b(TODO|FIXME)\b", line)
                    or kind == "search" and term.casefold() in line.casefold()
                    or kind == "conflicts" and line.startswith(("<<<<<<< ", ">>>>>>> "))
                    or kind == "long" and len(line) > 120):
                out.append(f"{name}:{number}: {redact(line.strip())[0][:120]}")
        if len(out) >= 500:
            out.append("(stopped at 500 results)")
            break
    if kind == "stats":
        types = Counter(project.Path(n).suffix or "(none)" for n, _, _ in files)
        out = [f"Files: {len(files):,}", f"Size: {sum(s for _, s, _ in files):,} bytes"]
        out += [f"{ext}: {count}" for ext, count in types.most_common(15)]
    if kind == "largest":
        out = [f"{s:,} bytes  {n}" for n, s, _ in sorted(files, key=lambda f: -f[1])[:20]]
    if kind == "recent":
        out = [f"{time.strftime('%Y-%m-%d %H:%M', time.localtime(m))}  {n}"
               for n, _, m in sorted(files, key=lambda f: -f[2])[:20]]
    if kind == "tree":
        out = [n for n, _, _ in files]
    if kind == "duplicates":
        out = [" = ".join(group) for group in hashes.values() if len(group) > 1]
    return "\n".join(out) or "Nothing found."


class Features:
    zip_path = None

    def setup_features(self):
        self._prompts, self._prompt_index = [], 0
        for keys, fn in (("Ctrl+P", self.palette), ("Alt+Up", lambda: self.history_step(-1)),
                         ("Alt+Down", lambda: self.history_step(1))):
            QShortcut(QKeySequence(keys), self, activated=fn)

    def commands(self):
        chat, box = self.chat, self.input
        def scan(kind, ask=False):
            return lambda: self.run_report(kind, ask)
        return {
            "Get project ZIP": self.deliver_zip, "Save ZIP as": self.export,
            "Open ZIP folder": self.open_zip_folder, "Copy ZIP path": self.copy_zip_path,
            "Open project folder": self.open_project_folder,
            "Zoom in": lambda: chat.zoomIn(1), "Zoom out": lambda: chat.zoomOut(1),
            "Reset zoom": self.reset_zoom, "Find in chat": self.find_in_chat,
            "Copy last code block": self.copy_code, "Copy whole chat": lambda: self.copy("\n\n".join(self.log)),
            "Import text file into request": self.import_text,
            "Previous request": lambda: self.history_step(-1), "Next request": lambda: self.history_step(1),
            "Save request as snippet": self.save_snippet, "Insert snippet": self.insert_snippet,
            "Clear request": box.clear,
            "Chat history": self.show_chats, "Regenerate reply": self.regenerate,
            "Reuse last request": self.reuse_prompt,
            "Toggle word wrap": lambda: box.setLineWrapMode(
                QPlainTextEdit.NoWrap if box.lineWrapMode() == QPlainTextEdit.WidgetWidth else QPlainTextEdit.WidgetWidth),
            "Toggle full screen": lambda: self.showNormal() if self.isFullScreen() else self.showFullScreen(),
            "Toggle always on top": self.toggle_on_top,
            "Expand file tree": self.tree.expandAll, "Collapse file tree": self.tree.collapseAll,
            "Tick all listed files": self.tick_all,
            "Project statistics": scan("stats"), "Largest files": scan("largest"),
            "Recently modified files": scan("recent"), "Copyable file list": scan("tree"),
            "Find TODOs": scan("todo"), "Search inside files": scan("search", True),
            "Scan for secrets": scan("secrets"), "Check Python syntax": scan("python"),
            "Check JSON files": scan("json"), "Find duplicate files": scan("duplicates"),
            "Find empty files": scan("empty"), "Find merge conflicts": scan("conflicts"),
            "Find long lines": scan("long"), "Restore saved draft": self.restore_draft,
        }

    def palette(self):
        commands = self.commands()
        name, ok = QInputDialog.getItem(self, "Commands", "Type or pick a command:", list(commands), 0, True)
        if ok:
            match = next((c for c in commands if name.casefold() in c.casefold()), None)
            if match:
                commands[match]()

    def run_report(self, kind, ask):
        if not self.root:
            return self.status.setText("Open a project first")
        term = ""
        if ask:
            term, ok = QInputDialog.getText(self, "Search inside files", "Text to find:")
            if not ok or not term:
                return
        self._start_task(report, (str(self.root), kind, term), self.show_report)

    def show_report(self, text):
        self.go_to("Workspace")
        self.log.append(f"### Project report\n```\n{text[:3900]}\n```")
        self.render()
        self.copy(text)
        self.status.setText("Report shown and copied to the clipboard")

    def copy(self, text):
        QApplication.clipboard().setText(text)

    def open_zip_folder(self):
        if not self.zip_path:
            return self.status.setText("Create a ZIP first")
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.zip_path.parent)))

    def copy_zip_path(self):
        self.copy(str(self.zip_path or ""))

    def open_project_folder(self):
        if self.root:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.root)))

    def deliver_zip(self):
        if not self.root:
            return self.status.setText("Open a folder or upload a ZIP first")
        if self.pending:
            self.show_changes()  # applying creates the ZIP automatically
        if self._active_job_id is None:
            self.create_updated_zip()

    def reset_zoom(self):
        font = self.chat.font()
        font.setPixelSize(14)
        self.chat.setFont(font)

    def find_in_chat(self):
        term, ok = QInputDialog.getText(self, "Find in chat", "Text:")
        if ok and term and not self.chat.find(term):
            self.scroll(False)
            cursor = self.chat.textCursor()
            cursor.movePosition(cursor.MoveOperation.Start)
            self.chat.setTextCursor(cursor)
            if not self.chat.find(term):
                self.status.setText("Text not found")

    def copy_code(self):
        blocks = re.findall(r"```[^\n]*\n(.*?)```|^<<<FILE .+?>>>\n(.*?)^<<<END:[0-9a-f]+>>>", self.reply, re.S | re.M)
        if blocks:
            self.copy(blocks[-1][0] or blocks[-1][1])
        else:
            self.status.setText("No code block in the last reply")

    def import_text(self):
        path = QFileDialog.getOpenFileName(self, "Import text")[0]
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as handle:
                self.input.insertPlainText(handle.read(20_000))
        except (OSError, UnicodeError) as exc:
            self.status.setText(f"Could not import: {exc}")

    def history_step(self, step):
        if self._prompts:
            self._prompt_index = max(0, min(len(self._prompts) - 1, self._prompt_index + step))
            self.input.setPlainText(self._prompts[self._prompt_index])

    def remember_prompt(self, prompt):
        self._prompts.append(prompt)
        self._prompt_index = len(self._prompts)

    def store(self):
        return QSettings(str(APP_DIR / "data" / "features.ini"), QSettings.IniFormat)

    def save_snippet(self):
        text = self.input.toPlainText().strip()
        name, ok = QInputDialog.getText(self, "Save snippet", "Name:")
        if ok and name and text:
            self.store().setValue(f"snippets/{name}", redact(text)[0])

    def insert_snippet(self):
        store = self.store()
        store.beginGroup("snippets")
        names = store.childKeys()
        if not names:
            return self.status.setText("No snippets saved yet")
        name, ok = QInputDialog.getItem(self, "Insert snippet", "Snippet:", names, 0, False)
        if ok:
            self.input.insertPlainText(store.value(name))

    def toggle_on_top(self):
        self.setWindowFlag(Qt.WindowStaysOnTopHint, not self.windowFlags() & Qt.WindowStaysOnTopHint)
        self.show()

    def tick_all(self):
        items = QTreeWidgetItemIterator(self.tree)
        while items.value():
            item = items.value()
            if item.flags() & Qt.ItemIsUserCheckable and item.data(0, Qt.UserRole):
                item.setCheckState(0, Qt.Checked)
            items += 1

    def save_state(self):
        store = self.store()
        store.setValue("geometry", self.saveGeometry())
        store.setValue("draft", redact(self.input.toPlainText())[0])

    def restore_draft(self):
        self.input.setPlainText(self.store().value("draft", ""))

    def restore_window(self):
        geometry = self.store().value("geometry")
        if geometry:
            self.restoreGeometry(geometry)
