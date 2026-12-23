"""Colours, stylesheet and code highlighting for the desktop UI."""
import re
from PySide6.QtGui import QColor, QSyntaxHighlighter, QTextCharFormat, QTextFormat

PALETTES = {
    "light": {"bg": "#F2F4F7", "panel": "#FFFFFF", "field": "#FFFFFF", "line": "#DEE3EA",
              "text": "#172033", "muted": "#667085", "button": "#F7F8FA", "hover": "#EDF1F5"},
    "dark": {"bg": "#111827", "panel": "#172033", "field": "#1D293D", "line": "#334155",
             "text": "#F1F5F9", "muted": "#A8B2C1", "button": "#243247", "hover": "#304159"},
}
ACCENTS = {"Teal": "#0F766E", "Indigo": "#4F46E5", "Orange": "#C2410C", "Rose": "#BE123C"}
MUTED = "#80858E"  # readable on both themes


def stylesheet(mode="light", accent="Teal"):
    c = PALETTES.get(mode, PALETTES["light"])
    a = ACCENTS.get(accent, ACCENTS["Teal"])
    return f"""
* {{font-family:'Segoe UI Variable','Segoe UI';font-size:13px;color:{c['text']};}}
QMainWindow,QDialog,QMessageBox,QMenu,QMenuBar {{background:{c['bg']};}}
#side {{background:{c['panel']};border:1px solid {c['line']};border-radius:14px;}}
#nav {{background:{c['panel']};border:1px solid {c['line']};border-radius:14px;padding:10px;font-size:14px;}}
#nav::item {{padding:10px 12px;border-radius:8px;color:{c['muted']};}}
#nav::item:hover {{background:{c['hover']};color:{c['text']};}}
#nav::item:selected {{background:{a};color:#FFFFFF;font-weight:600;}}
#title {{font-size:24px;font-weight:700;letter-spacing:-1px;}}
#muted {{color:{c['muted']};font-size:12px;}}
#status {{background:{c['panel']};border:1px solid {c['line']};border-radius:10px;padding:7px 10px;color:{c['muted']};}}
#chat {{background:{c['panel']};border:1px solid {c['line']};border-radius:12px;padding:16px;font-size:14px;}}
#composer {{background:{c['field']};border:1px solid {c['line']};border-radius:12px;padding:10px 12px;font-size:14px;}}
#composer:focus {{border:2px solid {a};padding:9px 11px;}}
QTextBrowser,QTreeWidget,QListWidget,QPlainTextEdit,QLineEdit,QComboBox {{background:{c['field']};border:1px solid {c['line']};border-radius:8px;padding:7px;selection-background-color:{a};selection-color:#FFFFFF;}}
QListWidget::item {{padding:7px 8px;border-radius:6px;}}
QListWidget::item:selected {{background:{a};color:#FFFFFF;}}
QTreeWidget::item {{height:26px;padding:2px;}}
QTextBrowser:focus,QTreeWidget:focus,QLineEdit:focus,QPlainTextEdit:focus,QComboBox:focus {{border:2px solid {a};}}
QPushButton {{background:{c['button']};border:1px solid {c['line']};border-radius:8px;padding:8px 12px;font-weight:500;}}
QPushButton:hover {{background:{c['hover']};border-color:{c['muted']};}}
QPushButton:pressed {{background:{c['line']};}}
QPushButton:focus {{border:2px solid {a};}}
QPushButton:disabled {{color:{c['muted']};}}
#primary {{background:{a};color:#FFFFFF;font-weight:600;}}
#primary:hover {{background:{a};border-color:#FFFFFF;}}
#primary:disabled {{background:{c['button']};color:{c['muted']};}}
QMenu {{border:1px solid {c['line']};padding:6px;border-radius:10px;}}
QMenu::item {{padding:8px 22px;border-radius:6px;}}
QMenu::item:selected,QMenuBar::item:selected {{background:{a};color:#FFFFFF;}}
QScrollBar:vertical {{background:transparent;width:9px;margin:4px;}}
QScrollBar::handle:vertical {{background:{c['line']};border-radius:4px;min-height:32px;}}
QScrollBar::add-line,QScrollBar::sub-line {{height:0;width:0;}}
QSplitter::handle {{background:transparent;width:10px;}}
QTabWidget::pane {{border:1px solid {c['line']};border-radius:10px;}}
"""


STYLE = stylesheet()

RULES = [
    (r"\b(def|class|return|if|elif|else|for|while|try|except|finally|with|as|import|from|in|not|and|or|"
     r"None|True|False|function|const|let|var|new|async|await|export|default|public|static|void)\b", "#7C5CE0"),
    (r"\b\d+(\.\d+)?\b", "#B8690F"),
    (r"(\"(\\.|[^\"\\])*\"|'(\\.|[^'\\])*')", "#23875A"),
    (r"(^\s*#.*|(?<!:)//.*|\s#\s.*)", "#80858E"),
]


class CodeHighlighter(QSyntaxHighlighter):
    """Colours code lines only; prose is left untouched."""

    def __init__(self, document):
        super().__init__(document)
        self.rules = []
        for pattern, colour in RULES:
            fmt = QTextCharFormat()
            fmt.setForeground(QColor(colour))
            self.rules.append((re.compile(pattern), fmt))

    def highlightBlock(self, text):
        if len(text) > 500:  # keep streaming smooth on minified files
            return
        block = self.currentBlock()
        start = block.begin()
        fenced = block.blockFormat().hasProperty(QTextFormat.BlockCodeFence)
        if not fenced and (start.atEnd() or not start.fragment().charFormat().fontFixedPitch()):
            return
        for pattern, fmt in self.rules:
            for match in pattern.finditer(text):
                # Qt counts UTF-16 units, Python counts code points
                offset = len(text[:match.start()].encode("utf-16-le", "replace")) // 2
                length = len(match[0].encode("utf-16-le", "replace")) // 2
                self.setFormat(offset, length, fmt)


class DiffHighlighter(QSyntaxHighlighter):
    def highlightBlock(self, text):
        for prefix, colour in (("+++", MUTED), ("---", MUTED), ("@@", "#7C5CE0"), ("+", "#23875A"), ("-", "#D64557")):
            if text.startswith(prefix):
                self.setFormat(0, len(text.encode("utf-16-le", "replace")) // 2, QColor(colour))
                return
