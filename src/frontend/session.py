"""房间事件、成员音量与连接状态。"""

import logging
import queue
import time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QSlider,
)

from src.core import media
from src.services.link import Link

from .settings import cfg
from .widgets import avatar, button, clear, label, row


class Session:
    """把中转协议消息映射为界面状态。"""

    def connect_server(self) -> None:
        try:
            port = int(self.port.text())
            if not 0 < port < 65536:
                raise ValueError()
        except ValueError:
            self.status.setText("请检查端口")
            return
        if not self.nick.text().strip() or not self.host.text().strip():
            self.status.setText("请填写地址和昵称")
            return
        self.offline = False
        for field in (self.host, self.port, self.token, self.nick):
            field.setReadOnly(True)
        self.connect_btn.setEnabled(False)
        self.back.show()
        self.status.setText("正在连接…")
        self.conn = Link(
            (self.host.text().strip(), port, self.token.text().strip()),
            lambda m: self.incoming.emit(conn, m),
        )
        conn = self.conn
        conn.start()

    def send(self, *args):
        if self.conn:
            self.conn.send(*args)

    def local(self) -> None:
        self.switch_server()
        self.offline = True
        self.status.setText("离线预览")
        self.open_room("本机", self.nick.text().strip() or "我")
        self.roster({self.me: False}, 0, {})

    def open_room(self, code, name):
        self.room, self.me = code, name
        self.members = {}
        clear(self.people)
        self.back.show()
        self.mix = media.Mixer(lambda e: self.incoming.emit(None, ["audio", e]))
        self.mute.setChecked(False)
        self.stack.setCurrentIndex(2)
        self.number.setText(code + "  ·  复制")
        self.number.setVisible(not self.offline)
        self.micbtn.setEnabled(not self.offline)
        self.chat.setPlaceholderText("本机弹幕预览" if self.offline else "发条弹幕，按 Enter 发送")
        self.sources()
        self.send("voice")

    def enter(self, op):
        self.send(
            op,
            self.nick.text().strip(),
            self.code.text() if op == "join" else "",
            self.pw.text(),
            self.title.text(),
        )

    def refresh(self) -> None:
        if self.stack.currentIndex() == 1:
            self.send("list")

    def receive(self, origin, msg):
        if origin is not None and self.conn is not origin:
            return
        if isinstance(msg, bytes):
            if not self.mix:
                return
            if msg[0] == 2:
                try:
                    self.mix.voice(msg)
                except (ValueError, IndexError, media.av.FFmpegError):
                    logging.getLogger(__name__).warning("语音解码失败", exc_info=True)
            elif self.target:
                if msg[0] == 1:
                    self.stop_player()
                    mix = self.mix
                    self.player = media.Player(
                        lambda data: mix.add(None, data),
                        lambda e: self.incoming.emit(origin, ["decode", e]),
                    )
                if self.player:
                    try:
                        self.player.feed(msg[2:])
                    except queue.Full:
                        self.reset_video()
            return
        op, *a = msg
        if op == "online":
            for key, w in [("name", self.nick), ("host", self.host), ("port", self.port)]:
                self.settings.setValue(key, w.text())
            self.token.clear()
            self.lobby()
        elif op == "rooms":
            clear(self.listbox)
            if not a[0]:
                self.listbox.addWidget(label("还没有房间，创建一个邀请朋友吧。", "sub"))
            for code, title, n, live, locked in a[0]:

                def choose(c=code, password=locked):
                    self.code.setText(c)
                    if password and not self.pw.text():
                        self.pw.setFocus()
                    else:
                        self.enter("join")

                self.listbox.addWidget(
                    button(
                        f"{title}    ·    {code}     {n}/8 人     {live} 共享    "
                        + ("需密码" if locked else "加入"),
                        choose,
                    )
                )
            self.listbox.addStretch()
        elif op == "room":
            self.pw.clear()
            self.status.setText(a[3])
            self.open_room(a[0], a[1])
        elif op == "ping":
            self.ping = a[0]
        elif op == "people" and self.mix:
            self.roster(*a)
        elif op == "left" or op == "expired":
            self.lobby()
        elif op == "ended":
            self.watch(self.me)
        elif op == "failed":
            self.switch_server()
            self.status.setText("连接失败  " + a[0][:55])
        elif op == "retry":
            self.cleanup()
            self.stack.setCurrentIndex(0)
            self.status.setText(f"正在重连 · {a[0]}")
        elif op == "error" or op == "audio":
            self.status.setText(a[0][:64])
        elif op == "decode" and self.target:
            self.status.setText("重新缓冲画面")
            self.reset_video()
        elif op == "mic_error" and self.mic is a[0]:
            self.toggle_mic()
            self.status.setText("麦克风不可用 " + a[1][:40])
        elif op == "share_error" and self.share and self.share.stop is a[0]:
            self.toggle_share()
            self.status.setText("共享停止 " + a[1][:48])
        elif op == "limit":
            self.cap = a[0]
            if self.share:
                self.share.kbps = self.rate()
                self.share.refresh.set()
        elif op == "refresh" and self.share:
            self.share.refresh.set()
        elif op == "slow" and self.share:
            self.share.kbps = max(200, int(self.share.kbps * 0.75))
            self.share.refresh.set()
        elif op == "viewer":
            self.reports[a[0]] = (time.monotonic(), *a[1:])
        elif op == "chat" and self.dan.isChecked():
            self.show_note(a[0] + "  " + a[1])

    def show_note(self, text: str) -> None:
        if self.dan.isChecked():
            self.canvas.note(text)
            if self.top.isChecked():
                self.overlay.note(text)

    def roster(self, members, n, mics):
        self.members, self.n, self.mics = members, n, mics
        self.count.setText(f"房间成员   {len(members)}")
        self.viewers.setText(f"{n} 人观看" if n else "暂无观众")
        if not n:
            self.reports.clear()
        clear(self.people)
        for name, live in members.items():
            active = name == (self.target or self.me)
            btn = button(
                name[:7].replace("&", "&&") + ("  · 麦" if mics.get(name) else ""),
                lambda x=name: self.watch(x),
                "active" if active else "",
            )
            avatar(btn, name, live)
            btn.setToolTip(name + (" · 正在共享" if live else " · 暂未共享"))
            btn.setEnabled(live or name == self.me)
            self.people.addWidget(btn)
            if name != self.me:
                slider = QSlider(Qt.Horizontal)
                slider.setRange(0, cfg.max_volume)
                slider.setValue(round(100 * self.mix.volumes.get(name, 1)))
                val = label(str(slider.value()) + "%", "sub")
                val.setFixedWidth(42)

                def adjust(value, key=name, txt=val):
                    self.mix.volumes[key] = value / 100
                    txt.setText(str(value) + "%")

                slider.valueChanged.connect(adjust)
                row(self.people, slider, val)
        self.people.addStretch()

    def stop_player(self) -> None:
        if self.player:
            self.player.close()
        self.player = None
        if self.mix:
            with self.mix.lock:
                self.mix.tracks.pop(None, None)

    def reset_video(self) -> None:
        self.stop_player()
        self.send("watch", self.target)

    def watch(self, name):
        self.target = "" if name == self.me else name
        self.reset_video()
        self.who.setText(self.target or "我的预览")
        if self.mix:
            self.roster(self.members, self.n, self.mics)

    def post(self) -> None:
        text = self.chat.text().strip()
        if text:
            if self.offline:
                self.show_note(text)
            else:
                self.send("chat", text)
            self.chat.clear()

    def cleanup(self) -> None:
        self.full(False)
        if self.mic:
            self.toggle_mic()
        if self.share:
            self.toggle_share()
        self.stop_player()
        if self.mix:
            self.mix.stop.set()
        self.mix = None
        self.target = ""
        self.who.setText("我的预览")
        self.top.setChecked(False)
        self.canvas.notes.clear()
        self.sound.setChecked(False)
        self.canvas.image = None
        self.chat.clear()
        self.reports.clear()
        self.counter = (0, 0, 0, 0)
        self.cap = 0
        self.graph.values = [0] * 40

    def lobby(self) -> None:
        self.cleanup()
        self.stack.setCurrentIndex(1)
        self.status.setText("已连接  ·  " + self.host.text())
        self.refresh()

    def leave(self) -> None:
        if self.offline:
            self.switch_server()
        else:
            self.cleanup()
            self.send("leave")

    def switch_server(self) -> None:
        self.cleanup()
        if self.conn:
            self.conn.close()
        self.conn = None
        self.stack.setCurrentIndex(0)
        self.back.hide()
        self.pw.clear()
        for field in (self.host, self.port, self.token, self.nick):
            field.setReadOnly(False)
        self.connect_btn.setEnabled(True)
        self.status.setText("本机就绪")
