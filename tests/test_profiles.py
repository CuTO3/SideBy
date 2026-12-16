"""使用临时配置和随机令牌验证 Windows 档案，不接触实际数据。"""

import json
import os
import secrets
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from src.services.profiles import Profiles

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows DPAPI")


@pytest.fixture
def store():
    with TemporaryDirectory() as folder:
        yield Profiles(Path(folder) / "test" / "servers.json")


@pytest.fixture
def info():
    return {
        "title": "比邻",
        "host": "LOCALHOST",
        "port": "28600",
        "token": ".".join(secrets.token_urlsafe(32) for _ in range(2)),
    }


def test_profiles(store, info):
    assert store.list() == []
    store.save("", info)
    row = store.list()[0]
    key = row["id"]
    assert row == {"id": key, "title": "比邻", "host": "localhost", "port": 28600}
    assert info["token"] not in store.path.read_text(encoding="utf-8")
    with pytest.raises(ValueError, match="已保存"):
        store.save("", info)
    store.save(key, dict(info, title="好友", token=""))
    assert Profiles(store.path).get(key) == ("好友", ("localhost", 28600, info["token"]))
    with pytest.raises(ValueError, match="新地址"):
        store.save(key, dict(info, port=4000, token=""))
    store.save("", dict(info, host="[::1]"))
    assert store.list()[1]["host"] == "::1"
    store.delete(key)
    assert len(store.list()) == 1
    with pytest.raises(ValueError, match="未找到"):
        store.get(key)


@pytest.mark.parametrize(
    "change",
    [
        {"host": "192.300.4.5"},
        {"host": "localhost:80"},
        {"host": "-bad.org"},
        {"title": " "},
        {"port": 65536},
        {"port": 0},
        {"token": "invalid"},
    ],
)
def test_validation(store, info, change):
    with pytest.raises(ValueError):
        store.save("", info | change)
    assert store.list() == []


def test_tamper(store, info):
    store.save("", info)
    data = json.loads(store.path.read_text(encoding="utf-8"))
    data["profiles"][0]["port"] = 1234
    store.path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="解密"):
        store.get(store.list()[0]["id"])
    store.path.write_text("bad", encoding="utf-8")
    with pytest.raises(ValueError, match="读取失败"):
        store.save("", info)
    assert store.path.read_text(encoding="utf-8") == "bad"


def test_atomic_failure(store, info, monkeypatch):
    store.save("", info)
    initial = store.path.read_bytes()

    def denied(*args):
        raise PermissionError

    monkeypatch.setattr(Path, "replace", denied)
    with pytest.raises(ValueError, match="写入失败"):
        store.delete(store.list()[0]["id"])
    assert store.path.read_bytes() == initial
    assert list(store.path.parent.iterdir()) == [store.path]
