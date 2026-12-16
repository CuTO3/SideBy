"""公共控件与视频画布。"""

import time

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QImage, QPainter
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
        self.history = []
        self.empty = "选择画面来源，开始共享"
        self.setMinimumSize(320, 180)

    def note(self, text):
        self.notes.append((time.monotonic(), text, len(self.notes) % 5))

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#080a11"))
        if self.image is not None:
            a = self.image
            img = QImage(a.data, a.shape[1], a.shape[0], a.strides[0], QImage.Format_RGB888)
            size = img.size().scaled(self.size(), Qt.KeepAspectRatio)
            x, y = (self.width() - size.width()) // 2, (self.height() - size.height()) // 2
            p.drawImage(QRectF(x, y, size.width(), size.height()), img)
        else:
            p.setPen(QColor("#9eaccd"))
            p.drawText(self.rect(), Qt.AlignCenter, self.empty)
        now = time.monotonic()
        self.notes = [n for n in self.notes if now - n[0] < cfg.danmaku_seconds]
        p.setFont(QFont("Microsoft YaHei UI", 15, 700))
        for t, text, lane in self.notes:
            x = int(
                self.width()
                - (self.width() + p.fontMetrics().horizontalAdvance(text))
                * (now - t)
                / cfg.danmaku_seconds
            )
            y = 36 + lane * 32
            p.setPen(Qt.black)
            p.drawText(x + 2, y + 2, text)
            p.setPen(Qt.white)
            p.drawText(x, y, text)
        p.end()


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
