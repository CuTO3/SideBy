"""rooms-4 客户端协议，拒绝不符合结构的服务端事件。"""

import asyncio as aio
import json

MAX_FRAME = 2 << 20
MAX_CONTROL = 64 * 1024
EMPTY_EVENTS = {"pong", "left", "ended", "refresh", "expired", "slow"}


class ProtocolError(ValueError):
    """Invalid packet or unsupported protocol."""


def write(writer: aio.StreamWriter, data: bytes | list | tuple) -> None:
    """发送一个大端长度前缀的数据包。"""
    if not isinstance(data, bytes):
        data = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
    if not 0 < len(data) <= MAX_FRAME:
        raise ProtocolError("数据包长度异常")
    writer.write(len(data).to_bytes(4, "big") + data)


async def read(reader: aio.StreamReader) -> list | bytes:
    """读取一帧，先校验长度再分配缓冲。"""
    n = int.from_bytes(await reader.readexactly(4), "big")
    if not 0 < n <= MAX_FRAME:
        raise ProtocolError("无效数据长度")
    b = await reader.readexactly(n)
    if b[0] <= 2:
        return b
    if n > MAX_CONTROL:
        raise ProtocolError("控制消息过长")
    try:
        data = json.loads(b.decode())
        if not isinstance(data, list) or not data or not isinstance(data[0], str):
            raise ProtocolError("无效消息")

        json.dumps(data, ensure_ascii=False).encode()
        return data
    except (RecursionError, UnicodeError, json.JSONDecodeError) as exc:
        raise ProtocolError("消息格式错误") from exc


def text(x, limit=128):
    return isinstance(x, str) and 0 < len(x) <= limit


def number(x, low=0, high=150000):
    return type(x) is int and low <= x <= high


def room_row(row):
    return (
        isinstance(row, list)
        and len(row) == 5
        and text(row[0], 6)
        and text(row[1], 26)
        and number(row[2], 0, 8)
        and number(row[3], 0, 8)
        and isinstance(row[4], bool)
    )


def roster(data):
    return (
        isinstance(data, dict)
        and len(data) <= 8
        and all(text(k, 20) and isinstance(v, bool) for k, v in data.items())
    )


def valid(msg: bytes | list) -> bool:
    """拒绝伪造的本地状态事件，避免不可信消息触发界面异常。"""
    if isinstance(msg, bytes):
        if len(msg) < 3:
            return False
        if msg[0] < 2:
            return msg[1] <= 1
        n = msg[1]
        if msg[0] != 2 or not 1 <= n <= 80 or not n + 4 <= len(msg) <= 1024 + n + 1:
            return False
        try:
            return text(msg[2 : n + 2].decode(), 20) and msg[n + 2] <= 1
        except UnicodeDecodeError:
            return False
    match msg:
        case [str(op)]:
            return op in EMPTY_EVENTS
        case ["error", reason]:
            return text(reason, 300)
        case ["limit", cap]:
            return number(cap, 0, 2**31 - 1)
        case ["rooms", rows]:
            return isinstance(rows, list) and len(rows) <= 64 and all(map(room_row, rows))
        case ["room", code, name, ticket, title]:
            return (
                text(code, 6)
                and text(name, 20)
                and text(ticket, 32)
                and len(ticket) == 32
                and text(title, 26)
            )
        case ["people", members, count, mics]:
            return roster(members) and roster(mics) and number(count, 0, 8)
        case ["viewer", name, fps, kbps, buffer, ping]:
            return (
                text(name, 20)
                and number(fps, 0, 360)
                and number(kbps)
                and number(buffer, 0, 60000)
                and number(ping, -1, 120000)
            )
        case ["chat", name, body]:
            return text(name, 20) and text(body, 100)
        case _:
            return False
