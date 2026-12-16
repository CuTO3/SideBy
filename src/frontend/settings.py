"""界面默认值与可覆盖的显示设置。"""

import logging
import sys
import tomllib
from dataclasses import dataclass, fields
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "assets"
RELATIVE = Path("var/config/src/frontend/settings.toml")


@dataclass(frozen=True)
class Settings:
    width: int = 1200
    height: int = 780
    min_width: int = 1010
    min_height: int = 690
    refresh_ms: int = 5000
    render_ms: int = 16
    report_ms: int = 1000
    report_ttl: int = 4
    danmaku_seconds: int = 7
    port: int = 28600
    max_volume: int = 150
    kbps: tuple[int, ...] = (1800, 4000, 6000, 9000, 15000)
    resolutions: tuple[int, ...] = (540, 720, 900, 1080, 1440)
    frame_rates: tuple[int, ...] = (24, 30, 45, 60)


def load(path: Path) -> Settings:
    """兼容未标记版本的早期配置。损坏时以安全默认值启动。"""
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8-sig"))
        if raw.get("version", 1) != 1:
            raise ValueError("version")
        values = {}
        for f in fields(Settings):
            v = raw.get(f.name, f.default)
            if isinstance(f.default, tuple):
                if (
                    not isinstance(v, (tuple, list))
                    or len(v) != len(f.default)
                    or not all(type(i) is int and 1 <= i <= 60000 for i in v)
                ):
                    raise ValueError(f.name)
                v = tuple(v)
            elif type(v) is not int or not 1 <= v <= 65535:
                raise ValueError(f.name)
            values[f.name] = v
        s = Settings(**values)
        if (
            min(s.frame_rates) < 10
            or max(s.frame_rates) > 120
            or min(s.resolutions) < 144
            or max(s.resolutions) > 4320
            or s.max_volume > 200
            or s.refresh_ms < 1000
            or s.render_ms < 5
            or s.report_ms < 650
        ):
            raise ValueError("range")
        return s
    except (OSError, ValueError):
        logging.getLogger(__name__).warning("界面配置不可用，加载默认值", exc_info=True)
        return Settings()


override = Path(sys.executable).parent / RELATIVE
cfg = load(override if getattr(sys, "frozen", False) and override.exists() else ROOT / RELATIVE)
STYLE = (ASSETS / "styles/dark.qss").read_text(encoding="utf-8")
