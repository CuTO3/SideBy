"""网络边界、断线恢复与生命周期测试；不访问外部网络。"""

import asyncio
from io import BytesIO
from queue import Queue
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.services import link
from src.services.protocol import MAX_FRAME, ProtocolError, valid


@pytest.mark.parametrize(
    "msg",
    [
        ["pong"],
        ["people", {"甲": False}, 0, {"甲": True}],
        ["rooms", [["123456", "游戏", 2, 1, True]]],
        ["viewer", "乙", 60, 6000, 120, -1],
        b"\x01\x00abc",
        b"\x02\x01a\x01hello",
    ],
)
def test_valid_packets(msg):
    async def run():
        out = BytesIO()
        link.write(out, msg)
        reader = asyncio.StreamReader()
        reader.feed_data(out.getvalue())
        assert await link.read(reader) == msg
        assert valid(msg)

    asyncio.run(run())


@pytest.mark.parametrize(
    "msg",
    [
        ["online"],
        ["failed", "X"],
        ["audio", "X"],
        ["people", {}, False, {}],
        ["rooms", [[]]],
        ["viewer", "甲", 500, 1, 1, 1],
        b"\x02\x01\xff\x01a",
        b"\x00\x00",
    ],
)
def test_invalid_packets(msg):
    assert not valid(msg)


@pytest.mark.parametrize(
    "data", [bytes(4), (MAX_FRAME + 1).to_bytes(4, "big"), b"\x00\x00\x00\x02{}"]
)
def test_invalid_wire(data):
    async def run():
        reader = asyncio.StreamReader()
        reader.feed_data(data)
        with pytest.raises(ProtocolError):
            await link.read(reader)

    asyncio.run(run())


def test_config_fallback():
    src = MagicMock()
    src.read_text.return_value = "timeout_seconds = -2"
    assert link.Settings.load(src) == link.Settings()


def test_invalid_token():
    with pytest.raises(ProtocolError):
        asyncio.run(link.connect("127.0.0.1", 28600, "invalid"))


def test_explicit_start_immediate_close():
    conn = link.Link(("127.0.0.1", 28600, "invalid"), lambda _: None)
    assert not conn.thread.is_alive()
    conn.start()
    conn.close()
    conn.close()
    conn.thread.join(2)
    assert not conn.thread.is_alive()


def test_resume_and_close(monkeypatch):
    events = Queue()
    writers = []
    ticket = "a" * 32
    room = ["room", "123456", "甲", ticket, "游戏"]

    async def fake(*_):
        reader = asyncio.StreamReader()
        writer = MagicMock()
        writer.wait_closed = AsyncMock()
        writer.drain = AsyncMock()
        out = BytesIO()
        writers.append(writer)
        link.write(out, room)
        reader.feed_data(out.getvalue())
        if len(writers) == 1:
            reader.feed_eof()
        return reader, writer

    monkeypatch.setattr(link, "connect", fake)
    conn = link.Link(("127.0.0.1", 28600, "test"), events.put)
    conn.start()
    try:
        for msg in [["online"], room, ["retry", 1], room]:
            assert events.get(timeout=3) == msg
        out = BytesIO()
        link.write(out, ["resume", "123456", "甲", ticket])
        writers[1].write.assert_any_call(out.getvalue())
    finally:
        conn.close()
        conn.thread.join(2)
    assert not conn.thread.is_alive()
    assert all(w.close.called for w in writers)
