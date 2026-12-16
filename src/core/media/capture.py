"""Windows Graphics Capture 窗口与屏幕采集。"""

import logging
import threading
import time
from collections import deque
from collections.abc import Callable

import av

from .audio import record
from .runtime import CAPTURE_TIMEOUT, PREVIEW_FPS, spawn
from .video import Mux

log = logging.getLogger(__name__)


class Share:
    """用户确认后启动，采集回调只保留最新帧，编码过慢时跳过陈旧帧。"""

    def __init__(
        self,
        source: dict,
        height: int,
        fps: int,
        kbps: int,
        sound: bool,
        output: Callable,
        fail: Callable,
    ):
        self.stop = threading.Event()
        self.refresh = threading.Event()
        self.kbps = kbps
        self.preview = None
        self.encoding = True
        self.level = 0.0
        self.mode = (height, fps)
        self.frames = self.sent = 0
        self.captures = 0
        self.thread = threading.Thread(
            target=self.run,
            args=(source, height, fps, sound, output, fail),
            daemon=True,
            name="Sideby capture",
        )

    def start(self) -> None:
        """所有回调安装完毕再启动采集。"""
        if self.stop.is_set():
            return
        self.thread.start()

    def run(self, source, height, fps, sound, output, fail):
        capture = mux = audio = previous = None
        frames = deque(maxlen=1)
        samples = deque(maxlen=6)

        def send(b):
            if self.stop.is_set():
                return
            self.sent += len(b)
            output(b)

        try:
            from windows_capture import WindowsCapture

            if (
                not source
                or len(source) != 1
                or not (source.get("monitor_index") or source.get("window_hwnd"))
            ):
                raise ValueError("请选择要共享的屏幕或窗口")
            cap = WindowsCapture(**source)

            @cap.event
            def on_frame_arrived(frame, control):
                if self.stop.is_set():
                    control.stop()
                else:
                    frames.append(frame.frame_buffer.copy())
                    self.captures += 1

            @cap.event
            def on_closed():
                if not self.stop.is_set():
                    fail("共享窗口已关闭")
                self.stop.set()

            capture = cap.start_free_threaded()
            if sound:

                def sound_frame(pcm):
                    self.level = float(abs(pcm).max())
                    samples.append(pcm)

                audio = spawn(record, self.stop, False, sound_frame, fail)
            next_frame = last_preview = 0
            raw = None
            started = time.monotonic()
            while not self.stop.is_set():
                now = time.monotonic()
                if frames:
                    raw = frames.pop()
                if raw is None:
                    if now - started > CAPTURE_TIMEOUT:
                        raise RuntimeError("未获取到画面，请检查窗口是否可见")
                    self.stop.wait(0.01)
                    continue
                height, fps = self.mode
                h, w = raw.shape[:2]
                ratio = min(1, height / h, height * 16 / 9 / w)
                size = int(w * ratio) // 2 * 2, int(h * ratio) // 2 * 2
                if min(size) < 2:
                    self.stop.wait(1 / fps)
                    continue
                f = av.VideoFrame.from_ndarray(raw, format="bgra")
                if now - last_preview >= 1 / PREVIEW_FPS:
                    self.preview = f.reformat(*size, format="rgb24").to_ndarray()
                    last_preview = now
                if not self.encoding:
                    # 只有预览或没有观众时不消耗编码资源。
                    if mux:
                        mux.close()
                        mux = None
                    self.stop.wait(1 / PREVIEW_FPS)
                    continue
                if not mux or self.refresh.is_set() or size != previous:
                    self.refresh.clear()
                    if mux:
                        mux.close()
                        mux = None
                    mux = Mux(*size, fps, self.kbps, sound, send)
                    previous = size
                    start = next_frame = now
                    index = -1
                index = max(index + 1, round((now - start) * fps))
                mux.frame(f, index, samples)
                self.frames += 1
                next_frame = max(next_frame + 1 / fps, time.monotonic())
                self.stop.wait(max(0, next_frame - time.monotonic()))
        except BaseException as e:
            if not self.stop.is_set():
                log.exception("共享采集失败")
                fail(str(e))
        finally:
            self.stop.set()
            for resource, method in [(capture, "stop"), (mux, "close")]:
                if resource:
                    try:
                        getattr(resource, method)()
                    except Exception:
                        log.exception("释放音视频资源失败")
            if audio:
                audio.join(timeout=1)
