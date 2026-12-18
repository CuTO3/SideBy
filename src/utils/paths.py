"""源码和打包模式共用的资源及配置路径。"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "assets"


def config_for(module_file: str, legacy: str | None = None) -> Path:
    """按模块路径查找 TOML，保留旧布局的兼容入口。"""
    relative = Path(module_file).resolve().relative_to(ROOT).with_suffix(".toml")
    names = [relative]
    if legacy:
        names.append(Path(legacy))
    folders = [ROOT / "var/config"]
    if getattr(sys, "frozen", False):
        folders.insert(0, Path(sys.executable).parent / "var/config")
    for folder in folders:
        for name in names:
            candidate = folder / name
            if candidate.is_file():
                return candidate
    return folders[-1] / relative
