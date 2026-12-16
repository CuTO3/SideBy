"""Sideby Windows 客户端入口。"""

import argparse
import sys
from pathlib import Path

from src.utils.logs import setup


def main() -> int:
    setup("client")
    from PySide6.QtWidgets import QApplication

    from src.frontend.settings import STYLE
    from src.frontend.window import Window

    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke", type=Path, help="离线自检并将窗口截图保存至新目录")
    args = parser.parse_args()
    app = QApplication(sys.argv[:1])
    app.setStyleSheet(STYLE)
    win = Window()
    if args.smoke:
        from PySide6.QtCore import Qt

        win.setAttribute(Qt.WA_DontShowOnScreen)
        win.host.setText("127.0.0.1")
        win.nick.setText("我")
        win.token.clear()
    win.show()
    if args.smoke:
        import av
        import soundcard
        import windows_capture

        from src.core.media import Mixer

        if not all(
            [
                windows_capture.WindowsCapture,
                soundcard.default_speaker,
                av.Codec("libvpx", "w"),
                Mixer,
            ]
        ):
            return 2
        args.smoke.mkdir(parents=True, exist_ok=False)
        for page in ("login", "room"):
            if page == "room":
                win.local()
            app.processEvents()
            win.stats()
            app.processEvents()
            if not win.grab().save(str(args.smoke / f"{page}.png")):
                return 3
        win.full(True)
        app.processEvents()
        if not win.isFullScreen() or win.side.isVisible():
            return 4
        win.full(False)
        win.leave()
        if win.stack.currentIndex() != 0:
            return 5
        win.close()
        return 0
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
