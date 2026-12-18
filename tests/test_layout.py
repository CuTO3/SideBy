"""项目结构和配置路径回归。"""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from src.utils import paths


def test_config_mirror():
    """每份受维护的默认配置都对应一个真实模块。"""
    base = paths.ROOT / "var/config"
    for config in (base / "src").rglob("*.toml"):
        module = paths.ROOT / config.relative_to(base).with_suffix(".py")
        assert module.is_file()
        assert paths.config_for(str(module)) == config


def test_settings_compatibility(monkeypatch):
    """打包后优先读取用户配置，包括旧目录下的覆盖值。"""
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        monkeypatch.setattr(sys, "frozen", True, raising=False)
        monkeypatch.setattr(sys, "executable", str(folder / "client.exe"))
        old = "src/classic/window.toml"
        module = str(paths.ROOT / "src/frontend/classic/window.py")
        for relative in (old, "src/frontend/classic/window.toml"):
            override = folder / "var/config" / relative
            override.parent.mkdir(parents=True, exist_ok=True)
            override.touch()
            assert paths.config_for(module, old) == override
