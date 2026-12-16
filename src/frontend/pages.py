"""登录、大厅和房间布局。"""

import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QCheckBox, QLabel, QLineEdit, QScrollArea

from .settings import ASSETS, cfg
from .widgets import Canvas, Graph, Overlay, button, combo, edit, label, panel, row


class Pages:
    """构建页面并绑定交互。"""

    def login_page(self) -> None:
        page, outer = panel(True, 0, "")
        hero, left = panel()
        hero.setFixedSize(420, 480)
        hero.setStyleSheet(
            "QFrame#panel{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #303a76,stop:1 #182039)}"
        )
        logo = QLabel()
        pix = QPixmap(160, 160)
        pix.fill(Qt.transparent)
        painter = QPainter(pix)
        QSvgRenderer(str(ASSETS / "images/logo.svg")).render(painter)
        painter.end()
        logo.setPixmap(pix)
        left.addStretch()
        for w in [logo, label("Sideby  比邻", "title"), label("隔着屏幕，也能坐在你身旁。", "sub")]:
            w.setAlignment(Qt.AlignCenter)
            left.addWidget(w)
        left.addStretch()
        form, f = panel(False, 30)
        form.setFixedSize(420, 480)
        self.host = edit("服务器地址", self.settings.value("host", "127.0.0.1"))
        self.port = edit("端口", self.settings.value("port", str(cfg.port)))
        self.port.setFixedWidth(98)
        self.token = edit("粘贴服务器 Token", os.getenv("SIDEBY_TOKEN", ""))
        self.token.setEchoMode(QLineEdit.Password)
        self.nick = edit("你的昵称", self.settings.value("name", "我"))
        self.nick.setMaxLength(20)
        self.connect_btn = button("连接服务器", self.connect_server, "primary")
        f.addWidget(label("和朋友一起看", "title"))
        f.addWidget(label("服务器地址与端口", "sub"))
        row(f, self.host, self.port)
        f.addWidget(self.token)
        f.addWidget(self.nick)
        f.addWidget(self.connect_btn)
        f.addWidget(button("本机离线预览", self.local))
        f.addWidget(label("只保存地址和昵称。Token 仅在本次连接中使用。", "sub"))
        f.addWidget(label("PYTHON   /   0.8.0   测试版", "mint"))
        row(outer, None, hero, form, None)
        self.stack.addWidget(page)

    def lobby_page(self) -> None:
        page, h = panel(True, 0, "")
        rooms, r = panel()
        row(r, label("房间大厅", "title"), None, button("刷新", self.refresh))
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        body, self.listbox = panel()
        sc.setWidget(body)
        r.addWidget(sc)
        form, f = panel(False, 22)
        form.setFixedWidth(340)
        self.title = edit("房间名称（选填）")
        self.title.setMaxLength(26)
        self.code = edit("六位房间号")
        self.pw = edit("房间密码（选填）")
        self.pw.setEchoMode(QLineEdit.Password)
        for w in [
            label("房间设置", "brand"),
            self.pw,
            label("创建新房间", "sub"),
            self.title,
            button("创建房间", lambda: self.enter("create"), "primary"),
            label("通过房间号加入", "sub"),
            self.code,
            button("加入房间", lambda: self.enter("join")),
        ]:
            f.addWidget(w)
        f.addStretch()
        h.addWidget(rooms, 1)
        h.addWidget(form)
        self.stack.addWidget(page)

    def room_page(self) -> None:
        page, h = panel(True, 0, "")
        self.side, s = panel(False, 10)
        self.side.setFixedWidth(192)
        self.count = label("成员", "brand")
        s.addWidget(self.count)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        body, self.people = panel(False, 1)
        sc.setWidget(body)
        s.addWidget(sc)
        self.mute = QCheckBox("静音其他人")
        self.mute.toggled.connect(lambda x: setattr(self.mix, "mute", x) if self.mix else None)
        s.addWidget(self.mute)
        self.center, c = panel(False, 10)
        self.head, hb = panel(True, 0)
        self.who = label("我的预览", "brand")
        self.number = button("房间号", lambda: QApplication.clipboard().setText(self.room), "flat")
        row(
            hb,
            button("☰", lambda: self.side.setVisible(not self.side.isVisible()), "flat"),
            self.who,
            None,
            self.number,
            button("退出房间", self.leave, "flat"),
        )
        c.addWidget(self.head)
        self.canvas = Canvas()
        self.canvas.mouseDoubleClickEvent = lambda e: self.full(not self.isFullScreen())
        c.addWidget(self.canvas, 1)
        self.foot, f = panel(False, 0)
        self.stat = [label("—", "sub") for _ in range(4)]
        self.graph = Graph()
        row(f, *self.stat, self.graph)
        self.chat = edit("发条弹幕，按 Enter 发送")
        self.chat.setMaxLength(100)
        self.chat.returnPressed.connect(self.post)
        self.dan = QCheckBox("弹幕")
        self.dan.setChecked(True)
        self.overlay = Overlay(self)
        self.top = QCheckBox("游戏上层")
        self.top.setToolTip("在当前显示器上方显示弹幕，支持窗口和无边框游戏")
        self.top.toggled.connect(self.overlay.enable)
        self.dan.toggled.connect(self.top.setEnabled)
        self.dan.toggled.connect(
            lambda checked: self.top.setChecked(False) if not checked else None
        )
        row(
            f,
            self.dan,
            self.top,
            self.chat,
            button("发送", self.post, "primary"),
            button("全屏", lambda: self.full(True)),
        )
        c.addWidget(self.foot)
        self.controls, g = panel()
        self.controls.setFixedWidth(250)
        self.source = combo([])
        self.scan = button("刷新", self.sources, "flat")
        row(g, label("画面来源", "brand"), None, self.scan)
        g.addWidget(self.source)
        self.profile = combo(["流畅 · 帧率优先", "均衡", "高清 · 画质优先"], 1)
        self.resolution = combo([f"{v}p" for v in cfg.resolutions], 2)
        self.fps = combo([f"{v} fps" for v in cfg.frame_rates], 3)
        self.bitrate = combo(
            ["自动 · 跟随中转上限", "2 Mbps", "4 Mbps", "6 Mbps", "8 Mbps", "12 Mbps", "20 Mbps"]
        )
        self.profile.activated.connect(self.preset)
        g.addWidget(label("画质预设", "sub"))
        g.addWidget(self.profile)
        row(g, self.resolution, self.fps)
        g.addWidget(label("视频码率上限", "sub"))
        g.addWidget(self.bitrate)
        g.addStretch()
        self.sound = QCheckBox("共享系统声音")
        g.addWidget(self.sound)
        g.addWidget(label("系统声音包含所有应用，可能产生回声。", "sub"))
        self.micbtn = button("打开麦克风", self.toggle_mic)
        self.micbtn.setCheckable(True)
        self.sharebtn = button("开始共享", self.toggle_share, "primary")
        self.viewers = label("暂无观众", "mint")
        g.addWidget(self.micbtn)
        g.addWidget(self.viewers)
        g.addWidget(self.sharebtn)
        h.addWidget(self.side)
        h.addWidget(self.center, 1)
        h.addWidget(self.controls)
        self.stack.addWidget(page)
