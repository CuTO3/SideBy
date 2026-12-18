"""公共控件与视频画布。"""

import time

from PySide6.QtCore import QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QIcon, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .settings import cfg


def panel(horizontal=False, margin=16, style="panel"):
    w = QFrame()
    w.setObjectName(style)
    box = (QHBoxLayout if horizontal else QVBoxLayout)(w)
    box.setContentsMargins(*([margin] * 4))
    box.setSpacing(10)
    return w, box


def label(text, style=""):
    w = QLabel(text)
    w.setTextFormat(Qt.PlainText)
    w.setObjectName(style)
    w.setWordWrap(True)
    return w


def button(text, callback, style=""):
    w = QPushButton(text)
    w.setObjectName(style)
    w.setCursor(Qt.PointingHandCursor)
    w.clicked.connect(lambda: callback())
    return w


def edit(hint, value=""):
    w = QLineEdit(value)
    w.setPlaceholderText(hint)
    w.setClearButtonEnabled(True)
    return w


def combo(items, index=0):
    w = QComboBox()
    w.addItems(items)
    w.setCurrentIndex(index)
    return w


def row(box, *widgets):
    layout = QHBoxLayout()
    for w in widgets:
        if w is None:
            layout.addStretch()
        else:
            layout.addWidget(w)
    box.addLayout(layout)
    return layout


def clear(box):
    while box.count():
        item = box.takeAt(0)
        if item.widget():
            item.widget().deleteLater()
        if item.layout():
            clear(item.layout())


def timer(parent, ms, fn):
    t = QTimer(parent)
    t.timeout.connect(fn)
    t.start(ms)
    return t


class Canvas(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.image = None
        self.notes = []
        self.overlay = False
        self.empty = "选择画面来源，开始共享"
        self.setMinimumSize(320, 180)

    def note(self, text, color="#ffffff"):
        self.notes.append((time.monotonic(), text, len(self.notes) % 5, color))
        self.notes = self.notes[-30:]

    def paintEvent(self, event):
        p = QPainter(self)
        if not self.overlay:
            p.fillRect(self.rect(), QColor("#080a11"))
        if self.image is not None:
            a = self.image
            img = QImage(a.data, a.shape[1], a.shape[0], a.strides[0], QImage.Format_RGB888)
            size = img.size().scaled(self.size(), Qt.KeepAspectRatio)
            x, y = (self.width() - size.width()) // 2, (self.height() - size.height()) // 2
            p.drawImage(QRectF(x, y, size.width(), size.height()), img)
        elif not self.overlay:
            p.setPen(QColor("#9eaccd"))
            p.drawText(self.rect(), Qt.AlignCenter, self.empty)
        now = time.monotonic()
        self.notes = [n for n in self.notes if now - n[0] < cfg.danmaku_seconds]
        p.setFont(QFont("Microsoft YaHei UI", 15, 700))
        for t, text, lane, color in self.notes:
            x = int(
                self.width()
                - (self.width() + p.fontMetrics().horizontalAdvance(text))
                * (now - t)
                / cfg.danmaku_seconds
            )
            y = 36 + lane * 32
            p.setPen(Qt.black)
            p.drawText(x + 2, y + 2, text)
            p.setPen(QColor(color))
            p.drawText(x, y, text)
        p.end()


class Overlay(Canvas):
    """只绘制弹幕，鼠标和键盘事件穿透到前台游戏。"""

    def __init__(self, parent):
        super().__init__()
        self.overlay = True
        self.host = parent
        self.setWindowFlags(
            Qt.Tool
            | Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.WindowTransparentForInput
            | Qt.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setStyleSheet("background:transparent")

    def enable(self, enabled: bool):
        self.notes.clear()
        if enabled:
            rect = self.host.screen().geometry()
            self.setGeometry(rect.x(), rect.y(), rect.width(), 200)
        self.setVisible(enabled)
        if enabled:
            self.pin()

    def pin(self):
        """保持独立无焦点弹幕窗在无边框游戏之上。"""
        import ctypes

        if self.isVisible() and hasattr(ctypes, "windll"):
            hwnd = ctypes.c_void_p(int(self.winId()))
            ctypes.windll.user32.SetWindowPos(hwnd, ctypes.c_void_p(-1), 0, 0, 0, 0, 0x13)
            ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, 0x11)


def avatar(btn: QPushButton, name: str, live: bool):
    """按昵称生成稳定头像，绿点表示正在共享。"""
    pix = QPixmap(64, 64)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor.fromHsv(sum(map(ord, name)) * 37 % 360, 138, 180))
    p.drawEllipse(1, 1, 59, 59)
    p.setFont(QFont("Microsoft YaHei UI", 20, 700))
    p.setPen(Qt.white)
    p.drawText(pix.rect(), Qt.AlignCenter, name[0].upper())
    if live:
        p.setBrush(QColor("#60e1c7"))
        p.setPen(QColor("#181c28"))
        p.drawEllipse(44, 44, 18, 18)
    p.end()
    btn.setIcon(QIcon(pix))
    btn.setIconSize(QSize(32, 32))
    btn.setStyleSheet("text-align:left;padding:6px")


class Graph(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.values = [0] * 40
        self.setFixedSize(94, 30)
        self.setToolTip("最近 40 秒视频码率")

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QColor("#59e0c9"))
        scale = 26 / max(1, max(self.values))
        for i in range(1, 40):
            p.drawLine(
                int((i - 1) * 2.4),
                28 - int(self.values[i - 1] * scale),
                int(i * 2.4),
                28 - int(self.values[i] * scale),
            )
        p.end()
