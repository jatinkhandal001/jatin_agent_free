"""Tests that need no window: file safety, chat storage, redaction and documents."""
import sqlite3
import tempfile
import unittest
import zipfile
from contextlib import closing
from pathlib import Path

from omni_agent import project
from omni_agent.extras import redact
from omni_agent.memory import ChatMemory


def block(path, body):
    return f"<<<FILE {path}>>>\n{body}{project.END}\n"


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def write(self, name, data=b"v\n"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path


class FileSafety(Base):
    def test_large_file_is_never_editable(self):
        big = self.write("big.py", b"x = 1\n" * 20_000)
        notes = []
        text, sent = project.context(self.root, [str(big)], "fix", notes=notes)
        self.assertEqual(sent, [])
        self.assertIn("TRUNCATED", text)
        self.assertLessEqual(len(text), project.LIMIT)
        self.assertTrue(notes)
        items, skipped = project.changes(self.root, block("big.py", "x = 2\n"), sent)
        self.assertEqual((items, skipped), ([], ["big.py"]))

    def test_end_marker_inside_a_file_is_kept(self):
        self.write("a.py")
        body = 'S = """\n<<<FILE demo>>>\n<<<END>>>\n"""\nprint(1)\n'
        items, _ = project.changes(self.root, block("a.py", body), ["a.py"])
        self.assertEqual(items[0][1], body)

    def test_cut_off_block_is_reported(self):
        items, skipped = project.changes(self.root, "<<<FILE n.py>>>\nprint(", [])
        self.assertEqual((items, skipped), ([], ["n.py (cut off)"]))

    def test_protected_places_are_refused(self):
        reply = block(".git/hooks/pre-commit", "x\n") + block(".GIT./config", "x\n") + block(".omni_backup/a", "x\n")
        items, skipped = project.changes(self.root, reply, [])
        self.assertEqual(items, [])
        self.assertEqual(len(skipped), 3)

    def test_line_endings_and_bom_survive(self):
        path = self.write("w.py", b"\xef\xbb\xbfa\r\nb\r\n")
        project.apply(self.root, [(path, "a\nc\n", "")])
        self.assertEqual(path.read_bytes(), b"\xef\xbb\xbfa\r\nc\r\n")

    def test_export_keeps_project_folders_but_not_secrets(self):
        for name in ("src/a.py", "build/k.txt", "dist/x.js", ".git/HEAD", ".env", "c.pem", "node_modules/m.js"):
            self.write(name)
        with tempfile.TemporaryDirectory() as out:
            dest = Path(out) / "o.zip"
            project.export(self.root, dest)
            with zipfile.ZipFile(dest) as archive:
                self.assertEqual(sorted(archive.namelist()), [".git/HEAD", "build/k.txt", "dist/x.js", "src/a.py"])

    def test_ticked_documents_are_read_only(self):
        from docx import Document
        from openpyxl import Workbook
        document, book = Document(), Workbook()
        document.add_paragraph("quarterly plan")
        document.save(self.root / "p.docx")
        book.active.append(["region", 42])
        book.save(self.root / "s.xlsx")
        self.write("broken.pdf", b"not a pdf")
        notes = []
        chosen = [str(self.root / n) for n in ("p.docx", "s.xlsx", "broken.pdf")]
        text, sent = project.context(self.root, chosen, "summarise", notes=notes)
        self.assertIn("quarterly plan", text)
        self.assertIn("region\t42", text)
        self.assertEqual(sent, [])
        self.assertIn("broken.pdf", " ".join(notes))


class Redaction(unittest.TestCase):
    def test_new_patterns(self):
        for value in ("DB_PASSWORD=supersecret123", "tvly-" + "a" * 32, "postgres://u:hunter22pass@host/db"):
            self.assertEqual(redact(value)[1], 1, value)

    def test_ordinary_code_is_left_alone(self):
        for value in ('API_KEY=os.getenv("API_KEY")', "MAX_TOKENS=100000000", "token = request.token",
                      "https://example.com/a@b"):
            self.assertEqual(redact(value), (value, 0))


class Chats(Base):
    def memory(self):
        return ChatMemory(self.root / "c.sqlite3")

    def test_old_history_is_migrated_and_backed_up(self):
        with closing(sqlite3.connect(self.root / "c.sqlite3")) as con, con:
            con.execute("CREATE TABLE messages(id INTEGER PRIMARY KEY, project TEXT, role TEXT, content TEXT)")
            con.executemany("INSERT INTO messages(project,role,content) VALUES(?,?,?)",
                            [("p", "user", "old question"), ("p", "assistant", "old answer")])
        memory = self.memory()
        self.assertEqual([m["content"] for m in memory.recent(10, "p")], ["old question", "old answer"])
        self.assertEqual(memory.chats("p")[0][1], "old question")
        self.assertTrue((self.root / "c.sqlite3.bak").exists())
        self.assertEqual(len(self.memory().chats("p")), 1)  # second start changes nothing

    def test_new_chat_keeps_earlier_ones(self):
        memory = self.memory()
        memory.add("user", "first topic", "p")
        first = memory.current("p")
        second = memory.new_chat("p")
        self.assertNotEqual(first, second)
        self.assertEqual(memory.new_chat("p"), second)  # no pile of empty chats
        self.assertEqual(memory.recent(10, "p"), [])
        self.assertEqual([c[0] for c in memory.chats("p", "first")], [first])
        self.assertEqual(memory.chats("p", "100%"), [])
        memory.toggle_pin(first)
        self.assertEqual(memory.chats("p")[0][0], first)
        memory.activate(first)
        self.assertEqual(memory.current("p"), first)
        memory.delete(first)
        memory.add("assistant", "late reply", "p", first)
        self.assertEqual(memory.recent(10, "p"), [])

    def test_drop_last_reply_only_for_that_prompt(self):
        memory = self.memory()
        memory.add("user", "q", "p")
        memory.add("assistant", "a", "p")
        chat = memory.current("p")
        memory.drop_last_reply(chat, "other")
        self.assertEqual(len(memory.recent(10, "p")), 2)
        memory.drop_last_reply(chat, "q")
        self.assertEqual(len(memory.recent(10, "p")), 1)


if __name__ == "__main__":
    unittest.main()
