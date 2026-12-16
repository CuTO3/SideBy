"""使用真实 TLS 回环连接验证原 rooms-4 帧协议。"""

import asyncio as aio
import json
import ssl
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from src.backend.relay import Hub, identity
from src.backend.settings import Settings, load


@pytest.fixture
def relay_dir():
    """临时密钥按测试隔离，用完即清理。"""
    with TemporaryDirectory(prefix="sideby-relay-") as folder:
        yield Path(folder)


def test_config(relay_dir: Path):
    config = relay_dir / "relay.toml"
    config.write_text("port=99999", encoding="utf-8")
    assert load(config) == Settings()
    config.write_text("port=28601", encoding="utf-8")
    assert load(config).port == 28601


def test_identity(relay_dir: Path, monkeypatch):
    monkeypatch.delenv("SIDEBY_TOKEN", raising=False)
    ctx, key = identity(relay_dir)
    assert ctx.minimum_version == ssl.TLSVersion.TLSv1_3
    token = (relay_dir / "token.txt").read_text(encoding="ascii")
    assert key == identity(relay_dir)[1]
    assert key != identity(relay_dir, rotate=True)[1]
    monkeypatch.setenv("SIDEBY_TOKEN", token)
    assert key == identity(relay_dir)[1]
    monkeypatch.setenv("SIDEBY_TOKEN", "invalid")
    with pytest.raises(ValueError):
        identity(relay_dir)


class Client:
    def __init__(self, reader, writer):
        self.reader, self.writer = reader, writer

    def send(self, *msg):
        data = msg[0] if isinstance(msg[0], bytes) else json.dumps(msg).encode()
        self.writer.write(len(data).to_bytes(4, "big") + data)

    async def get(self, op):
        async with aio.timeout(3):
            while True:
                length = int.from_bytes(await self.reader.readexactly(4), "big")
                b = await self.reader.readexactly(length)
                if b[0] <= 2:
                    assert op == b[0]
                    return b
                msg = json.loads(b)
                if msg[0] == op:
                    return msg[1:]


async def session(folder):
    ctx, key = identity(folder)
    hub = Hub(key, 5000)
    server = await aio.start_server(hub.accept, "127.0.0.1", 0, ssl=ctx)
    port = server.sockets[0].getsockname()[1]
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    tls.load_verify_locations(cafile=str(folder / "identity.pem"))
    clients = []

    async def open_client(secret=key):
        c = Client(*await aio.open_connection("127.0.0.1", port, ssl=tls, server_hostname="Sideby"))
        clients.append(c)
        c.send(secret)
        if secret == key:
            assert await c.get("ready") == ["rooms-4"]
        return c

    async with server:
        try:
            bad = await open_client(b"bad")
            assert not await aio.wait_for(bad.reader.read(1), 2)
            a, b = await open_client(), await open_client()
            a.send("create", "甲", "", "房间密码", "测试")
            code, _, _, _ = await a.get("room")
            b.send("list")
            assert await b.get("rooms") == [[[code, "测试", 1, 0, True]]]
            b.send("join", "乙", code, "bad")
            assert await b.get("error")
            b.send("join", "乙", code, "房间密码")
            ticket = await b.get("room")
            a.send("voice")
            a.send("mic", "on")
            a.send("start")
            b.send("voice")
            while not (await b.get("people"))[0]["甲"]:
                continue
            b.send("watch", "甲")
            await a.get("refresh")
            assert await a.get("limit") == [4838]
            a.send(b"\x00\x00ignored")
            a.send(b"\x01\x00first")
            a.send(b"\x00\x00next")
            a.send(b"\x02\x01opus")
            assert await b.get(1) == b"\x01\x00first"
            assert await b.get(0) == b"\x00\x00next"
            assert await b.get(2) == b"\x02\x03" + "甲".encode() + b"\x01opus"
            b.send("chat", "你好")
            assert await a.get("chat") == ["乙", "你好"]
            b.writer.close()
            await b.writer.wait_closed()
            c = await open_client()
            c.send("resume", *ticket[:3])
            assert (await c.get("room"))[:2] == [code, "乙"]
            c.send("leave")
            a.send("leave")
            await c.get("left")
            await a.get("left")
            assert not hub.rooms
            c.writer.write((2097153).to_bytes(4, "big"))
            assert not await aio.wait_for(c.reader.read(1), 2)
        finally:
            for c in clients:
                c.writer.close()
            await aio.gather(*(c.writer.wait_closed() for c in clients))


def test_session(relay_dir: Path, monkeypatch):
    monkeypatch.delenv("SIDEBY_TOKEN", raising=False)
    aio.run(aio.wait_for(session(relay_dir), 10))
