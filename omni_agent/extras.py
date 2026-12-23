"""Secret redaction, network retry, logging and Git branch helpers."""
import logging
import re
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path

MARK = "[REDACTED-SECRET]"
TOKENS = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)"
    r"|\b(?:sk-[A-Za-z0-9_-]{20,}|nvapi-[A-Za-z0-9_-]{20,}|gsk_[A-Za-z0-9]{20,}|gh[pousr]_[A-Za-z0-9]{30,}"
    r"|glpat-[A-Za-z0-9_-]{20,}|tvly-[A-Za-z0-9_-]{20,}|[sr]k_live_[A-Za-z0-9]{16,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{35})", re.S)
ASSIGNED = re.compile(
    r"""(?i)((?:api[_-]?key|secret|token|passw(?:or)?d)[\w-]*["']?\s*[:=]\s*(["']))([^"'\n]{8,})(\2)""")
# Unquoted .env-style assignments (upper-case names only, to avoid matching ordinary code).
ENV_ASSIGNED = re.compile(
    r"(?m)^([ \t]*(?:export[ \t]+)?[A-Z0-9_]*(?:API_?KEY|SECRET|TOKEN|PASSWORD|PASSWD)[A-Z0-9_]*[ \t]*=[ \t]*)"
    r"(?!\d+[ \t\r]*$)([^\s\"'#(){}$\[\]]{8,})(?=[ \t\r]*(?:#.*)?$)")
URL_PASSWORD = re.compile(r"(\b[a-z][a-z0-9+.-]*://[^\s/:@\"']*:)([^\s/@\"'{}$<>]+)(?=@)")
TRANSIENT = re.compile(r"(?i)timed? ?out|connection|\b(429|500|502|503|504)\b|rate limit")


def redact(text):
    """Return (clean_text, number_of_secrets_hidden). Pattern based, so not exhaustive."""
    text, first = TOKENS.subn(MARK, text)
    text, second = ASSIGNED.subn(lambda m: m[1] + MARK + m[4], text)
    text, third = ENV_ASSIGNED.subn(lambda m: m[1] + MARK, text)
    text, fourth = URL_PASSWORD.subn(lambda m: m[1] + MARK, text)
    return text, first + second + third + fourth


def stream_with_retry(make_stream, cancel=None, notify=None, delays=(1, 3)):
    """Retry temporary failures, but never after output has started."""
    cancel = cancel or threading.Event()
    for attempt in range(len(delays) + 1):
        started = False
        try:
            for part in make_stream():
                started = True
                yield part
            return
        except Exception as exc:
            if started or attempt == len(delays) or not TRANSIENT.search(str(exc)):
                raise
            if notify:
                notify(f"Network problem. Retrying ({attempt + 1}/{len(delays)})...")
            if cancel.wait(delays[attempt]):
                return


def setup_logging(folder):
    try:
        Path(folder).mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(Path(folder) / "omni.log", maxBytes=500_000, backupCount=2, encoding="utf-8")
    except OSError:
        return
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logging.getLogger("omni").addHandler(handler)


def git_branch(root):
    """Read .git/HEAD directly: running git inside an untrusted project can execute its hooks or filters."""
    try:
        head = (Path(root) / ".git" / "HEAD").read_text("utf-8")[:200].strip()
    except (OSError, UnicodeError):
        return ""
    return head.removeprefix("ref: refs/heads/") if head.startswith("ref:") else head[:8]
