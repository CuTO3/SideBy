"""Windows Graphics Capture 多窗口采集与可切换的编码会话。"""

import logging
import threading
import time
from collections import deque
from collections.abc import Callable

import av
import cv2

from . import audio, desktop
from .composite import Smooth, compose, fit
from .runtime import CAPTURE_TIMEOUT, MAX_FPS, PREVIEW_FPS, PREVIEW_HEIGHT, spawn
from .video import AudioMux, Mux

log = logging.getLogger(__name__)
type Source = dict[str, int] | list[dict[str, int]]
type Sound = bool | list[int]


def _selection(source: Source, sound: Sound):
    inputs = source if isinstance(source, list) else [source]
    if len(inputs) > 4 or (not inputs and not sound):
        raise ValueError("最多可同时共享四个窗口")
    handles = set()
    for item in inputs:
        if not isinstance(item, dict) or len(item) != 1:
            raise ValueError("无效的共享来源")
        key, value = next(iter(item.items()))
        if type(value) is not int or value <= 0:
            raise ValueError("来源编号无效")
        if key == "window_hwnd" and value not in handles:
            handles.add(value)
        elif key != "monitor_index" or len(inputs) != 1:
            raise ValueError("多选仅支持不同的应用窗口")
    if isinstance(sound, list):
        if len(sound) > 4 or not all(type(hwnd) is int and hwnd > 0 for hwnd in sound):
            raise ValueError("请选择最多四个有效音频窗口")
        sound = list(dict.fromkeys(sound)) or False
    elif not isinstance(sound, bool):
        raise TypeError("请选择音频来源")
    return [x.copy() for x in inputs], sound


class Share:
    """切换时立刻停止旧帧转发，采集及设备销毁都在工作线程完成。"""

    def __init__(
        self,
        source: Source,
        height: int,
        fps: int,
        kbps: int,
        sound: Sound,
        output: Callable,
        fail: Callable,
    ):
        self.stop = threading.Event()
        self.refresh = threading.Event()
        self.kbps = kbps
        self.preview = None
        self.encoding = True
        self.interpolate = False
        self.muted = False
        self.level = 0.0
        self.mode = (height, fps)
        self.frames = self.sent = self.captures = self.interpolated = 0
        self._selection = _selection(source, sound)
        self._output = output
        self._fail = fail
        self.thread = threading.Thread(target=self.run, daemon=True, name="Sideby capture")

    def start(self) -> None:
        if not self.stop.is_set():
            self.thread.start()

    def switch(self, source: Source, sound: Sound | None = None) -> None:
        """新来源和声音授权一起替换。重复选择相同来源不打断当前会话。"""
        selection = _selection(source, self._selection[1] if sound is None else sound)
        if selection != self._selection:
            self._selection = selection
            self.preview = None
            self.level = 0.0

    def run(self):
        try:
            while not self.stop.is_set():
                current = self._selection
                try:
                    self._run_selection(current)
                except Exception:
                    if current is self._selection:
                        raise
                    log.debug("旧来源已释放", exc_info=True)
        except BaseException as exc:
            if not self.stop.is_set():
                log.exception("共享采集失败")
                self._fail(str(exc))
        finally:
            self.stop.set()

    def _run_selection(self, selection):
        from windows_capture import WindowsCapture

        sources, sound = selection
        controls = []
        done = threading.Event()
        frames = [None] * len(sources)
        samples = deque(maxlen=6)
        mux = audio_thread = None

        def active():
            return not self.stop.is_set() and not done.is_set() and selection is self._selection

        def fail(reason):
            if active():
                done.set()
                self._fail(reason)
                self.stop.set()

        def open_input(index, source, border=False):
            cap = WindowsCapture(draw_border=border, **source)
            last = 0.0

            @cap.event
            def on_frame_arrived(frame, control):
                nonlocal last
                if not active():
                    control.stop()
                    return
                # 避免高刷桌面每秒向内存复制数百幅全屏帧。
                now = time.monotonic()
                if now - last < 0.65 / (self.mode[1] if self.encoding else PREVIEW_FPS):
                    return
                last = now
                frames[index] = frame.frame_buffer.copy(order="C")
                if index == 0:
                    self.captures += 1

            @cap.event
            def on_closed():
                fail("共享窗口已关闭，请重新选择来源")

            try:
                return cap.start_free_threaded()
            except Exception:
                if border is None:
                    raise
                log.warning("无边框采集不可用，保留系统默认边框", exc_info=True)
                return open_input(index, source, None)

        def send(packet):
            if active() and self.encoding:
                self.sent += len(packet)
                self._output(packet)

        def sound_frame(pcm):
            if active():
                if self.muted:
                    pcm = pcm * 0
                self.level = float(abs(pcm).max())
                samples.append(pcm)

        try:
            for i, source in enumerate(sources):
                if not active():
                    return
                controls.append(open_input(i, source))
            if sound is True:
                audio_thread = spawn(audio.record, done, False, sound_frame, fail)
            elif sound:
                audio_thread = spawn(audio.record_sources, done, sound, sound_frame, fail)

            if not sources:
                while active():
                    if not self.encoding or self.refresh.is_set():
                        self.refresh.clear()
                        if mux:
                            mux.close()
                            mux = None
                    if not self.encoding:
                        samples.clear()
                        done.wait(0.02)
                        continue
                    if not samples:
                        done.wait(0.005)
                        continue
                    if mux is None:
                        mux = AudioMux(send)
                    mux.frame(samples.popleft())
                return

            handles = [x["window_hwnd"] for x in sources if "window_hwnd" in x]
            layout = last_layout = None
            next_layout = 0
            started = time.monotonic()
            next_frame = started
            last_preview = 0.0
            last_preview_image = None
            last_inputs = raw = previous = old_height = None
            smoother = Smooth()
            while active():
                now = time.monotonic()
                current = frames.copy()
                if handles and now >= next_layout:
                    layout = desktop.layout(handles)
                    next_layout = now + 1 / PREVIEW_FPS
                if any(im is None for im in current):
                    if now - started > CAPTURE_TIMEOUT:
                        raise RuntimeError("未获取到画面，请检查所选窗口是否可见")
                    self.stop.wait(0.01)
                    continue
                height, fps = self.mode
                preview_only = not self.encoding
                if preview_only:
                    height = PREVIEW_HEIGHT
                fps = min(MAX_FPS, max(1, fps))
                if (
                    layout != last_layout
                    or old_height != height
                    or last_inputs is None
                    or any(a is not b for a, b in zip(current, last_inputs, strict=True))
                ):
                    raw = (
                        compose(current, height, layout)
                        if layout
                        else fit(current[0], int(height * 16 / 9), height)
                    )
                    last_layout = layout
                    old_height = height
                    last_inputs = current
                image = smoother.apply(raw, now, fps) if self.interpolate else raw
                if image is not raw:
                    self.interpolated += 1
                if image is not last_preview_image and now - last_preview >= 0.95 / PREVIEW_FPS:
                    last_preview_image = image
                    preview = cv2.cvtColor(image, cv2.COLOR_BGRA2RGB)
                    if active():
                        self.preview = preview
                    last_preview = now
                if preview_only or not self.encoding:
                    if mux:
                        mux.close()
                        mux = None
                    self.stop.wait(1 / PREVIEW_FPS)
                    next_frame = time.monotonic()
                    continue
                h, w = image.shape[:2]
                settings = w, h, fps, self.kbps
                if not mux or self.refresh.is_set() or settings != previous:
                    self.refresh.clear()
                    if mux:
                        mux.close()
                    mux = Mux(*settings, bool(sound), send)
                    previous = settings
                    start = next_frame = now
                    index = -1
                index = max(index + 1, (now - start) * fps)
                # 直接引用连续 BGRA 缓冲，避免从 NumPy 再拷贝一帧。
                mux.frame(av.VideoFrame.from_numpy_buffer(image, format="bgra"), index, samples)
                self.frames += 1
                # 过载时跳过旧时隙，不为追赶时间戳而突发编码。
                next_frame = max(next_frame + 1 / fps, time.monotonic())
                # Windows 的 Event.wait 在高帧率下可能按系统时钟粒度超时。
                # Python 3.12 的 sleep 使用高精度等待计时器。
                delay = next_frame - time.monotonic()
                if delay > 0:
                    time.sleep(delay)
        finally:
            done.set()
            for control in controls:
                try:
                    control.stop()
                except Exception:
                    log.exception("释放采集设备失败")
            if mux:
                try:
                    mux.close()
                except Exception:
                    log.exception("释放编码器失败")
            if audio_thread:
                audio_thread.join(timeout=1)
