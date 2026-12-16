"""把本地预览和真实房间统一映射到原版 UI 的事件。"""

import secrets

from PySide6.QtCore import QObject, Signal

from src.services.link import Link


class Session(QObject):
    """网络线程只投递事件，不直接读写窗口。"""

    incoming = Signal(object, object)

    def __init__(self, notify, reply):
        super().__init__()
        self.notify, self.reply = notify, reply
        self.incoming.connect(self.receive)
        self.rooms = {}
        self.pending = self.link = None
        self.active_id = ""
        self.reset()

    def reset(self):
        if self.pending:
            self.pending[0].close()
            self.pending = None
        if self.link:
            self.link.close()
            self.link = None
        self.active_id = ""
        self.user = ""
        self.live = self.watching = self.mic = False

    def connect_to(self, seq, key, title, address):
        if self.pending or self.user or self.live:
            raise ValueError("请先退出房间或等待连接完成")
        link = Link(address, lambda msg: self.incoming.emit(link, msg))
        self.pending = (link, seq, key, title)
        link.start()

    def receive(self, link, msg):
        if self.pending and self.pending[0] is link:
            _, seq, key, title = self.pending
            if msg[0] == "online":
                self.pending = None
                self.reset()
                self.link, self.active_id = link, key
                self.reply(seq, title)
            elif msg[0] == "failed":
                self.pending = None
                self.reply(seq, None, msg[1])
            return
        if self.link is not link:
            return
        if isinstance(msg, bytes):
            self.notify(msg)
            return
        op = msg[0]
        if op == "room":
            self.user = msg[2]
            link.send("voice")
            # 恢复票据只在 Python 连接层使用。
            msg[3] = None
        elif op in ("left", "expired"):
            self.user = ""
            self.live = False
        elif op == "ping":
            msg[0] = "latency"
        elif op == "retry":
            if msg[1] == 1:
                self.notify(["offline", "网络中断"])
        elif op == "failed":
            self.reset()
        self.notify(msg)

    def roster(self):
        self.notify(
            [
                "people",
                {self.user or "我": self.live, "本机回放": self.live},
                int(self.watching),
                {self.user or "我": self.mic},
            ]
        )

    def command(self, op, *a):
        if self.link:
            if op == "leave" and not self.link.writer:
                self.reset()
                self.notify(["failed"])
                return
            if op in ("start", "stop", "leave"):
                self.live = op == "start"
            self.link.send(op, *a)
            return
        if op == "list":
            self.notify(
                ["rooms", [[code, r[0], 0, 0, bool(r[1])] for code, r in self.rooms.items()]]
            )
        elif op in ("create", "join"):
            name, code, password, title = a
            if op == "create":
                while True:
                    code = str(100000 + secrets.randbelow(900000))
                    if code not in self.rooms:
                        break
                self.rooms[code] = (title or name + " 的房间", password)
            if code not in self.rooms or self.rooms[code][1] != password:
                self.notify(["error", "本地房间号或密码不正确"])
                return
            self.user = name
            self.notify(["room", code, name, None, self.rooms[code][0]])
            self.roster()
        elif op == "leave":
            self.reset()
            self.notify(["left"])
        elif op in ("start", "stop", "watch", "mic"):
            if op == "start":
                self.live = True
            if op == "stop":
                self.live = False
                if self.watching:
                    self.notify(["ended"])
                self.watching = False
            if op == "mic":
                self.mic = a[0] == "on"
            if op == "watch":
                self.watching = bool(a[0]) and self.live
                if self.watching:
                    self.notify(["refresh"])
            self.roster()

    def packet(self, b: bytes):
        if self.link:
            if self.user and (self.live or b[0] == 2):
                self.link.send(b)
        elif self.live and self.watching and b[0] < 2:
            self.notify(b)
