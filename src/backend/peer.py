"""房间与成员协议。"""

import asyncio as aio
import hashlib
import json
import secrets
import time


class Room:
    """房间状态仅存在内存中。"""

    def __init__(self, code, title, password):
        self.code, self.title = code, title
        self.password = hashlib.sha256(password.encode()).digest() if password else b""
        self.users = {}
        self.holds = {}


class Peer:
    """每连接单独使用有限输出队列，避免慢端拖累其他观众。"""

    def __init__(self, hub, writer):
        self.hub, self.writer = hub, writer
        self.out = aio.Queue(32)
        self.room = self.watch = None
        self.live = self.voice = self.mic = self.ready = self.slow = False
        self.last = self.metric = self.limit = 0

    def put(self, data):
        if self.out.full():
            self.writer.close()
        else:
            self.out.put_nowait(data)

    def say(self, *args):
        self.put(json.dumps(args, ensure_ascii=False).encode())

    async def pump(self):
        try:
            while True:
                b = await self.out.get()
                self.writer.write(len(b).to_bytes(4, "big") + b)
                await aio.wait_for(self.writer.drain(), self.hub.config.write_timeout)
        finally:
            self.writer.close()

    def enter(self, r, name):
        self.room, self.name, self.ticket = r, name, secrets.token_urlsafe(24)
        r.users[name] = self
        self.say("room", r.code, name, self.ticket, r.title)
        self.hub.update(r)

    def leave(self, lost=False):
        r = self.room
        if not r:
            return
        del r.users[self.name]
        if lost:
            r.holds[self.name] = self.ticket
            aio.get_running_loop().call_later(
                self.hub.config.resume_seconds, self.hub.expire, r, self.name, self.ticket
            )
        self.room = self.watch = None
        self.live = self.mic = self.voice = self.ready = self.slow = False
        self.limit = 0
        self.hub.update(r)

    def lobby(self, op, a):
        rooms = self.hub.rooms
        if op == "list":
            return self.say(
                "rooms",
                [
                    [
                        r.code,
                        r.title,
                        len(r.users),
                        sum(u.live for u in r.users.values()),
                        bool(r.password),
                    ]
                    for r in rooms.values()
                    if r.users
                ],
            )
        if op == "resume" and len(a) == 3:
            code, name, key = a
            r = rooms.get(code)
            old = r and r.users.get(name)
            if (
                not r
                or len(key) != 32
                or not secrets.compare_digest(
                    key.encode(), (old.ticket if old else r.holds.get(name, "")).encode()
                )
            ):
                return self.say("expired")
            if old:
                old.live = False
                old.room = None
                old.writer.close()
            r.holds.pop(name, None)
            return self.enter(r, name)
        if op not in ("create", "join") or len(a) not in (3, 4):
            return
        name, code, pw = a[:3]
        name = name.strip()
        if not name.isprintable() or not 0 < len(name) <= 20 or len(pw.encode()) > 128:
            return self.say("error", "请检查昵称或密码长度")
        if op == "create":
            while True:
                code = str(100000 + secrets.randbelow(900000))
                if code not in rooms:
                    break
            title = a[3].strip() if len(a) == 4 else ""
            if not title.isprintable() or not 0 < len(title) <= 26:
                title = name + " 的房间"
            r = rooms[code] = Room(code, title, pw)
        else:
            r = rooms.get(code)
            if not r or not secrets.compare_digest(
                r.password, hashlib.sha256(pw.encode()).digest() if pw else b""
            ):
                return self.say("error", "房间号或密码错误")
        if (
            name in r.holds
            or name in r.users
            or len(r.users) + len(r.holds) >= self.hub.config.max_room_size
        ):
            return self.say("error", "房间已满或昵称已被使用")
        self.enter(r, name)

    def handle(self, b: bytes) -> None:
        """首字节 0/1/2 分别对应视频续帧、首帧和语音；其余为控制消息。"""
        r = self.room
        if b[0] <= 2:
            if not r or len(b) < 3:
                return
            if b[0] == 2:
                if not self.mic or len(b) > 1024:
                    return
                name = self.name.encode()
                for v in r.users.values():
                    if v is not self and v.voice and v.out.qsize() < 9:
                        v.put(bytes([2, len(name)]) + name + b[1:])
            elif self.live:
                for v in r.users.values():
                    if v.watch is not self:
                        continue
                    if v.slow and v.out.qsize() <= 1:
                        v.slow = False
                        self.say("refresh")
                    # 丢弃残缺 WebM 流，等下一组首帧恢复。
                    if not b[0] and not v.ready:
                        continue
                    if v.out.qsize() >= 10:
                        v.ready, v.slow = False, True
                        if time.monotonic() - self.last > 4:
                            self.last = time.monotonic()
                            self.say("slow")
                    else:
                        v.ready, v.slow = True, False
                        v.put(b)
            return
        if len(b) > 1024:
            return
        msg = json.loads(b)
        if not isinstance(msg, list) or not msg or not all(isinstance(x, str) for x in msg):
            return
        for value in msg:
            value.encode("utf-8")
        op, *a = msg
        if op == "ping":
            return self.say("pong")
        if not r:
            return self.lobby(op, a)
        if op == "voice":
            self.voice = True
        elif op == "leave":
            self.leave()
            self.say("left")
        elif (
            op == "chat"
            and len(a) == 1
            and a[0].strip()
            and a[0].isprintable()
            and len(a[0]) <= 100
        ):
            for u in r.users.values():
                u.say("chat", self.name, a[0])
        elif (
            op == "viewer"
            and len(a) == 5
            and self.watch
            and a[0] == self.watch.name
            and time.monotonic() - self.metric >= 0.65
        ):
            try:
                vals = list(map(int, a[1:]))
            except ValueError:
                return
            if all(
                lo <= v <= hi
                for lo, v, hi in zip([0, 0, 0, -1], vals, [360, 150000, 60000, 120000])
            ):
                self.metric = time.monotonic()
                self.watch.say("viewer", self.name, *vals)
        elif op in ("start", "stop", "mic", "watch"):
            if op == "mic" and self.voice:
                self.mic = a == ["on"]
            elif op == "watch" and len(a) == 1:
                v = r.users.get(a[0])
                self.watch = v if v and v.live and v is not self else None
                self.ready = self.slow = False
                if self.watch:
                    v.say("refresh")
                elif a[0]:
                    self.say("ended")
            elif op in ("start", "stop"):
                self.live = op == "start"
            self.hub.update(r)
