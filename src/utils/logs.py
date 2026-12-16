"""独立于安装目录的本地轮转日志。"""

import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path


def setup(name: str) -> None:
    """每个进程保留三份历史日志，避免把 Token 或数据帧写入日志。"""
    folder = Path(
        os.getenv("SIDEBY_LOG_DIR")
        or Path(os.getenv("LOCALAPPDATA", Path.home() / ".local/state")) / "Sideby" / "logs"
    )
    try:
        folder.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            folder / f"{name}.log", maxBytes=1048576, backupCount=3, encoding="utf-8"
        )
    except OSError:
        handler = logging.StreamHandler()
    logging.basicConfig(
        level=logging.INFO,
        handlers=[handler],
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )

    def hook(kind, value, tb):
        logging.getLogger(__name__).error("未处理异常", exc_info=(kind, value, tb))
        if sys.stderr:
            sys.__excepthook__(kind, value, tb)

    sys.excepthook = hook
