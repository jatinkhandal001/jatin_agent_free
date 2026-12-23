import difflib
import heapq
import os
import re
import secrets
import shutil
import stat
import time
import zipfile
from pathlib import Path, PurePosixPath

from .config import APP_DIR
from .documents import DOCUMENTS, MAX_DOCUMENT_BYTES, extract_text

SKIP = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".omni_backup"}
TEXT = set(".py .js .jsx .ts .tsx .php .html .css .scss .json .md .txt .yml .yaml .toml .ini .sql .java .c .cpp .h .cs .go .rs .sh .bat .xml .vue".split())
TEXT_NAMES = {"dockerfile", "makefile", ".gitignore", ".dockerignore", ".env.example"}
# Extraction and export keep build output; only dependencies, caches and our backups are left out.
EXPORT_SKIP = {"node_modules", ".venv", "venv", "__pycache__", ".omni_backup"}
# A random end marker, so text inside a file can never close its own block.
NONCE = secrets.token_hex(3)
END = f"<<<END:{NONCE}>>>"
HEADER = re.compile(r"^<<<FILE (.+?)>>>\r?\n", re.M)
END_LINE = re.compile(rf"^{re.escape(END)}[ \t\r]*$", re.M)
ANY_END = re.compile(r"<<<END(?::[0-9a-f]+)?>>>")
# For display and copying only. Never use this to decide what to write to disk.
BLOCK = re.compile(r"^<<<FILE (.+?)>>>\n(.*?)^<<<END:[0-9a-f]+>>>", re.S | re.M)
LIMIT = 60_000
MAX_FILE_BYTES = 1_000_000
MAX_RANKED_FILES = 500
CHUNK_SIZE = 1024 * 1024


class OperationCancelled(Exception):
    pass


def check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise OperationCancelled()


def secret(p):
    return p.name.startswith(".env") and p.name != ".env.example" or p.suffix.lower() in {".pem", ".key"}


def parse_blocks(reply):
    """Return ([(path, body)], [paths whose block was never closed])."""
    blocks, incomplete, position = [], [], 0
    while True:
        header = HEADER.search(reply, position)
        if not header:
            return blocks, incomplete
        end = END_LINE.search(reply, header.end())
        if not end:
            incomplete.append(header[1])
            position = header.end()
            continue
        blocks.append((header[1], reply[header.end():end.start()]))
        position = end.end()


def open_source(path, cancel=None, progress=None):
    """Return a project folder, safely extracting supported ZIP contents."""
    path = Path(path)
    if path.is_dir():
        return path.resolve()

    dest = APP_DIR / "workspace" / f"{path.stem}-{time.time_ns()}"
    dest.mkdir(parents=True, exist_ok=False)
    try:
        with zipfile.ZipFile(path) as archive:
            members = []
            total = 0
            infos = archive.infolist()
            for index, info in enumerate(infos, start=1):
                check_cancel(cancel)
                if progress and index % 1000 == 0:
                    progress(("index", index, len(infos)))
                relative = PurePosixPath(info.filename.replace("\\", "/"))
                if relative.is_absolute() or not relative.parts or ".." in relative.parts or ":" in relative.parts[0]:
                    raise ValueError(f"Unsafe path in ZIP: {info.filename}")
                if any(part in EXPORT_SKIP or part == ".git" for part in relative.parts) or any(
                    part.startswith(".env") and part != ".env.example" or Path(part).suffix.lower() in {".pem", ".key"}
                    for part in relative.parts
                ):
                    continue
                if stat.S_ISLNK(info.external_attr >> 16):
                    continue
                total += info.file_size
                if total > 500_000_000:
                    raise ValueError("ZIP is larger than 500 MB when unpacked.")
                members.append((info, relative))

            copied = 0
            for index, (info, relative) in enumerate(members, start=1):
                check_cancel(cancel)
                if progress and index % 500 == 0:
                    progress(("extract", copied, total, index, len(members)))
                target = dest.joinpath(*relative.parts)
                if info.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as source, target.open("wb") as output:
                    while True:
                        check_cancel(cancel)
                        block = source.read(CHUNK_SIZE)
                        if not block:
                            break
                        output.write(block)
                        copied += len(block)
                        if progress and copied % (8 * CHUNK_SIZE) < len(block):
                            progress((copied, total))
                if progress and index % 1000 == 0:
                    progress(("extract", copied, total, index, len(members)))
        return dest.resolve()
    except Exception:
        shutil.rmtree(dest, ignore_errors=True)
        raise


def iter_entries(root, cancel=None, progress=None, skip=SKIP):
    """Yield (path, is_directory) without descending into excluded directories."""
    root = Path(root)
    pending = [root]
    count = 0
    while pending:
        check_cancel(cancel)
        directory = pending.pop()
        try:
            with os.scandir(directory) as scan:
                subdirs = []
                for entry in scan:
                    check_cancel(cancel)
                    path = Path(entry.path)
                    try:
                        is_dir = entry.is_dir(follow_symlinks=False)
                        if entry.is_symlink() or secret(path) or (is_dir and entry.name in skip):
                            continue
                    except OSError:
                        continue
                    count += 1
                    if count % 500 == 0 and progress:
                        progress(count)
                    yield path, is_dir
                    if is_dir:
                        subdirs.append(path)
        except OSError as exc:
            raise OSError(f"Could not scan {directory}: {exc}") from exc
        pending.extend(reversed(subdirs))


def iter_files(root, cancel=None, progress=None, skip=SKIP):
    for path, is_dir in iter_entries(root, cancel, progress, skip=skip):
        if not is_dir:
            yield path


def files(root, cancel=None, progress=None):
    return list(iter_files(root, cancel, progress))


def _safe_text_file(root, path):
    try:
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or (
                path.suffix.lower() not in TEXT and path.name.lower() not in TEXT_NAMES):
            return False
        if not path.resolve().is_relative_to(root):
            return False
        return info.st_size <= MAX_FILE_BYTES
    except FileNotFoundError:
        return False


def _read_text(path, max_chars):
    with path.open("rb") as source:
        max_bytes = max_chars * 4 + 4
        sample = source.read(min(8192, max_bytes))
        if b"\0" in sample:
            return None
        remainder = max_bytes - len(sample)
        body = sample + (source.read(remainder) if remainder > 0 else b"")
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError:
        return None
    if "\0" in text:
        return None
    return text if len(text) <= max_chars else text[:max_chars]


def _safe_document(root, path):
    try:
        info = path.lstat()
        return (stat.S_ISREG(info.st_mode) and path.suffix.lower() in DOCUMENTS and not secret(path)
                and path.resolve().is_relative_to(root) and info.st_size <= MAX_DOCUMENT_BYTES)
    except FileNotFoundError:
        return False


def context(root, chosen, question, cancel=None, progress=None, notes=None):
    """Rank and read a bounded set of safe text files for a model request."""
    root = Path(root).resolve()
    words = set(re.findall(r"\w{3,}", question.lower()))

    def score(path):
        name = path.relative_to(root).as_posix().lower()
        return sum(word in name for word in words) * 5 + path.name.lower().startswith(
            ("readme", "main", "app", "index", "package", "requirements")
        )

    if chosen:
        candidates = (Path(path) for path in chosen)
    else:
        candidates = iter_files(root, cancel)
    tree, tree_size = [], len("PROJECT FILES:\n")
    best = []
    sequence = 0
    for path in candidates:
        check_cancel(cancel)
        # Documents are read only when ticked: parsing every PDF on each request is slow.
        if not _safe_text_file(root, path) and not (chosen and _safe_document(root, path)):
            if chosen and notes is not None:
                notes.append(f"{path.name}: not readable (type or size)")
            continue
        sequence += 1
        if not chosen and len(tree) < 300:
            relative = path.relative_to(root).as_posix()
            if tree_size + len(relative) + 1 <= LIMIT // 4:
                tree.append(relative)
                tree_size += len(relative) + 1
        heapq.heappush(best, (score(path), -sequence, path))
        if len(best) > MAX_RANKED_FILES:
            heapq.heappop(best)
        if progress and sequence % 500 == 0:
            progress(("Scanning files", sequence))
    ranked = [entry[2] for entry in sorted(best, reverse=True)]
    if chosen:
        for path in iter_files(root, cancel):
            if len(tree) >= 300:
                break
            relative = path.relative_to(root).as_posix()
            if tree_size + len(relative) + 1 <= LIMIT // 4:
                tree.append(relative)
                tree_size += len(relative) + 1

    manifest = f"PROJECT FILES:\n" + "\n".join(tree)
    out = [manifest]
    used, sent = len(manifest), []
    for index, path in enumerate(ranked, start=1):
        check_cancel(cancel)
        rel = path.relative_to(root).as_posix()
        document = path.suffix.lower() in DOCUMENTS
        header = f"--- {rel}{' (document, read-only)' if document else ''} ---\n"
        remaining = LIMIT - used - len(header) - 2
        body = None
        if remaining > 0:
            if document:
                try:
                    body = extract_text(path, remaining + 1)
                except Exception as exc:
                    if notes is not None:
                        notes.append(f"{rel}: could not be read ({exc})")
                    continue
            else:
                body = _read_text(path, min(MAX_FILE_BYTES, remaining + 1))
                if body is None:
                    continue
        if body is None or len(body) > remaining:
            # Never present part of a file as editable: a rewrite would delete the rest.
            if body and chosen:
                header = f"--- {rel} (TRUNCATED, read-only: do not rewrite) ---\n"
                part = body[:max(0, LIMIT - used - len(header) - 2)]
                out.append(header + part)
                used += len(header) + len(part) + 2
            if chosen and notes is not None:
                notes.append(f"{rel}: too large to send in full, so it cannot be edited")
            continue
        out.append(header + body)
        used += len(header) + len(body) + 2
        if not document:
            sent.append(rel)
        if progress and index % 20 == 0:
            progress(("Preparing context", index))
    return "\n\n".join(out), sent


def protected(root, target):
    """True for places the model must never write: Git internals and our backups."""
    for part in target.relative_to(root).parts:
        name = part.rstrip(". ").lower()
        if name in {".git", ".omni_backup"} or name.startswith("git~"):
            return True
    return False


def changes(root, reply, sent, cancel=None, progress=None):
    """Parse file blocks. Refuse paths outside the project and unseen files."""
    root = Path(root).resolve()
    result, skipped = [], []
    blocks, incomplete = parse_blocks(reply)
    for index, (rel, body) in enumerate(blocks, start=1):
        check_cancel(cancel)
        target = (root / rel.strip()).resolve()
        if (not target.is_relative_to(root) or secret(target) or protected(root, target)
                or target.suffix.lower() in DOCUMENTS
                or (target.exists() and target.relative_to(root).as_posix() not in sent)):
            skipped.append(rel)
            continue
        old = target.read_text("utf-8", errors="replace") if target.exists() else ""
        diff = "".join(difflib.unified_diff(old.splitlines(True), body.splitlines(True), rel, rel))
        result.append((target, body, diff))
        if progress and index % 10 == 0:
            progress(("Preparing review", index))
    skipped += [f"{rel} (cut off)" for rel in incomplete]
    return result, skipped


def write_text_keeping_style(target, body):
    """Write UTF-8, keeping an existing file's CRLF line endings and BOM."""
    old = target.read_bytes() if target.exists() else b""
    text = body.replace("\r\n", "\n")
    if b"\r\n" in old:
        text = text.replace("\n", "\r\n")
    data = text.encode("utf-8")
    bom = b"\xef\xbb\xbf"
    if old.startswith(bom) and not data.startswith(bom):
        data = bom + data
    target.write_bytes(data)


def apply(root, items, cancel=None, progress=None):
    backup = Path(root) / ".omni_backup" / f"{time.strftime('%Y%m%d-%H%M%S')}-{time.time_ns()}"
    for index, (target, body, _) in enumerate(items, start=1):
        check_cancel(cancel)
        if target.exists():
            copy = backup / target.relative_to(root)
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, copy)
        target.parent.mkdir(parents=True, exist_ok=True)
        write_text_keeping_style(target, body)
        if progress:
            progress((index, len(items)))


def export(root, dest, cancel=None, progress=None):
    root, dest = Path(root), Path(dest)
    temporary = dest.with_name(f".{dest.name}.{time.time_ns()}.tmp")
    try:
        with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as archive:
            count = 0
            for path in iter_files(root, cancel, skip=EXPORT_SKIP):
                check_cancel(cancel)
                if path.resolve() in {dest.resolve(), temporary.resolve()}:
                    continue
                archive.write(path, path.relative_to(root))
                count += 1
                if progress and count % 100 == 0:
                    progress(count)
        check_cancel(cancel)
        temporary.replace(dest)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
