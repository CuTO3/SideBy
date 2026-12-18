"""无边框 Python 桌面宿主。只允许加载随程序分发的资源。"""

import logging
import tomllib
from pathlib import Path

from PySide6.QtCore import QFile, QIODevice, QStandardPaths, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import (
    QWebEnginePage,
    QWebEngineProfile,
    QWebEngineScript,
    QWebEngineSettings,
    QWebEngineUrlRequestInterceptor,
)
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication

from src.frontend.widgets import Overlay
from src.utils.paths import ROOT, config_for

from .bridge import Bridge

ASSETS = ROOT / "assets/classic"
LOG = logging.getLogger(__name__)


def sizes():
    defaults = {
        "width": 1190,
        "height": 780,
        "min_width": 920,
        "min_height": 680,
        "mini_width": 480,
        "mini_height": 270,
    }
    try:
        values = tomllib.loads(
            config_for(__file__, "src/classic/window.toml").read_text(encoding="utf-8-sig")
        )
        if set(values) != set(defaults) or not all(
            type(i) is int and 180 <= i <= 7680 for i in values.values()
        ):
            raise ValueError("size")
        return values
    except (OSError, ValueError):
        LOG.warning("窗口配置无效，恢复原始尺寸")
        return defaults


class LocalFiles(QWebEngineUrlRequestInterceptor):
    def interceptRequest(self, info):
        url = info.requestUrl()
        if url.scheme() in ("data", "blob", "qrc"):
            return
        if url.isLocalFile() and Path(url.toLocalFile()).resolve().is_relative_to(ASSETS):
            return
        info.block(True)


class Page(QWebEnginePage):
    def acceptNavigationRequest(self, url, kind, main):
        return (
            main
            and kind != QWebEnginePage.NavigationType.NavigationTypeReload
            and url == QUrl.fromLocalFile(str(ASSETS / "index.html"))
        )

    def javaScriptConsoleMessage(self, level, message, line, source):
        if level == QWebEnginePage.JavaScriptConsoleMessageLevel.ErrorMessageLevel:
            LOG.error("界面脚本异常 %s:%s %s", source.rsplit("/", 1)[-1], line, message[:160])


class Window(QWebEngineView):
    """载入旧版布局，窗口、剪贴板、小窗和弹幕层均由 Qt 控制。"""

    def __init__(self, folder=None):
        super().__init__()
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
        self.setWindowIcon(QIcon(str(ROOT / "assets/icons/icon.ico")))
        self.setAcceptDrops(False)
        self.setContextMenuPolicy(Qt.NoContextMenu)
        self.cfg = c = sizes()
        self.resize(c["width"], c["height"])
        self.setMinimumSize(c["min_width"], c["min_height"])
        self.previous = None
        self.was_max = False
        self.overlay = Overlay(self)
        self.animation = QTimer(self)
        self.animation.timeout.connect(self.overlay.update)
        self.pin_timer = QTimer(self)
        self.pin_timer.timeout.connect(self.overlay.pin)
        if folder is None:
            folder = Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))
            self.profile = QWebEngineProfile("classic", QApplication.instance())
            self.profile.setPersistentStoragePath(str(folder / "view"))
        else:
            self.profile = QWebEngineProfile(QApplication.instance())
        self.guard = LocalFiles(self.profile)
        self.profile.setUrlRequestInterceptor(self.guard)
        page = Page(self.profile, self)
        self.setPage(page)
        page.setBackgroundColor(QColor("#101621"))
        opts = QWebEngineSettings.WebAttribute
        for attr in [
            opts.PlaybackRequiresUserGesture,
            opts.LocalContentCanAccessRemoteUrls,
            opts.JavascriptCanOpenWindows,
        ]:
            page.settings().setAttribute(attr, False)
        self.bridge = Bridge(self, folder)
        self.channel = QWebChannel(page)
        self.channel.registerObject("native", self.bridge)
        page.setWebChannel(self.channel)
        lib = QFile(":/qtwebchannel/qwebchannel.js")
        if not lib.open(QIODevice.ReadOnly):
            raise RuntimeError("缺少 Qt WebChannel")
        script = QWebEngineScript()
        script.setInjectionPoint(QWebEngineScript.DocumentCreation)
        script.setWorldId(QWebEngineScript.MainWorld)
        script.setSourceCode(
            bytes(lib.readAll()).decode() + "\n" + (ASSETS / "bridge.js").read_text(encoding="utf8")
        )
        page.scripts().insert(script)
        page.renderProcessTerminated.connect(self.shutdown)
        self.setWindowTitle("Sideby 比邻")
        self.load(QUrl.fromLocalFile(str(ASSETS / "index.html")))

    def mini(self, value):
        c = self.cfg
        if value and not self.previous:
            self.previous = (self.normalGeometry(), self.isMaximized())
            rect = self.screen().availableGeometry()
            self.showNormal()
            self.setMinimumSize(320, 180)
            self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
            self.setGeometry(
                rect.right() - c["mini_width"] - 24,
                rect.bottom() - c["mini_height"] - 24,
                c["mini_width"],
                c["mini_height"],
            )
            self.show()
        elif not value and self.previous:
            rect, maximum = self.previous
            self.previous = None
            self.setWindowFlag(Qt.WindowStaysOnTopHint, False)
            self.setMinimumSize(c["min_width"], c["min_height"])
            self.setGeometry(rect)
            self.showMaximized() if maximum else self.showNormal()
        self.bridge.notify(["mini", bool(self.previous)])

    def action(self, op, *args):
        if op == "quit":
            QTimer.singleShot(0, self.close)
        elif op == "min":
            self.showMinimized()
        elif op == "max":
            self.showNormal() if self.isMaximized() else self.showMaximized()
            self.bridge.notify(["zoom", self.isMaximized()])
        elif op == "drag":
            self.windowHandle().startSystemMove()
        elif op == "size":
            self.windowHandle().startSystemResize(Qt.Edges(args[0]))
        elif op == "copy":
            QApplication.clipboard().setText(args[0])
        elif op == "mini":
            self.mini(args[0])
        elif op == "fullscreen":
            if self.previous:
                self.mini(False)
            if args[0] and not self.isFullScreen():
                self.was_max = self.isMaximized()
                self.showFullScreen()
            elif not args[0]:
                self.showMaximized() if self.was_max else self.showNormal()
            self.bridge.notify(["fullscreen", args[0]])
        elif op == "layer":
            self.overlay.enable(args[0])
            if args[0]:
                self.animation.start(16)
                self.pin_timer.start(800)
            else:
                self.animation.stop()
                self.pin_timer.stop()
            return args[0]
        elif op == "line" and self.overlay.isVisible():
            self.overlay.note(args[0][:100], args[1])

    def shutdown(self, *_):
        self.animation.stop()
        self.pin_timer.stop()
        self.overlay.hide()
        self.bridge.close()

    def closeEvent(self, event):
        self.shutdown()
        event.accept()
