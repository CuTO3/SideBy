"""异步 TLS 中转服务。"""

import asyncio as aio
import logging
import os
import secrets
import time

from .identity import identity
from .peer import Peer, Room
from .settings import Settings, arguments

LOG = logging.getLogger(__name__)


class Hub:
    """单事件循环调度房间状态，所有客户端共享总码率预算。"""

    def __init__(self, key: bytes, budget: int = 0, config: Settings | None = None):
        self.config = config or Settings()
        self.key, self.budget = key, budget
        self.rooms = {}
        self.count = 0

    def expire(self, r, name, key):
        if r.holds.get(name) == key:
            del r.holds[name]
            if not r.users and not r.holds:
                self.rooms.pop(r.code, None)

    def update(self, r: Room) -> None:
        """同步成员列表并按活跃订阅数分摊带宽。"""
        if not r.users and not r.holds:
            self.rooms.pop(r.code, None)
        users = r.users.values()
        for u in users:
            if u.watch and not u.watch.live:
                u.watch = None
                u.say("ended")
        for u in users:
            u.say(
                "people",
                {v.name: v.live for v in users},
                sum(v.watch is u for v in users),
                {v.name: v.mic for v in users},
            )
        peers = [u for room in self.rooms.values() for u in room.users.values()]
        n = sum(bool(u.watch) for u in peers)
        voice = sum(52 * (len(u.room.users) - 1) for u in peers if u.mic)
        cap = max(200, (self.budget - voice) // n - 110) if n and self.budget else 0
        for u in peers:
            if u.live and u.limit != cap:
                u.limit = cap
                u.say("limit", cap)

    async def accept(self, reader: aio.StreamReader, writer: aio.StreamWriter) -> None:
        """认证后处理长度前缀帧，限制每连接速率与等待时间。"""
        if self.count >= self.config.max_clients:
            writer.close()
            return
        self.count += 1
        p = Peer(self, writer)
        task = aio.create_task(p.pump())

        async def read(limit):
            n = int.from_bytes(await reader.readexactly(4), "big")
            if not 0 < n <= limit:
                raise ValueError()
            return await reader.readexactly(n)

        try:
            if not secrets.compare_digest(
                await aio.wait_for(read(64), self.config.auth_timeout), self.key
            ):
                return
            p.say("ready", "rooms-4")
            tick = volume = count = 0
            while True:
                b = await aio.wait_for(read(2 << 20), self.config.idle_timeout)
                now = int(time.monotonic())
                if tick != now:
                    tick, volume, count = now, 0, 0
                volume += len(b)
                count += 1
                if (
                    volume > self.config.max_bytes_per_second
                    or count > self.config.max_frames_per_second
                ):
                    break
                p.handle(b)
        except (OSError, ValueError, EOFError, RecursionError) as error:
            LOG.debug("连接已结束 %s", type(error).__name__)
        finally:
            self.count -= 1
            p.leave(True)
            task.cancel()
            writer.close()
            (result,) = await aio.gather(task, return_exceptions=True)
            if isinstance(result, Exception):
                LOG.debug("写入中断 %s", type(result).__name__)


async def main() -> None:
    """启动中转，默认只允许本机访问。"""
    cfg, args = arguments()
    os.umask(0o077)
    ctx, key = identity(args.data, args.rotate)
    if args.rotate:
        print("Token rotated")
        return
    hub = Hub(key, args.budget, cfg)
    server = await aio.start_server(
        hub.accept,
        None if args.host == "*" else args.host,
        args.port,
        ssl=ctx,
        ssl_handshake_timeout=cfg.auth_timeout,
    )
    token_source = (
        "SIDEBY_TOKEN" if "SIDEBY_TOKEN" in os.environ else str(args.data.resolve() / "token.txt")
    )
    LOG.info("中转服务已启动 %s:%s", args.host, args.port)
    print("Sideby", args.host, args.port, "Token:", token_source, flush=True)
    async with server:
        await server.serve_forever()
