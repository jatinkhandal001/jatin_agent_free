"""Sidebar, menu bar and the pages around the workspace."""
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QFileDialog, QHBoxLayout, QInputDialog, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit,
                               QPushButton, QStackedWidget, QVBoxLayout, QWidget)

from . import insight, project, runner, templates, theme
from .library import Library
from .memory import ChatMemory

PAGES = ["Dashboard", "Workspace", "Run Project", "Chats", "Search", "Prompts", "Notes & Tasks",
         "Health Check", "Backups", "Tools", "Appearance", "Help"]

HELP = """Getting started
1. Dashboard: "Check & Run a ZIP" runs a project and opens it in your browser.
2. Workspace: open a folder or ZIP, add an API key in Settings, then ask the AI.
3. Review changes before applying them. Backups lets you restore older files.

Running projects
Supported: static websites, Flask, FastAPI, Django, Streamlit, Node.js (npm) and Python scripts.
Node.js projects need Node installed. Setup downloads packages, so it needs internet.
Project code runs with your user account and is NOT sandboxed. Only run code you trust.
.env and key files are not unpacked from ZIPs, so projects that need them may not start."""


def prepare_task(cancel, progress, source):
    root = project.open_source(source, cancel)
    return str(root), runner.inspect_project(root), insight.health(root, cancel)


def health_task(cancel, progress, root):
    return insight.report_text(insight.health(root, cancel))


def search_task(cancel, progress, root, term):
    return insight.search(root, term, cancel)


class Pages:
    # ---------- layout ----------
    def build_shell(self, workspace):
        self.library = Library()
        self.runner = runner.ProjectRunner()
        self.run_plan, self.run_root, self._opened_url = None, None, False
        shell = QWidget()
        row = QHBoxLayout(shell)
        self.nav = QListWidget(objectName="nav")
        self.nav.addItems(PAGES)
        self.nav.setFixedWidth(180)
        self.stack = QStackedWidget()
        builders = {"Dashboard": self._dashboard, "Run Project": self._run_page, "Chats": self._chats_page,
                    "Search": self._search_page, "Prompts": self._prompts_page, "Notes & Tasks": self._notes_page,
                    "Health Check": self._health_page, "Backups": self._backups_page, "Tools": self._tools_page,
                    "Appearance": self._appearance_page, "Help": self._help_page}
        self.refreshers = {}
        for name in PAGES:
            self.stack.addWidget(workspace if name == "Workspace" else builders[name]())
        row.addWidget(self.nav)
        row.addWidget(self.stack, 1)
        self.setCentralWidget(shell)
        self.run_timer = QTimer(self)
        self.run_timer.setInterval(250)
        self.run_timer.timeout.connect(self._poll_run)
        self.nav.currentRowChanged.connect(self._show_page)
        self.nav.setCurrentRow(0)
        self._menus()

    def go_to(self, name):
        self.nav.setCurrentRow(PAGES.index(name))

    def _show_page(self, index):
        self.stack.setCurrentIndex(index)
        refresh = self.refreshers.get(PAGES[index])
        if refresh:
            refresh()

    def _page(self, title, subtitle):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(QLabel(title, objectName="title"))
        layout.addWidget(QLabel(subtitle, objectName="muted", wordWrap=True))
        return page, layout

    def _button(self, text, action, primary=False):
        control = QPushButton(text)
        control.clicked.connect(lambda _=False: action())
        if primary:
            control.setObjectName("primary")
        return control

    def _row(self, layout, *items):
        row = QHBoxLayout()
        for item in items:
            row.addWidget(item)
        row.addStretch()
        layout.addLayout(row)

    def _need_project(self):
        if self.root:
            return True
        QMessageBox.information(self, "Open a project", "Open a folder or ZIP first (File menu).")
        return False

    def _menus(self):
        bar = self.menuBar()

        def menu(title, entries):
            target = bar.addMenu(title)
            for text, action in entries:
                target.addAction(text).triggered.connect(lambda _=False, run=action: run())

        menu("File", [("Open folder", self.pick_folder), ("Open ZIP", self.pick_zip),
                      ("Check && Run a ZIP", self.one_click_run), ("New project", self.new_project),
                      ("Export as ZIP", self.export), ("Export chat", self.export_chat), ("Exit", self.close)])
        menu("Chat", [("New chat", self.new_chat), ("History", self.show_chats),
                      ("Regenerate", self.regenerate), ("Reuse last request", self.reuse_prompt)])
        menu("View", [(name, lambda n=name: self.go_to(n)) for name in PAGES]
             + [("Show or hide files", self.toggle_sidebar), ("Light / dark", self.toggle_theme)])
        menu("Tools", [("Command palette", self.palette), ("Compare two files", self.compare_files),
                       ("Save a code block", self.save_code_block), ("Clean old unzipped copies", self.clean_up),
                       ("AI settings", self.settings)])
        menu("Help", [("Guide", lambda: self.go_to("Help")), ("Keyboard shortcuts", self.show_shortcuts)])

    # ---------- dashboard ----------
    def pick_folder(self):
        self._open(QFileDialog.getExistingDirectory(self))

    def pick_zip(self):
        self._open(QFileDialog.getOpenFileName(self, "Open ZIP", "", "ZIP (*.zip)")[0])

    def _open(self, path):
        if path:
            self.go_to("Workspace")
            self.load(path)

    def _dashboard(self):
        page, layout = self._page("Dashboard", "Run, check and improve your projects.")
        run = self._button("\u25B6  Check && Run a ZIP", self.one_click_run, True)
        run.setMinimumHeight(64)
        layout.addWidget(run)
        self._row(layout, self._button("Open folder", self.pick_folder), self._button("Open ZIP", self.pick_zip),
                  self._button("New project", self.new_project),
                  self._button("Star current project", self.star_project))
        layout.addWidget(QLabel("Favourite and recent projects (double-click to open)"))
        listing = QListWidget()
        listing.itemActivated.connect(lambda item: self._open(item.data(Qt.UserRole)))
        layout.addWidget(listing, 1)

        def refresh():
            listing.clear()
            favorites = self.library.data["favorites"]
            for path in favorites + [p for p in self.recent_items() if p not in favorites]:
                item = QListWidgetItem(("\u2605 " if path in favorites else "") + f"{Path(path).name}   \u2014   {path}")
                item.setData(Qt.UserRole, path)
                listing.addItem(item)

        self.refreshers["Dashboard"] = refresh
        return page

    def star_project(self):
        if self._need_project():
            starred = self.library.toggle_favorite(str(self.root))
            self.statusBar().showMessage("Added to favourites" if starred else "Removed from favourites", 4000)
            self.refreshers["Dashboard"]()

    # ---------- run ----------
    def _run_page(self):
        page, layout = self._page("Run Project", "Checks the project, shows the commands, then runs it locally.")
        self.run_info = QLabel("No project chosen.", wordWrap=True)
        self.run_info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.run_info)
        self.run_start = self._button("Start", self.start_run, True)
        self.run_stop = self._button("Stop", self.stop_run)
        self.run_open = self._button("Open in browser", self.open_url)
        self._row(layout, self._button("Choose ZIP", self.one_click_run),
                  self._button("Choose folder", lambda: self.prepare_run(QFileDialog.getExistingDirectory(self))),
                  self.run_start, self.run_stop, self.run_open)
        self.run_log = QPlainTextEdit(readOnly=True)
        self.run_log.setMaximumBlockCount(3000)
        layout.addWidget(self.run_log, 1)
        self._row(layout, self._button("Edit in Workspace", lambda: self._open(self.run_root)),
                  self._button("Ask AI to fix errors", self.fix_run_errors))
        for control in (self.run_start, self.run_stop, self.run_open):
            control.setEnabled(False)
        return page

    def one_click_run(self):
        self.go_to("Run Project")
        self.prepare_run(QFileDialog.getOpenFileName(self, "Choose a project ZIP", "", "ZIP (*.zip)")[0])

    def prepare_run(self, source):
        if not source:
            return
        if self.runner.running:
            return QMessageBox.information(self, "Already running", "Stop the running project first.")
        self.run_plan = None
        self.run_start.setEnabled(False)
        self.run_info.setText("Checking project\u2026")
        self.run_log.clear()
        self._start_task(prepare_task, (source,), self.run_prepared, active=False,
                         on_error=lambda error: self.run_info.setText(f"Could not open: {error}"))

    def run_prepared(self, result):
        self.run_root, self.run_plan, report = result
        plan = self.run_plan
        self.run_info.setText(f"{plan['label']}\nFolder: {plan['cwd']}\n{plan['note']}")
        self.run_log.setPlainText(insight.report_text(report))
        self.run_start.setEnabled(bool(plan["command"]))
        if plan["command"]:
            self.start_run()

    def start_run(self):
        plan = self.run_plan
        if not plan or not plan["command"] or self.runner.running:
            return
        question = ("This runs the project's code on your computer with your permissions. It is not "
                    "sandboxed, and setup may download packages.\n\nOnly continue if you trust it.\n\n"
                    f"{runner.describe(plan)}")
        if QMessageBox.question(self, "Run this project?", question, QMessageBox.Yes | QMessageBox.No,
                                QMessageBox.No) != QMessageBox.Yes:
            return
        self._opened_url = False
        self.runner.start(plan)
        self.run_start.setEnabled(False)
        self.run_stop.setEnabled(True)
        self.run_timer.start()

    def _poll_run(self):
        alive = self.runner.running
        for line in self.runner.drain():
            self.run_log.appendPlainText(line)
        url = self.runner.url
        self.run_open.setEnabled(bool(url))
        if url and not self._opened_url:
            self._opened_url = True
            self.run_info.setText(f"Running at {url}")
            self.open_url()
        if not alive and self.runner.lines.empty():
            self.run_timer.stop()
            self.run_stop.setEnabled(False)
            self.run_open.setEnabled(False)
            self.run_start.setEnabled(True)
            self.run_info.setText("Finished. See the log for details.")

    def open_url(self):
        if self.runner.url:
            QDesktopServices.openUrl(QUrl(self.runner.url))

    def stop_run(self):
        self.runner.stop()
        self.run_log.appendPlainText("Stopped.")

    def fix_run_errors(self):
        if not self.run_root or self._active_job_id is not None:
            return
        log = self.run_log.toPlainText()[-6000:]
        if str(self.root or "") != self.run_root:
            self._open(self.run_root)
        else:
            self.go_to("Workspace")
        self.input.setPlainText("This project does not run correctly. Find the root cause and fix it.\n\n" + log)

    # ---------- chats ----------
    def _chats_page(self):
        page, layout = self._page("Chats", "All conversations for the open project. Double-click to open.")
        query = QLineEdit(placeholderText="Search titles and messages", clearButtonEnabled=True)
        listing = QListWidget()
        layout.addWidget(query)
        layout.addWidget(listing, 1)

        def refresh():
            listing.clear()
            for chat_id, title, pinned in ChatMemory().chats(self.project_key(), query.text()):
                item = QListWidgetItem(("\U0001F4CC " if pinned else "") + title)
                item.setData(Qt.UserRole, chat_id)
                listing.addItem(item)

        def open_chat(item):
            if not self.busy():
                ChatMemory().activate(item.data(Qt.UserRole))
                self.reload_chat()
                self.go_to("Workspace")

        query.textChanged.connect(lambda _: refresh())
        listing.itemActivated.connect(open_chat)
        self._row(layout, self._button("New chat", lambda: (self.new_chat(), self.go_to("Workspace"))),
                  self._button("Rename, pin or delete", lambda: (self.show_chats(), refresh())))
        self.refreshers["Chats"] = refresh
        return page

    # ---------- search ----------
    def _search_page(self):
        page, layout = self._page("Search", "Find text inside project files. Double-click a result to edit.")
        query = QLineEdit(placeholderText="Text to find, then press Enter")
        listing = QListWidget()
        layout.addWidget(query)
        layout.addWidget(listing, 1)

        def show(results):
            listing.clear()
            for name, number, line in results:
                item = QListWidgetItem(f"{name}:{number}    {line}")
                item.setData(Qt.UserRole, str(Path(self.root) / name))
                listing.addItem(item)
            if not results:
                listing.addItem("Nothing found.")

        def run():
            if query.text() and self._need_project():
                self._start_task(search_task, (str(self.root), query.text()), show, active=False)

        def open_result(item):
            if item.data(Qt.UserRole):
                self.open_path(item.data(Qt.UserRole))

        query.returnPressed.connect(run)
        listing.itemActivated.connect(open_result)
        return page

    # ---------- prompts ----------
    def _prompts_page(self):
        page, layout = self._page("Prompts", "Reusable requests. Double-click to put one in the message box.")
        listing = QListWidget()
        layout.addWidget(listing, 1)

        def refresh():
            listing.clear()
            listing.addItems(sorted(self.library.data["prompts"]))

        def use(item):
            self.input.setPlainText(self.library.data["prompts"][item.text()])
            self.go_to("Workspace")

        def edit(name=""):
            if not name:
                name, ok = QInputDialog.getText(self, "New prompt", "Name:")
                if not ok or not name.strip():
                    return
            text, ok = QInputDialog.getMultiLineText(self, name, "Prompt:", self.library.data["prompts"].get(name, ""))
            if ok and text.strip():
                self.library.data["prompts"][name.strip()] = text
                self.library.save()
                refresh()

        def delete():
            item = listing.currentItem()
            if item and QMessageBox.question(self, "Delete prompt", f"Delete \"{item.text()}\"?") == QMessageBox.Yes:
                del self.library.data["prompts"][item.text()]
                self.library.save()
                refresh()

        listing.itemActivated.connect(use)
        self._row(layout, self._button("New", edit, True),
                  self._button("Edit", lambda: listing.currentItem() and edit(listing.currentItem().text())),
                  self._button("Delete", delete))
        self.refreshers["Prompts"] = refresh
        return page

    # ---------- notes and tasks ----------
    def _notes_page(self):
        page, layout = self._page("Notes & Tasks", "Saved separately for each project.")
        where = QLabel(objectName="muted")
        notes = QPlainTextEdit(placeholderText="Notes")
        tasks = QListWidget()
        entry = QLineEdit(placeholderText="New task, then press Enter")
        for widget in (where, notes, entry, tasks):
            layout.addWidget(widget)
        state = {"key": None}

        def save_tasks():
            self.library.data["tasks"][state["key"]] = [
                [tasks.item(i).text(), tasks.item(i).checkState() == Qt.Checked] for i in range(tasks.count())]
            self.library.save()

        def add_item(text, done):
            item = QListWidgetItem(text)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if done else Qt.Unchecked)
            tasks.addItem(item)

        def add():
            if entry.text().strip():
                add_item(entry.text().strip(), False)
                entry.clear()
                save_tasks()

        def remove():
            if tasks.currentRow() >= 0:
                tasks.takeItem(tasks.currentRow())
                save_tasks()

        def save_notes():
            if state["key"] is not None:
                self.library.data["notes"][state["key"]] = notes.toPlainText()
                self.library.save()

        def refresh():
            state["key"] = None
            key = self.project_key()
            where.setText(f"Project: {Path(key).name if key else 'General'}")
            notes.setPlainText(self.library.data["notes"].get(key, ""))
            tasks.blockSignals(True)
            tasks.clear()
            for text, done in self.library.data["tasks"].get(key, []):
                add_item(text, done)
            tasks.blockSignals(False)
            state["key"] = key

        notes.textChanged.connect(save_notes)
        entry.returnPressed.connect(add)
        tasks.itemChanged.connect(lambda _: state["key"] is not None and save_tasks())
        self._row(layout, self._button("Remove selected task", remove))
        self.refreshers["Notes & Tasks"] = refresh
        return page

    # ---------- health ----------
    def _health_page(self):
        page, layout = self._page("Health Check", "Syntax errors, merge conflicts, exposed keys, dependencies, TODOs.")
        output = QPlainTextEdit(readOnly=True)

        def run():
            if self._need_project():
                output.setPlainText("Checking\u2026")
                self._start_task(health_task, (str(self.root),), output.setPlainText, active=False)

        self._row(layout, self._button("Check current project", run, True),
                  self._button("Copy report", lambda: QApplication.clipboard().setText(output.toPlainText())))
        layout.addWidget(output, 1)
        return page

    # ---------- backups ----------
    def _backups_page(self):
        page, layout = self._page("Backups", "Copies saved before AI changes. Restoring replaces those files; "
                                             "files the AI newly created are not removed.")
        listing = QListWidget()
        layout.addWidget(listing, 1)

        def refresh():
            listing.clear()
            for name, names in insight.list_backups(self.root) if self.root else []:
                item = QListWidgetItem(f"{name[:15]}    {len(names)} file(s): {', '.join(names[:4])}")
                item.setData(Qt.UserRole, name)
                listing.addItem(item)

        def restore():
            item = listing.currentItem()
            if not item or self.busy():
                return
            if QMessageBox.question(self, "Restore", "Restore these files? Current versions are backed up first."
                                    ) != QMessageBox.Yes:
                return
            try:
                count = insight.restore_backup(self.root, item.data(Qt.UserRole))
                self.status.setText(f"Restored {count} file(s)")
                QMessageBox.information(self, "Restored", f"Restored {count} file(s).")
            except (OSError, ValueError) as exc:
                QMessageBox.warning(self, "Restore failed", str(exc))
            refresh()

        self._row(layout, self._button("Restore selected", restore, True))
        self.refreshers["Backups"] = refresh
        return page

    # ---------- tools ----------
    def _tools_page(self):
        page, layout = self._page("Tools", "Handy utilities.")
        for text, action in (("New project from template", self.new_project),
                             ("Compare two files", self.compare_files),
                             ("Save a code block from the last reply", self.save_code_block),
                             ("Clean old unzipped copies", self.clean_up),
                             ("Export project as ZIP", self.export), ("Export chat", self.export_chat),
                             ("Command palette (more file reports)", self.palette),
                             ("AI provider settings", self.settings)):
            layout.addWidget(self._button(text, action))
        layout.addStretch()
        return page

    def new_project(self):
        kind, ok = QInputDialog.getItem(self, "New project", "Template:", list(templates.TEMPLATES), 0, False)
        if not ok:
            return
        name, ok = QInputDialog.getText(self, "New project", "Folder name:")
        if not ok or not name.strip() or Path(name).name != name.strip():
            return
        parent = QFileDialog.getExistingDirectory(self, "Where to create it")
        if not parent:
            return
        try:
            self._open(str(templates.create(kind, Path(parent) / name.strip())))
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Not created", str(exc))

    def compare_files(self):
        first = QFileDialog.getOpenFileName(self, "First file")[0]
        second = QFileDialog.getOpenFileName(self, "Second file")[0] if first else ""
        if not second:
            return
        try:
            if max(Path(first).stat().st_size, Path(second).stat().st_size) > project.MAX_FILE_BYTES:
                raise ValueError("Files must be under 1 MB.")
            result = insight.compare(first, second)
        except (OSError, ValueError) as exc:
            return QMessageBox.warning(self, "Cannot compare", str(exc))
        self.show_text("Differences", result)

    def show_text(self, title, text):
        dialog = QDialog(self)
        dialog.setWindowTitle(title)
        dialog.resize(850, 600)
        view = QPlainTextEdit(readOnly=True)
        theme.DiffHighlighter(view.document())
        view.setPlainText(text)
        QVBoxLayout(dialog).addWidget(view)
        dialog.exec()

    def save_code_block(self):
        blocks = insight.code_blocks(self.reply)
        if not blocks:
            return QMessageBox.information(self, "No code", "The last reply has no code block.")
        labels = [f"{i + 1}. {lang or 'text'}: {code.strip()[:50]}" for i, (lang, code) in enumerate(blocks)]
        choice, ok = QInputDialog.getItem(self, "Save code block", "Block:", labels, 0, False)
        if not ok:
            return
        path = QFileDialog.getSaveFileName(self, "Save code")[0]
        if path:
            try:
                Path(path).write_text(blocks[labels.index(choice)][1], "utf-8")
            except OSError as exc:
                QMessageBox.warning(self, "Not saved", str(exc))

    def clean_up(self):
        if self.runner.running or self.busy():
            return QMessageBox.information(self, "Busy", "Stop running tasks first.")
        items = insight.old_workspaces(self.root)
        if not items:
            return QMessageBox.information(self, "Clean up", "Nothing to remove.")
        size = sum(s for _, s in items) / 1_048_576
        if QMessageBox.question(
                self, "Clean up", f"Permanently delete {len(items)} old unzipped copies ({size:.1f} MB)?\n"
                "Any edits made only inside them will be lost.") == QMessageBox.Yes:
            insight.delete_workspaces(items)
            self.run_root, self.run_plan = None, None
            self.run_start.setEnabled(False)

    # ---------- appearance and help ----------
    def apply_theme(self):
        QApplication.instance().setStyleSheet(
            theme.stylesheet(self.library.data["theme"], self.library.data["accent"]))

    def toggle_theme(self):
        self.library.set("theme", "dark" if self.library.data["theme"] == "light" else "light")
        self.apply_theme()

    def _appearance_page(self):
        page, layout = self._page("Appearance", "Changes apply immediately and are remembered.")
        for label, key, values in (("Theme", "theme", list(theme.PALETTES)), ("Accent", "accent", list(theme.ACCENTS))):
            box = QComboBox()
            box.addItems(values)
            box.setCurrentText(self.library.data[key])
            box.currentTextChanged.connect(lambda value, k=key: (self.library.set(k, value), self.apply_theme()))
            self._row(layout, QLabel(label), box)
        layout.addStretch()
        return page

    def _help_page(self):
        page, layout = self._page("Help", "How to use Omni Agent.")
        text = QPlainTextEdit(HELP, readOnly=True)
        layout.addWidget(text, 1)
        return page
