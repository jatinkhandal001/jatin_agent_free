import os
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QWidget, QVBoxLayout

try:
    from PySide6.QtWebChannel import QWebChannel
    from PySide6.QtWebEngineWidgets import QWebEngineView
except ImportError:
    QWebChannel = None
    QWebEngineView = None

from .react_bridge import ReactBridge


def attach_react_shell(window, dist_dir):
    if (QWebChannel is None or QWebEngineView is None
            or os.environ.get("QT_QPA_PLATFORM", "").casefold() == "offscreen"):
        return None

    bridge = ReactBridge(window)
    channel = QWebChannel(window)
    channel.registerObject("omni", bridge)

    container = QWidget(window)
    layout = QVBoxLayout(container)
    layout.setContentsMargins(0, 0, 0, 0)
    view = QWebEngineView(container)
    view.page().setWebChannel(channel)
    index = dist_dir / "index.html"
    layout.addWidget(view)
    legacy_shell = window.takeCentralWidget()
    if legacy_shell is not None:
        legacy_shell.setParent(container)
        legacy_shell.hide()
        window._legacy_shell = legacy_shell
    window.setCentralWidget(container)
    window._react_view = view
    window._react_bridge = bridge
    window._react_channel = channel
    window._react_container = container
    if index.exists():
        from PySide6.QtWebEngineCore import QWebEngineSettings
        s = view.settings()
        s.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, True)
        s.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
        view.load(QUrl.fromLocalFile(str(index)))
    else:
        view.setHtml(
            "<html><body style='font-family:Segoe UI;background:#101116;color:#f5f6fa'>"
            "<h2>Omni Agent V6 frontend not built</h2>"
            "<p>Run <code>npm install</code> and <code>npm run build</code> in <code>frontend</code>.</p>"
            "</body></html>"
        )
    return view, bridge
