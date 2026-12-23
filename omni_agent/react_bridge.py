import json
from pathlib import Path

from PySide6.QtCore import QObject, Signal, Slot
from PySide6.QtWidgets import QDialog, QFileDialog, QInputDialog, QLineEdit, QMessageBox, QVBoxLayout

from . import insight, project
from .config import PROVIDERS, get_setting, provider_config
from .library import Library
from .memory import ChatMemory


def _files_task(cancel, progress, root):
    base = Path(root).resolve()
    files = []
    for path, is_dir in project.iter_entries(base, cancel):
        if len(files) >= 3000:
            break
        files.append({
            "path": str(path),
            "name": path.relative_to(base).as_posix(),
            "directory": is_dir,
        })
    return files


def _restore_backup_task(cancel, progress, root, name):
    project.check_cancel(cancel)
    restored = insight.restore_backup(root, name)
    project.check_cancel(cancel)
    return restored


class ReactBridge(QObject):
    statusChanged = Signal(str)
    chunkReceived = Signal(str)
    responseComplete = Signal(str)
    responseFailed = Signal(str)
    projectLoaded = Signal(str)
    chatChanged = Signal(str)
    themeChanged = Signal(str)
    busyChanged = Signal(bool)
    filesLoaded = Signal(str)
    healthReady = Signal(str)
    backupsLoaded = Signal(str)
    libraryChanged = Signal(str)
    searchReady = Signal(str)
    noticeRaised = Signal(str, str)   # level, message -> toast
    pendingChanged = Signal(str)      # JSON list of proposed changes

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self._connect_events()

    def _connect_events(self):
        """Subscribe to the window's typed events (no method patching)."""
        events = self.window.events
        events.chunk.connect(self.chunkReceived)
        events.reply_done.connect(lambda reply, _count: self.responseComplete.emit(reply))
        events.reply_failed.connect(self.responseFailed)
        events.busy.connect(self.busyChanged)
        events.notice.connect(self.noticeRaised)
        events.pending_changed.connect(lambda: self.pendingChanged.emit(self.reviewChanges()))
        events.project_opened.connect(self._on_project_opened)
        events.progress.connect(self._on_progress)
        self._files_cache = []
        self._files_loading = False
        self._files_generation = 0

    def _on_progress(self, value):
        if isinstance(value, tuple) and len(value) == 2 and value[0] == "status" and isinstance(value[1], str):
            self.statusChanged.emit(value[1])

    def _on_project_opened(self, root):
        self._files_cache = []
        self._files_loading = False
        self._files_generation += 1
        self.projectLoaded.emit(root)

    def _project(self):
        return str(self.window.root) if self.window.root else ""

    def _memory(self):
        return ChatMemory()

    @Slot(result=str)
    def getState(self):
        root = self._project()
        return json.dumps({
            "project": root,
            "projectName": Path(root).name if root else "",
            "provider": self.window.provider.currentText(),
            "providers": list(PROVIDERS),
            "busy": self.window._active_job_id is not None,
            "status": self.window.status.text(),
            "theme": Library().data["theme"],
            "accent": Library().data["accent"],
            "chatCount": len(self._memory().chats(root, "")) if root else 0,
            "pending": len(self.window.pending),
            "canUndo": bool(self.window.history),
        })

    @Slot(result=str)
    def getSetup(self):
        """What the first-run checklist needs to know."""
        cfg = provider_config(self.window.provider.currentText())
        return json.dumps({
            "hasApiKey": bool(cfg["api_key"]),
            "hasModel": bool(cfg["model"]),
            "hasProject": bool(self.window.root),
        })

    @Slot(str, result=str)
    def copyText(self, text):
        from PySide6.QtWidgets import QApplication
        QApplication.clipboard().setText(text)
        return "ok"

    @Slot(result=str)
    def retryLast(self):
        self.window.retry()
        return "retrying"

    @Slot(str, result=str)
    def sendChat(self, prompt):
        if not prompt.strip():
            return "Request is empty"
        self.window.send(prompt)
        return "sent"

    @Slot(result=str)
    def stop(self):
        self.window.stop_task()
        return "stopped"

    @Slot(result=str)
    def openFolder(self):
        path = QFileDialog.getExistingDirectory(self.window, "Open folder")
        if path:
            self.window.load(path)
            return path
        return ""

    @Slot(result=str)
    def openZip(self):
        path = QFileDialog.getOpenFileName(self.window, "Open ZIP", "", "ZIP (*.zip)")[0]
        if path:
            self.window.load(path)
            return path
        return ""

    @Slot(str, result=str)
    def openPath(self, path):
        if not path:
            return ""
        self.window.load(path)
        return path

    @Slot(str, result=str)
    def setProvider(self, provider):
        if provider in PROVIDERS:
            self.window.provider.setCurrentText(provider)
            from .config import save_setting
            save_setting("DEFAULT_PROVIDER", provider)
            self.statusChanged.emit(f"Provider changed to {provider}")
            return provider
        return ""

    @Slot(result=str)
    def getHistory(self):
        root = self._project()
        if not root:
            return "[]"
        chat_id = self._memory().current(root)
        return json.dumps(self._memory().recent(100, root, chat_id))

    @Slot(result=str)
    def getChats(self):
        root = self._project()
        chats = self._memory().chats(root, "") if root else []
        return json.dumps([{"id": row[0], "title": row[1], "pinned": bool(row[2])} for row in chats])

    @Slot(result=str)
    def newChat(self):
        root = self._project()
        chat_id = self._memory().new_chat(root) if root else None
        self.chatChanged.emit(str(chat_id or ""))
        return str(chat_id or "")

    @Slot(str, result=str)
    def activateChat(self, chat_id):
        try:
            value = int(chat_id)
            self._memory().activate(value)
            self.chatChanged.emit(chat_id)
            return "ok"
        except (TypeError, ValueError):
            return "invalid"

    @Slot(str, result=str)
    def toggleChatPin(self, chat_id):
        try:
            self._memory().toggle_pin(int(chat_id))
            return "ok"
        except (TypeError, ValueError):
            return "invalid"

    @Slot(str, str, result=str)
    def renameChat(self, chat_id, title):
        try:
            self._memory().rename(int(chat_id), title)
            return "ok"
        except (TypeError, ValueError):
            return "invalid"

    @Slot(str, result=str)
    def deleteChat(self, chat_id):
        try:
            self._memory().delete(int(chat_id))
            return "ok"
        except (TypeError, ValueError):
            return "invalid"

    @Slot(result=str)
    def getFiles(self):
        root = self._project()
        if not root:
            return "[]"
        if self._files_cache:
            return json.dumps(self._files_cache)
        if not self._files_loading:
            self._files_loading = True
            generation = self._files_generation
            self.window._start_task(
                _files_task, (root,),
                lambda files: self._files_ready(files, generation),
                active=False,
                on_error=lambda error: self._files_failed(error, generation),
            )
        return "[]"

    def _files_ready(self, files, generation):
        if generation != self._files_generation:
            return
        self._files_loading = False
        self._files_cache = files
        self.filesLoaded.emit(json.dumps(files))

    def _files_failed(self, error, generation):
        if generation != self._files_generation:
            return
        self._files_loading = False
        self.statusChanged.emit(f"Could not list project files: {error}")

    @Slot(str, result=str)
    def readFile(self, path):
        try:
            if not self.window.root:
                return json.dumps({"error": "Open a project first."})
            root = Path(self._project()).resolve()
            item = Path(path).resolve(strict=True)
            if (not item.is_relative_to(root) or project.secret(item)
                    or project.protected(root, item) or not project._safe_text_file(root, item)):
                return json.dumps({"error": "This file is not available in the project editor."})
            return json.dumps({"path": str(item), "text": item.read_text("utf-8")})
        except (OSError, ValueError, RuntimeError) as exc:
            return json.dumps({"error": str(exc)})

    @Slot(str, str, result=str)
    def saveFile(self, path, text):
        try:
            if not self.window.root:
                return "Open a project first."
            root = Path(self._project()).resolve()
            item = Path(path).resolve(strict=True)
            if (not item.is_relative_to(root) or project.secret(item)
                    or project.protected(root, item) or not project._safe_text_file(root, item)):
                return "This file is not available in the project editor."
            if self.window._active_job_id is not None:
                return "Another operation is in progress."
            from .ui import save_file_task
            self.window._start_task(
                save_file_task, (item, text), self.window.file_saved,
                on_error=self.window.file_operation_failed,
            )
            return "saving"
        except (OSError, ValueError, RuntimeError) as exc:
            return str(exc)

    @Slot(result=str)
    def getSettings(self):
        provider = self.window.provider.currentText()
        cfg = provider_config(provider)
        return json.dumps({
            "provider": provider,
            "model": cfg["model"],
            "baseUrl": cfg["base_url"],
            "customInstructions": get_setting("CUSTOM_INSTRUCTIONS"),
            "temperature": get_setting("TEMPERATURE"),
            "timeout": get_setting("REQUEST_TIMEOUT", "60"),
            "hasApiKey": bool(cfg["api_key"]),
        })

    @Slot(str, str, str, str, str, result=str)
    def updateSettings(self, provider, model, base_url, instructions, temperature):
        try:
            if provider not in PROVIDERS:
                return "Unknown provider"
            from .config import save_setting
            prefix = provider.upper()
            save_setting("DEFAULT_PROVIDER", provider)
            save_setting(f"{prefix}_MODEL", model)
            if provider == "custom":
                save_setting("CUSTOM_BASE_URL", base_url)
            save_setting("CUSTOM_INSTRUCTIONS", instructions)
            save_setting("TEMPERATURE", temperature)
            self.window.provider.setCurrentText(provider)
            self.statusChanged.emit("Settings saved")
            return "ok"
        except Exception as exc:
            return str(exc)

    @Slot(str, result=str)
    def configureApiKey(self, provider):
        if provider not in PROVIDERS:
            return "Unknown provider."
        api_key, accepted = QInputDialog.getText(
            self.window, f"{provider.title()} API key", "API key:",
            QLineEdit.EchoMode.Password,
        )
        if not accepted:
            return "cancelled"
        from .config import save_setting
        save_setting(f"{provider.upper()}_API_KEY", api_key.strip())
        self.window.provider.setCurrentText(provider)
        save_setting("DEFAULT_PROVIDER", provider)
        self.statusChanged.emit(f"{provider} API key saved")
        return "ok"

    @Slot(str, result=str)
    def setTheme(self, theme):
        try:
            Library().set("theme", theme)
            self.themeChanged.emit(theme)
            return "ok"
        except Exception as exc:
            return str(exc)

    @Slot(result=str)
    def getPrompts(self):
        return json.dumps(Library().data["prompts"])

    @Slot(str, str, result=str)
    def savePrompt(self, name, text):
        name = name.strip()[:80]
        if not name or not text.strip():
            return "Prompt name and text are required."
        library = Library()
        library.data["prompts"][name] = text
        library.save()
        self.libraryChanged.emit(json.dumps(library.data["prompts"]))
        return "ok"

    @Slot(str, result=str)
    def deletePrompt(self, name):
        library = Library()
        if name not in library.data["prompts"]:
            return "Prompt not found."
        del library.data["prompts"][name]
        library.save()
        self.libraryChanged.emit(json.dumps(library.data["prompts"]))
        return "ok"

    @Slot(result=str)
    def getNotesTasks(self):
        key = self._project()
        library = Library()
        return json.dumps({
            "notes": library.data["notes"].get(key, ""),
            "tasks": library.data["tasks"].get(key, []),
        })

    @Slot(str, result=str)
    def saveNotes(self, notes):
        library = Library()
        library.data["notes"][self._project()] = notes
        library.save()
        return "ok"

    @Slot(str, result=str)
    def saveTasks(self, tasks_json):
        try:
            tasks = json.loads(tasks_json)
            if not isinstance(tasks, list) or any(
                not isinstance(item, list) or len(item) != 2 or not isinstance(item[0], str)
                or not isinstance(item[1], bool) for item in tasks
            ):
                return "Invalid task data."
            library = Library()
            library.data["tasks"][self._project()] = tasks
            library.save()
            return "ok"
        except (ValueError, OSError) as exc:
            return str(exc)

    @Slot(result=str)
    def runHealthCheck(self):
        root = self._project()
        if not root:
            return "Open a project first."
        from .pages import health_task
        self.window._start_task(
            health_task, (root,), self.healthReady.emit,
            active=False, on_error=lambda error: self.healthReady.emit(f"Health check failed: {error}"),
        )
        return "started"

    @Slot(str, result=str)
    def searchProject(self, term):
        root = self._project()
        if not root:
            return "Open a project first."
        if not term.strip():
            return "Enter text to search for."
        from .pages import search_task
        self.window._start_task(
            search_task, (root, term),
            lambda results: self.searchReady.emit(json.dumps(results)),
            active=False,
            on_error=lambda error: self.searchReady.emit(json.dumps({"error": str(error)})),
        )
        return "started"

    @Slot(result=str)
    def attachFiles(self):
        if not self.window.root:
            return "Open a project first."
        paths, _ = QFileDialog.getOpenFileNames(self.window, "Attach project files", str(self.window.root))
        root = Path(self.window.root).resolve()
        selected = []
        for value in paths:
            path = Path(value)
            try:
                resolved = path.resolve(strict=True)
                if (resolved.is_relative_to(root) and not project.secret(resolved)
                        and project._safe_text_file(root, resolved)):
                    selected.append(str(resolved))
            except (OSError, ValueError, RuntimeError):
                continue
        self.window._selected_files = set(selected)
        if selected:
            self.statusChanged.emit(f"{len(selected)} file(s) attached to the next request")
        return json.dumps([Path(path).relative_to(root).as_posix() for path in selected])

    @Slot(result=str)
    def getBackups(self):
        root = self._project()
        backups = insight.list_backups(root) if root else []
        return json.dumps([{"name": name, "files": names} for name, names in backups])

    @Slot(str, result=str)
    def restoreBackup(self, name):
        root = self._project()
        if not root:
            return "Open a project first."
        answer = QMessageBox.question(
            self.window, "Restore backup",
            "Restore this backup? Current versions will also be saved first.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return "cancelled"
        self.window._start_task(
            _restore_backup_task, (root, name),
            lambda count: self._backup_restored(count),
            active=False,
            on_error=lambda error: self.statusChanged.emit(f"Backup restore failed: {error}"),
        )
        return "started"

    def _backup_restored(self, count):
        self.statusChanged.emit(f"Restored {count} file(s)")
        self.backupsLoaded.emit(self.getBackups())

    @Slot(result=str)
    def getProjects(self):
        library = Library()
        recent = self.window.recent_items() if hasattr(self.window, "recent_items") else []
        paths = library.data["favorites"] + [path for path in recent if path not in library.data["favorites"]]
        return json.dumps([{"path": path, "name": Path(path).name, "favorite": path in library.data["favorites"]}
                           for path in paths if Path(path).exists()])

    @Slot(result=str)
    def createProject(self):
        self.window.new_project()
        return "opened"

    @Slot(str, result=str)
    def toggleFavorite(self, path):
        if not path or not Path(path).is_dir():
            return "Project folder not found."
        library = Library()
        favorite = library.toggle_favorite(path)
        return "added" if favorite else "removed"

    @Slot(result=str)
    def exportChat(self):
        self.window.export_chat()
        return "opened"

    @Slot(result=str)
    def openTools(self):
        self.window.palette()
        return "opened"

    @Slot(result=str)
    def openLegacyWorkspace(self):
        existing = getattr(self.window, "_legacy_dialog", None)
        if existing is not None and existing.isVisible():
            existing.raise_()
            existing.activateWindow()
            return "opened"
        shell = getattr(self.window, "_legacy_shell", None)
        if shell is None:
            return "Legacy workspace is unavailable."
        dialog = QDialog(self.window)
        dialog.setWindowTitle("Omni Agent - Full Workspace")
        dialog.resize(1180, 760)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(0, 0, 0, 0)
        shell.setParent(dialog)
        layout.addWidget(shell)
        shell.show()

        def restore_shell():
            shell.setParent(self.window._react_container)
            shell.hide()

        dialog.finished.connect(restore_shell)
        self.window._legacy_dialog = dialog
        dialog.show()
        return "opened"

    @Slot(result=str)
    def reviewChanges(self):
        root = Path(self._project()) if self.window.root else None
        out = []
        for path, _, diff in self.window.pending:
            try:
                name = Path(path).relative_to(root).as_posix() if root else str(path)
            except ValueError:
                name = str(path)
            lines = diff.splitlines()
            out.append({
                "path": name,
                "diff": diff,
                "added": sum(1 for l in lines if l.startswith("+") and not l.startswith("+++")),
                "removed": sum(1 for l in lines if l.startswith("-") and not l.startswith("---")),
                "isNew": not Path(path).exists(),
            })
        return json.dumps(out)

    @Slot(result=str)
    def applyChanges(self):
        """Apply the changes the user reviewed in the React diff view."""
        window = self.window
        if not window.pending:
            return "No pending changes"
        if window._active_job_id is not None:
            return "Another operation is in progress."
        from .ui import apply_task
        window.notify("Applying changes and saving backups...")
        window._start_task(
            apply_task, (window.root, window.pending), window.changes_applied,
            on_progress=window._task_progress, on_error=window.file_operation_failed,
        )
        return "applying"

    @Slot(result=str)
    def discardChanges(self):
        self.window.pending = []
        self.window.review.setEnabled(False)
        self.window.events.pending_changed.emit()
        self.window.notify("Proposed changes discarded.")
        return "ok"

    @Slot(result=str)
    def undoChanges(self):
        if not self.window.history:
            return "Nothing to undo"
        self.window.undo()
        return "undo started"

    @Slot(result=str)
    def exportZip(self):
        if not self.window.root:
            return "Open a project first"
        self.window.export()
        return "export started"

    @Slot(result=str)
    def runProject(self):
        if not self.window.root:
            return "Open a project first"
        self.window.prepare_run(str(self.window.root))
        return "run prepared"
