"""比邻 Python 桌面客户端。打开时始终停留在离线预览。"""

import argparse
import sys
from pathlib import Path

from src.utils.logs import setup


def main() -> int:
    setup("client")
    from PySide6.QtWidgets import QApplication

    from src.frontend.classic.window import Window

    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke", type=Path, help="只使用原版内置雪山样片，写入一个全新的截图目录")
    args = parser.parse_args()
    app = QApplication(sys.argv[:1])
    app.setApplicationName("SidebyClassic")
    app.setOrganizationName("Sideby")
    if args.smoke:
        from src.frontend.classic.smoke import check

        return check(app, args.smoke)
    win = Window()
    win.show()
    result = app.exec()
    win.shutdown()
    return result


if __name__ == "__main__":
    sys.exit(main())
