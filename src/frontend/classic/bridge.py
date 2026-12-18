"""本地页面调用的最小桌面接口。"""

import base64
import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
from PySide6.QtCore import QObject, Signal, Slot

from src.core import media
from src.services.capture import Sources
from src.services.profiles import Profiles

from .session import Session

log = logging.getLogger(__name__)


class Bridge(QObject):
    response = Signal(int, str)
    streamEvent = Signal(str, str)
    problem = Signal(object, str)
    video = Signal(object, bytes)
    completed = Signal(int, object, str)

    def __init__(self, window, folder: Path):
        super().__init__(window)
        self.window = window
        self.profiles = Profiles(folder / "servers.json")
        self.session = Session(self.notify, self.reply)
        self.sources = Sources()
        self.preview_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="LocalPreview")
        self.share = self.mic = None
        self.mic_level = 0
        self.mic_thread = None
        self.mic_gain = 1.5
        self.interpolate = False
        self.closed = False
        self.preview_id = None
        self.problem.connect(self.failed)
        self.video.connect(self.forward)
        self.completed.connect(self.reply)

    def notify(self, data):
        if self.closed:
            return
        if isinstance(data, bytes):
            self.streamEvent.emit("audio" if data[0] == 2 else "V", base64.b64encode(data).decode())
        else:
            self.streamEvent.emit("control", json.dumps(data, ensure_ascii=False))

    def reply(self, seq, result=None, error=""):
        if not self.closed:
            self.response.emit(seq, json.dumps([result, error], ensure_ascii=False))

    def forward(self, source, b):
        if source is self.share and source.encoding:
            self.session.packet(b)

    def failed(self, source, reason):
        if source is self.share:
            self.release()
            self.notify(["captureError", reason])
        elif source is self.mic:
            self.microphone(False)
            self.notify(["micError", reason])

    def release(self):
        if self.share:
            self.share.stop.set()
            self.share = None
            self.preview_id = None

    def microphone(self, on):
        if self.mic:
            self.mic.set()
            self.mic = None
        self.mic_level = 0
        if on:
            stop = self.mic = threading.Event()

            def level(v):
                if self.mic is stop:
                    self.mic_level = v

            def packet(b):
                if self.mic is stop:
                    self.session.packet(b)

            self.mic_thread = media.spawn(
                media.record,
                stop,
                True,
                packet,
                lambda e: self.problem.emit(stop, e),
                level,
                lambda: self.mic_gain,
            )

    def selection(self, key, sound):
        source = self.sources.resolve(key)
        if isinstance(sound, list):
            keys = key if isinstance(key, list) else [key]
            inputs = source if isinstance(source, list) else [source]
            sound = [
                item["window_hwnd"]
                for k, item in zip(keys, inputs, strict=True)
                if k in sound and "window_hwnd" in item
            ]
        return source, sound

    def capture(self, key, h, f, rate, sound):
        source, sound = self.selection(key, sound)
        self.release()
        share = self.share = media.Share(
            source,
            h,
            f,
            rate,
            sound,
            lambda b: self.video.emit(share, b) if self.share is share and share.encoding else None,
            lambda e: self.problem.emit(share, e),
        )
        share.encoding = False
        share.interpolate = self.interpolate
        share.start()

    def preview(self):
        """预览只响应当前页面的单个拉取请求，避免积压图像。"""
        share = self.share
        frame = share.preview if share else None
        if frame is None or frame is self.preview_id:
            return None
        ok, buf = cv2.imencode(
            ".jpg", cv2.cvtColor(frame, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 85]
        )
        if ok and share is self.share:
            self.preview_id = frame
            return base64.b64encode(buf).decode()

    def async_call(self, seq, fn, *args):
        def job():
            try:
                result = fn(*args)
                if not self.closed:
                    self.completed.emit(seq, result, "")
            except Exception:
                log.exception("读取画面失败")
                if not self.closed:
                    self.completed.emit(seq, None, "读取画面失败")

        if fn == self.preview:
            self.preview_worker.submit(job)
        else:
            media.spawn(job)

    @Slot(str)
    def packet(self, text):
        if len(text) > 3_000_000:
            return
        try:
            b = base64.b64decode(text, validate=True)
            if len(b) >= 3 and b[0] <= 2:
                self.session.packet(b)
        except ValueError:
            log.warning("忽略无效媒体包")

    @Slot(int, str)
    def invoke(self, seq, text):
        if self.closed:
            return
        try:
            op, *args = json.loads(text)
            result = None
            if op == "profile":
                action, *params = args
                if action == "list":
                    result = self.profiles.list()
                elif self.session.pending:
                    raise ValueError("正在连接")
                elif action == "local":
                    self.session.reset()
                elif action == "connect":
                    return self.session.connect_to(seq, params[0], *self.profiles.get(params[0]))
                elif action in ("save", "delete"):
                    if params[0] and self.session.active_id == params[0]:
                        raise ValueError("请先切换至本地模式")
                    if action == "save":
                        self.profiles.save(*params)
                    else:
                        self.profiles.delete(*params)
            elif op == "command":
                self.session.command(*args)
            elif op == "sources":
                return self.async_call(seq, self.sources.list, *args)
            elif op == "select":
                self.capture(*args)
            elif op == "gain":
                self.mic_gain = max(0, min(4, float(args[0])))
            elif op == "switch" and self.share:
                self.share.switch(*self.selection(*args))
            elif op == "interpolate":
                self.interpolate = bool(args[0])
                if self.share:
                    self.share.interpolate = self.interpolate
            elif op == "preview":
                return self.async_call(seq, self.preview)
            elif op == "release":
                self.release()
            elif op == "mic":
                self.microphone(args[0])
            elif op == "levels":
                s = self.share
                result = [
                    self.mic_level,
                    s.level if s else 0,
                    s.captures if s else 0,
                    s.sent if s else 0,
                ]
            elif op == "encode" and self.share:
                if args[0]:
                    _, h, f, kbps = args
                    self.share.mode = (h, f)
                    self.share.kbps = kbps
                    self.share.refresh.set()
                self.share.encoding = bool(args[0])
            elif op == "quality" and self.share:
                self.share.mode = tuple(args)
                self.share.refresh.set()
            elif op in {
                "mini",
                "fullscreen",
                "max",
                "min",
                "quit",
                "copy",
                "layer",
                "line",
                "drag",
                "size",
            }:
                result = self.window.action(op, *args)
            self.reply(seq, result)
        except ValueError as e:
            self.reply(seq, None, str(e))
        except Exception:
            log.exception("界面操作失败")
            self.reply(seq, None, "操作失败，请检查本机日志")

    def close(self):
        self.closed = True
        self.preview_worker.shutdown(wait=False, cancel_futures=True)
        workers = [getattr(x, "thread", None) for x in (self.share, self.session.link)] + [
            self.mic_thread
        ]
        self.release()
        self.microphone(False)
        self.session.reset()
        for worker in workers:
            if worker and worker.is_alive():
                worker.join(0.65)
