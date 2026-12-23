"""Conversation list, regenerate and reuse actions for the main window."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QInputDialog, QLineEdit, QListWidget,
                               QListWidgetItem, QMessageBox, QPushButton, QVBoxLayout)

from .memory import ChatMemory

WELCOME = "## What are we building?\nLoad a project, then ask a question or pick an action below."


class ChatActions:
    def busy(self):
        return self._active_job_id is not None or self._display_pending

    def project_key(self):
        return str(self.root or "")

    def show_messages(self, messages):
        self.log = [f"### {'You' if m['role'] == 'user' else 'Assistant'}\n{m['content']}" for m in messages]
        self.log = self.log or [WELCOME]
        self.reply, self.reply_parts, self.pending, self.sent = "", [], [], []
        self._retry_prompt = None
        self.review.setEnabled(False)
        self.retry_btn.setVisible(False)
        self.render()

    def new_chat(self):
        if self.busy():
            return
        ChatMemory().new_chat(self.project_key())
        self.show_messages([])
        self.status.setText("New chat started. Earlier chats are under Chats.")

    def reload_chat(self):
        self.show_messages(ChatMemory().recent(20, self.project_key()))

    def regenerate(self):
        if self.busy():
            return
        prompt = ChatMemory().last_prompt(self.project_key())
        if not prompt:
            return self.status.setText("Nothing to regenerate yet")
        self.send(prompt, retry=True)

    def reuse_prompt(self):
        prompt = ChatMemory().last_prompt(self.project_key())
        if prompt:
            self.input.setPlainText(prompt)
            self.input.setFocus()

    def show_chats(self):
        if self.busy():
            return
        memory, project = ChatMemory(), self.project_key()
        before = memory.current(project)
        dialog = QDialog(self)
        dialog.setWindowTitle("Chats")
        dialog.resize(520, 480)
        layout = QVBoxLayout(dialog)
        search = QLineEdit(placeholderText="Search titles and messages", clearButtonEnabled=True)
        listing = QListWidget()
        layout.addWidget(search)
        layout.addWidget(listing, 1)

        def refresh():
            listing.clear()
            for chat_id, title, pinned in memory.chats(project, search.text()):
                item = QListWidgetItem(("\U0001F4CC " if pinned else "") + title)
                item.setData(Qt.UserRole, (chat_id, title))
                listing.addItem(item)
            listing.setCurrentRow(0)

        def selected():
            item = listing.currentItem()
            return item.data(Qt.UserRole) if item else None

        def open_chat():
            if selected():
                memory.activate(selected()[0])
                dialog.accept()

        def rename():
            if selected():
                chat_id, title = selected()
                title, ok = QInputDialog.getText(dialog, "Rename chat", "Title:", QLineEdit.Normal, title)
                if ok:
                    memory.rename(chat_id, title)
                    refresh()

        def pin():
            if selected():
                memory.toggle_pin(selected()[0])
                refresh()

        def delete():
            if selected() and QMessageBox.question(
                    dialog, "Delete chat", f"Permanently delete \"{selected()[1]}\"?") == QMessageBox.Yes:
                memory.delete(selected()[0])
                refresh()

        row = QHBoxLayout()
        for text, action in (("Open", open_chat), ("Rename", rename), ("Pin / unpin", pin), ("Delete", delete)):
            control = QPushButton(text)
            control.setAutoDefault(False)
            control.clicked.connect(lambda _=False, run=action: run())
            row.addWidget(control)
        layout.addLayout(row)
        search.textChanged.connect(lambda _: refresh())
        listing.itemActivated.connect(lambda _: open_chat())
        refresh()
        dialog.exec()
        if memory.current(project) != before:  # otherwise keep any changes awaiting review
            self.reload_chat()
