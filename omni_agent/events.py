"""Typed event channel between the Qt window (core) and any front end.

The window owns the state and emits these signals. Front ends (the React
bridge today, anything else tomorrow) only subscribe; nothing patches window
methods any more.
"""
from PySide6.QtCore import QObject, Signal


class AppEvents(QObject):
    chunk = Signal(str)               # streamed assistant text
    reply_done = Signal(str, int)     # full reply, number of proposed file changes
    reply_failed = Signal(str)        # human-readable error
    busy = Signal(bool)               # a foreground job started/stopped
    progress = Signal(object)         # raw task progress, e.g. ("status", "...")
    project_opened = Signal(str)      # project root
    pending_changed = Signal()        # proposed changes were created, applied or discarded
    notice = Signal(str, str)         # level ("info" | "success" | "error"), message
