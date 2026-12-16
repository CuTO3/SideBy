"""采集控制和实时指标。"""

import ctypes
import threading
import time

from PySide6.QtWidgets import (
    QApplication,
)

from src.core import media
from src.core.media.runtime import CLUSTER_MS

from .settings import cfg


class Studio:
    """管理本地共享和观看数据。"""

    def sources(self) -> None:
        self.source.clear()
        self.source.setMinimumWidth(1)
        for i in range(len(QApplication.screens())):
            self.source.addItem("整个屏幕  " + str(i + 1), {"monitor_index": i + 1})
        user = ctypes.windll.user32

        @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        def add(hwnd, _):
            handle = ctypes.c_void_p(hwnd)
            if (
                user.IsWindowVisible(handle)
                and not user.IsIconic(handle)
                and hwnd != int(self.winId())
            ):
                title = ctypes.create_unicode_buffer(256)
                user.GetWindowTextW(handle, title, 256)
                if title.value and title.value != "Program Manager":
                    self.source.addItem(title.value, {"window_hwnd": hwnd})
            return True

        user.EnumWindows(add, 0)
        self.source.view().setMinimumWidth(380)

    def preset(self, i):
        self.resolution.setCurrentIndex([1, 2, 3][i])
        self.fps.setCurrentIndex([3, 3, 1][i])

    def toggle_mic(self) -> None:
        if self.mic:
            self.mic.set()
            self.mic = None
            self.send("mic", "off")
        else:
            stop = self.mic = threading.Event()
            self.send("mic", "on")
            media.spawn(
                media.record,
                stop,
                True,
                self.conn.send,
                lambda e: self.incoming.emit(None, ["mic_error", stop, e]),
            )
        self.micbtn.setChecked(bool(self.mic))
        self.micbtn.setText("关闭麦克风" if self.mic else "打开麦克风")

    def rate(self) -> int:
        manual = self.bitrate.currentIndex()
        rate = (
            int(self.bitrate.currentText().split()[0]) * 1000
            if manual
            else cfg.kbps[self.resolution.currentIndex()]
        )
        return min(rate, self.cap) if self.cap else rate

    def toggle_share(self) -> None:
        if self.share:
            self.share.stop.set()
            self.share = None
            self.send("stop")
            self.cap = 0
            self.reports.clear()
        else:
            self.send("start")
            conn = self.conn
            share = self.share = media.Share(
                self.source.currentData(),
                int(self.resolution.currentText()[:-1]),
                int(self.fps.currentText().split()[0]),
                self.rate(),
                self.sound.isChecked(),
                lambda b: conn.send(b) if conn and self.share is share else None,
                lambda e: self.incoming.emit(None, ["share_error", share.stop, e]),
            )
            share.start()
        for w in [
            self.source,
            self.resolution,
            self.fps,
            self.bitrate,
            self.profile,
            self.sound,
            self.scan,
        ]:
            w.setEnabled(not self.share)
        self.sharebtn.setText("停止共享" if self.share else "开始共享")
        if self.offline and self.mix:
            self.roster({self.me: bool(self.share)}, 0, {})

    def render(self) -> None:
        if self.stack.currentIndex() != 2:
            return
        image = (
            (self.player.image if self.player else None)
            if self.target
            else (self.share.preview if self.share else None)
        )
        if self.overlay.isVisible() and self.overlay.notes:
            self.overlay.update()
        old_hint = self.canvas.empty
        self.canvas.empty = (
            "正在等待画面…" if self.target or self.share else "选择右侧画面来源，或点击成员观看共享"
        )
        if (
            image is not self.canvas.image
            or self.canvas.notes
            or old_hint != self.canvas.empty
            or getattr(self, "hadnotes", False)
        ):
            self.canvas.image = image
            self.hadnotes = bool(self.canvas.notes)
            self.canvas.update()

    def stats(self) -> None:
        now = time.monotonic()
        dt = max(0.001, now - self.last)
        self.last = now
        s, p = self.share, self.player
        counts = (
            s.captures if s else 0,
            s.sent if s else 0,
            p.frames if p else 0,
            p.total if p else 0,
        )
        fps, k, received, rk = [
            max(0, round((v - old) * factor / dt))
            for v, old, factor in zip(counts, self.counter, [1, 0.008, 1, 0.008])
        ]
        self.counter = counts
        if p and self.target:
            self.send(
                "viewer",
                self.target,
                str(received),
                str(rk),
                str(p.q.qsize() * CLUSTER_MS),
                str(self.ping if self.ping is not None else -1),
            )
        reports = [v for v in self.reports.values() if now - v[0] < cfg.report_ttl]
        est = min((v[1] for v in reports), default=None)
        delay = max(
            (
                v[3] + (self.ping + v[4]) // 2
                for v in reports
                if v[4] >= 0 and self.ping is not None
            ),
            default=None,
        )
        if self.target:
            values = [
                f"接收帧率\n{received} fps",
                f"缓冲队列\n{p.q.qsize() if p else 0} 块",
                f"往返延迟\n{self.ping or 0} ms",
                "接收速率\n%.2f Mbps" % (rk / 1000),
            ]
        else:
            values = [
                f"采集帧率\n{fps} fps",
                "观众帧率\n" + (str(est) + " fps" if est is not None else "暂无回报"),
                "预计延迟\n" + (str(delay) + " ms" if delay is not None else "—"),
                "编码速率\n%.2f Mbps" % (k / 1000),
            ]
        for w, value in zip(self.stat, values):
            w.setText(value)
        self.graph.values = self.graph.values[1:] + [rk if self.target else k]
        self.graph.update()
