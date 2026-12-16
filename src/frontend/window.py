"""比邻桌面窗口。"""

import time

from PySide6.QtCore import QSettings, Qt, Signal
from PySide6.QtGui import QIcon, QKeySequence, QPainter, QPixmap, QShortcut
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QLabel, QSizeGrip, QStackedWidget, QVBoxLayout, QWidget

from .pages import Pages
from .session import Session
from .settings import ASSETS, cfg
from .studio import Studio
from .widgets import button, label, panel, row, timer


class Window(Pages, Session, Studio, QWidget):
    """负责应用生命周期、顶栏和全屏。"""

    incoming = Signal(object, object)

    def __init__(self) -> None:
        super().__init__()
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
        self.resize(cfg.width, cfg.height)
        self.setMinimumSize(cfg.min_width, cfg.min_height)
        self.setWindowTitle("Sideby 比邻  ·  Python 0.8.0")
        self.setWindowIcon(QIcon(str(ASSETS / "icons/icon.ico")))
        self.settings = QSettings("Sideby", "Python")
        self.conn = self.share = self.player = self.mic = self.mix = None
        self.n = 0
        self.mics = {}
        self.me = self.target = self.room = ""
        self.members = {}
        self.ping = None
        self.reports = {}
        self.cap = 0
        self.offline = False
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(12, 6, 12, 6)
        self.bar, b = panel(True, 5, "")
        logo = QLabel()
        pix = QPixmap(40, 40)
        pix.fill(Qt.transparent)
        painter = QPainter(pix)
        QSvgRenderer(str(ASSETS / "images/logo.svg")).render(painter)
        painter.end()
        logo.setPixmap(pix)
        self.status = label("本机就绪", "mint")
        self.status.setMaximumWidth(480)
        self.back = button("切换服务器", self.switch_server, "flat")
        self.back.hide()
        row(
            b,
            logo,
            label("Sideby  比邻", "brand"),
            None,
            self.status,
            self.back,
            button("  ─  ", self.showMinimized, "flat"),
            button("  □  ", self.maximize, "flat"),
            button("  ✕  ", self.close, "flat"),
        )
        self.bar.mousePressEvent = lambda e: (
            self.windowHandle().startSystemMove() if e.button() == Qt.LeftButton else None
        )
        self.bar.mouseDoubleClickEvent = lambda e: self.maximize()
        self.root.addWidget(self.bar)
        self.stack = QStackedWidget()
        self.root.addWidget(self.stack, 1)
        self.login_page()
        self.lobby_page()
        self.room_page()
        self.grip = QSizeGrip(self)
        self.incoming.connect(self.receive)
        self.last = time.monotonic()
        self.counter = (0, 0, 0, 0)
        timer(self, cfg.render_ms, self.render)
        timer(self, cfg.report_ms, self.stats)
        timer(self, cfg.refresh_ms, self.refresh)
        QShortcut(QKeySequence("Esc"), self, activated=lambda: self.full(False))
        QShortcut(QKeySequence("F11"), self, activated=lambda: self.full(not self.isFullScreen()))

    def resizeEvent(self, event):
        if hasattr(self, "grip"):
            self.grip.move(self.width() - 16, self.height() - 16)

    def maximize(self) -> None:
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def full(self, yes):
        if self.stack.currentIndex() != 2 or yes == self.isFullScreen():
            return
        if yes:
            self.wasmax = self.isMaximized()
            self.showside = self.side.isVisible()
        for w in [self.bar, self.head, self.foot, self.controls, self.grip]:
            w.setVisible(not yes)
        self.side.setVisible(not yes and self.showside)
        self.root.setContentsMargins(*([0] * 4 if yes else [12, 6, 12, 6]))
        self.center.layout().setContentsMargins(*([0 if yes else 10] * 4))
        if yes:
            self.showFullScreen()
        elif self.wasmax:
            self.showMaximized()
        else:
            self.showNormal()

    def closeEvent(self, event):
        # 退出时让采集设备和解码器先释放句柄，避免解释器关闭时仍有原生回调。
        workers = [
            getattr(x, "thread", None) for x in (self.conn, self.share, self.player, self.mix)
        ]
        self.switch_server()
        deadline = time.monotonic() + 1.5
        for worker in workers:
            if worker and worker.is_alive():
                worker.join(max(0, deadline - time.monotonic()))
        event.accept()
