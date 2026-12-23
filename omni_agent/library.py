"""Prompts, notes, tasks, favourites and appearance, kept in one JSON file."""
import json
import os
from pathlib import Path

from .config import APP_DIR

STARTERS = {
    "Code review": "Review this code for bugs, security problems and unclear parts. Name file and line.",
    "Fix an error": "I get this error. Find the root cause and fix it:\n",
    "Add a feature": "Add this feature while keeping existing behaviour:\n",
    "Security audit": "Audit this project for security problems and rank them by severity.",
    "Explain simply": "Explain this project to a beginner in simple words.",
    "Improve speed": "Find the biggest performance problems and fix the most important one.",
}


class Library:
    def __init__(self, path=None):
        self.path = Path(path) if path else APP_DIR / "data" / "library.json"
        self.data = {"prompts": dict(STARTERS), "notes": {}, "tasks": {}, "favorites": [],
                     "theme": "light", "accent": "Teal"}
        try:
            saved = json.loads(self.path.read_text("utf-8"))
            self.data.update({k: v for k, v in saved.items() if k in self.data})
        except FileNotFoundError:
            pass
        except (ValueError, OSError, AttributeError):
            try:  # keep an unreadable file for recovery instead of overwriting it
                os.replace(self.path, self.path.with_suffix(".broken"))
            except OSError:
                pass

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.data, indent=2), "utf-8")
        os.replace(temporary, self.path)

    def set(self, key, value):
        self.data[key] = value
        self.save()

    def toggle_favorite(self, root):
        items = self.data["favorites"]
        items.remove(root) if root in items else items.insert(0, root)
        self.save()
        return root in items
