"""加载中转端配置并校验范围。"""

import argparse
import logging
import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path

from src.utils.paths import config_for

CONFIG = config_for(__file__, "src/backend/relay.toml")
LOG = logging.getLogger(__name__)


@dataclass(frozen=True)
class Settings:
    host: str = "127.0.0.1"
    port: int = 28600
    budget: int = 0
    data: str = "private"
    max_clients: int = 64
    max_room_size: int = 8
    resume_seconds: int = 75
    auth_timeout: int = 8
    idle_timeout: int = 48
    write_timeout: int = 18
    max_frames_per_second: int = 140
    max_bytes_per_second: int = 10 << 20


def load(path: Path) -> Settings:
    """配置错误时整组回退到本机默认，避免意外对外监听。"""
    try:
        config = Settings(**tomllib.loads(path.read_text(encoding="utf-8")))
        for key, value in asdict(config).items():
            if key in ("host", "data"):
                if not isinstance(value, str) or not value.strip() or not value.isprintable():
                    raise ValueError(key)
            elif type(value) is not int or not (0 if key == "budget" else 1) <= value <= 2147483647:
                raise ValueError(key)
        if (
            config.port > 65535
            or config.max_room_size > config.max_clients
            or config.max_clients > 1024
        ):
            raise ValueError("port / capacity")
        return config
    except (OSError, ValueError, TypeError):
        LOG.warning("中转配置无效，回退默认参数", exc_info=True)
        return Settings()


def arguments():
    parser = argparse.ArgumentParser(description="Sideby Python relay")
    parser.add_argument("--config", type=Path, default=CONFIG)
    import sys

    path = parser.parse_known_args([x for x in sys.argv[1:] if x not in ("-h", "--help")])[0].config
    cfg = load(path)
    parser.add_argument("--host", default=cfg.host, help="bind address, * for IPv4 and IPv6")
    parser.add_argument("--port", type=int, default=cfg.port)
    parser.add_argument("--data", type=Path, default=Path(cfg.data))
    parser.add_argument(
        "--budget", type=int, default=cfg.budget, help="total media target in kbps; 0 disables"
    )
    parser.add_argument("--rotate", action="store_true", help="replace token and exit")
    args = parser.parse_args()
    if not 0 < args.port <= 65535 or args.budget < 0 or not args.host.strip():
        parser.error("Invalid port, budget or host")
    return cfg, args
