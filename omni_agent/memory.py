"""Chat history. Each project has any number of conversations."""
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from .config import APP_DIR

NEW_TITLE = "New chat"


def make_title(text):
    line = (text.strip().splitlines() or [""])[0].strip()
    return line[:60] or NEW_TITLE


class ChatMemory:
    def __init__(self, path=None):
        self.path = Path(path) if path else APP_DIR / "data" / "chats.sqlite3"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._setup()

    def _connect(self):
        return sqlite3.connect(self.path, timeout=10)

    def _run(self, sql, args=()):
        with closing(self._connect()) as con, con:
            return con.execute(sql, args).fetchall()

    def _setup(self):
        with closing(self._connect()) as con:
            con.isolation_level = None  # explicit transaction, so the migration is all or nothing
            columns = [row[1] for row in con.execute("PRAGMA table_info(messages)")]
            if columns and "chat_id" not in columns:
                backup = self.path.with_name(self.path.name + ".bak")
                if not backup.exists():
                    with closing(sqlite3.connect(backup)) as copy:
                        con.backup(copy)
            con.execute("BEGIN IMMEDIATE")
            try:
                con.execute("CREATE TABLE IF NOT EXISTS messages("
                            "id INTEGER PRIMARY KEY, project TEXT, role TEXT, content TEXT)")
                con.execute("CREATE TABLE IF NOT EXISTS chats(id INTEGER PRIMARY KEY AUTOINCREMENT, "
                            "project TEXT, title TEXT, pinned INTEGER DEFAULT 0, active INTEGER)")
                if "chat_id" not in [row[1] for row in con.execute("PRAGMA table_info(messages)")]:
                    con.execute("ALTER TABLE messages ADD COLUMN chat_id INTEGER")
                    for (project,) in con.execute("SELECT DISTINCT project FROM messages").fetchall():
                        first = con.execute("SELECT content FROM messages WHERE project IS ? AND role='user' "
                                            "ORDER BY id LIMIT 1", (project,)).fetchone()
                        chat_id = con.execute(
                            "INSERT INTO chats(project,title,active) VALUES(?,?,?)",
                            (project, make_title(first[0] if first else ""), time.time_ns())).lastrowid
                        con.execute("UPDATE messages SET chat_id=? WHERE project IS ?", (chat_id, project))
                con.execute("CREATE INDEX IF NOT EXISTS messages_chat ON messages(chat_id, id)")
                con.execute("COMMIT")
            except Exception:
                con.execute("ROLLBACK")
                raise

    def _create(self, project):
        with closing(self._connect()) as con, con:
            return con.execute("INSERT INTO chats(project,title,active) VALUES(?,?,?)",
                               (project, NEW_TITLE, time.time_ns())).lastrowid

    def current(self, project):
        rows = self._run("SELECT id FROM chats WHERE project=? ORDER BY active DESC, id DESC LIMIT 1", (project,))
        return rows[0][0] if rows else self._create(project)

    def new_chat(self, project):
        chat_id = self.current(project)
        if not self._run("SELECT 1 FROM messages WHERE chat_id=? LIMIT 1", (chat_id,)):
            return chat_id  # already empty
        return self._create(project)

    def activate(self, chat_id):
        self._run("UPDATE chats SET active=? WHERE id=?", (time.time_ns(), chat_id))

    def add(self, role, content, project, chat_id=None):
        chat_id = chat_id or self.current(project)
        row = self._run("SELECT title FROM chats WHERE id=?", (chat_id,))
        if not row:
            return  # deleted while a reply was still arriving
        self._run("INSERT INTO messages(project,role,content,chat_id) VALUES(?,?,?,?)",
                  (project, role, content, chat_id))
        if role == "user" and row[0][0] == NEW_TITLE:
            self.rename(chat_id, make_title(content))

    def recent(self, limit, project, chat_id=None):
        rows = self._run("SELECT role,content FROM messages WHERE chat_id=? ORDER BY id DESC LIMIT ?",
                         (chat_id or self.current(project), limit))
        return [{"role": r, "content": c} for r, c in reversed(rows)]

    def chats(self, project, query=""):
        """Return [(id, title, pinned)], pinned first, matching titles or message text."""
        like = "%" + query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        return self._run(
            "SELECT id,title,pinned FROM chats c WHERE project=? AND (title LIKE ? ESCAPE '\\' OR EXISTS("
            "SELECT 1 FROM messages m WHERE m.chat_id=c.id AND m.content LIKE ? ESCAPE '\\')) "
            "ORDER BY pinned DESC, active DESC", (project, like, like))

    def rename(self, chat_id, title):
        self._run("UPDATE chats SET title=? WHERE id=?", (title.strip()[:80] or NEW_TITLE, chat_id))

    def toggle_pin(self, chat_id):
        self._run("UPDATE chats SET pinned=1-pinned WHERE id=?", (chat_id,))

    def delete(self, chat_id):
        with closing(self._connect()) as con, con:
            con.execute("DELETE FROM messages WHERE chat_id=?", (chat_id,))
            con.execute("DELETE FROM chats WHERE id=?", (chat_id,))

    def last_prompt(self, project):
        rows = self._run("SELECT content FROM messages WHERE chat_id=? AND role='user' ORDER BY id DESC LIMIT 1",
                         (self.current(project),))
        return rows[0][0] if rows else ""

    def drop_last_reply(self, chat_id, prompt):
        """Remove the newest reply, only if it answers this prompt."""
        rows = self._run("SELECT id,role,content FROM messages WHERE chat_id=? ORDER BY id DESC LIMIT 2", (chat_id,))
        if len(rows) == 2 and rows[0][1] == "assistant" and rows[1][1:] == ("user", prompt):
            self._run("DELETE FROM messages WHERE id=?", (rows[0][0],))
