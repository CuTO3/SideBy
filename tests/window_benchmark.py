"""可选 Windows 实测，仅捕获新建的合成窗口，不访问麦克风、桌面或网络。"""

import time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel

from src.core.media import Player, Share


def main() -> None:
    app = QApplication([])
    w = QLabel("Sideby   /   720p   ·   本机窗口采集自检")
    w.setWindowFlags(Qt.FramelessWindowHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus)
    w.setAttribute(Qt.WA_ShowWithoutActivating)
    w.resize(round(1280 / w.devicePixelRatioF()), round(720 / w.devicePixelRatioF()))
    w.setAlignment(Qt.AlignCenter)
    w.show()
    app.processEvents()
    errors = []
    player = Player(lambda _: None, errors.append)
    share = Share(
        {"window_hwnd": int(w.winId())},
        720,
        60,
        4000,
        False,
        lambda packet: player.feed(packet[2:]),
        errors.append,
    )
    share.start()
    start = time.monotonic()
    i = 0
    before = None
    try:
        while time.monotonic() - start < 7 and not errors:
            w.setStyleSheet(
                f"background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #283766,stop:1 rgb(52,65,{100 + i % 110}));color:white;font-size:20px"
            )
            app.processEvents()
            i += 1
            time.sleep(0.010)
            if time.monotonic() - start > 2 and not before:
                before = (time.monotonic(), share.captures, share.frames, player.frames)
        end = time.monotonic()
        if errors or not before or player.image is None:
            raise RuntimeError(errors or "未解码到画面")
        after = [share.captures, share.frames, player.frames]
        values = [
            round((v - b) / (end - before[0]), 1) for v, b in zip(after, before[1:], strict=True)
        ]
        print("图像尺寸", player.image.shape, "采集、编码、解码 FPS", values)
    finally:
        share.stop.set()
        share.thread.join(2)
        player.close()
        player.thread.join(2)
        w.close()


if __name__ == "__main__":
    main()
