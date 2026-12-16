"""Sideby 中转端入口。"""

import asyncio
import logging

from src.backend.relay import main
from src.utils.logs import setup

if __name__ == "__main__":
    setup("relay")
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logging.getLogger(__name__).info("中转已停止")
