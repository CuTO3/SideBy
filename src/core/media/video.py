"""WebM 直播流读写。"""

import logging
import queue
from collections import deque
from collections.abc import Callable
from fractions import Fraction

import av
import numpy as np

from .audio import audio_frame
from .runtime import (
    BLOCK,
    CLUSTER_MS,
    ENCODER_THREADS,
    SAMPLE_RATE,
    SYSTEM_RATE,
    VIDEO_BUFFER_CHUNKS,
    spawn,
)

log = logging.getLogger(__name__)


class Mux:
    """将 VP8 视频和可选的 Opus 系统声音封装为连续 WebM 流。"""

    def __init__(self, w: int, h: int, fps: int, kbps: int, sound: bool, output: Callable):
        self.output, self.sound, self.first = output, sound, True
        self.buf = bytearray()
        self.container = av.open(
            self,
            "w",
            format="webm",
            options={"live": "1", "cluster_time_limit": str(CLUSTER_MS), "flush_packets": "1"},
        )
        v = self.v = self.container.add_stream("libvpx", rate=fps)
        v.codec_context.width, v.codec_context.height, v.codec_context.pix_fmt = w, h, "yuv420p"
        v.codec_context.bit_rate = kbps * 1000
        v.codec_context.thread_count = ENCODER_THREADS
        v.codec_context.gop_size = fps * 2
        v.codec_context.options = {"deadline": "realtime", "cpu-used": "8", "lag-in-frames": "0"}
        if sound:
            self.a = self.container.add_stream("libopus", rate=SAMPLE_RATE)
            self.a.codec_context.layout = "stereo"
            self.a.codec_context.bit_rate = SYSTEM_RATE
        self.samples = 0
        self.fps = fps

    def write(self, b):
        self.buf.extend(b)
        return len(b)

    def flush(self):
        if self.buf:
            self.output(bytes([int(self.first), int(self.sound)]) + self.buf)
            self.buf.clear()
            self.first = False

    def frame(self, f: av.VideoFrame, index: int, samples: deque) -> None:
        if self.sound:
            while self.samples < round((index + 1) * SAMPLE_RATE / self.fps):
                pcm = samples.popleft() if samples else np.zeros((BLOCK, 2), np.float32)
                for pkt in self.a.encode(audio_frame(pcm, self.samples)):
                    self.container.mux(pkt)
                self.samples += BLOCK
        f = f.reformat(self.v.codec_context.width, self.v.codec_context.height, format="yuv420p")
        f.pts = index
        f.time_base = Fraction(1, self.fps)
        for pkt in self.v.encode(f):
            self.container.mux(pkt)
        self.flush()

    def close(self):
        if self.sound:
            for pkt in self.a.encode(None):
                self.container.mux(pkt)
        for pkt in self.v.encode(None):
            self.container.mux(pkt)
        self.container.close()
        self.flush()


class Player:
    """每次 WebM 重置时重建，读取线程阻塞在队列而不会阻塞界面。"""

    def __init__(self, play, fail):
        self.play, self.fail = play, fail
        self.q = queue.Queue(VIDEO_BUFFER_CHUNKS)
        self.pending = b""
        self.image = None
        self.closed = False
        self.eof = False
        self.frames = self.total = 0
        self.thread = spawn(self.decode)

    def read(self, n):
        if self.closed or self.eof:
            return b""
        if not self.pending:
            self.pending = self.q.get()
            self.eof = not self.pending
        result, self.pending = self.pending[:n], self.pending[n:]
        return result

    def close(self):
        self.closed = True
        try:
            self.q.put_nowait(b"")
        except queue.Full:
            # 队列非空时解码线程不会阻塞，下次读取即返回 EOF。
            log.debug("缓冲区已满，读取线程将自行结束")

    def feed(self, b: bytes) -> None:
        if self.closed:
            return
        self.total += len(b)
        self.q.put_nowait(b)

    def decode(self):
        try:
            with av.open(
                self,
                format="webm",
                options={"analyzeduration": "1", "probesize": "2048"},
                buffer_size=2097152,
            ) as c:
                resample = av.AudioResampler(format="fltp", layout="stereo", rate=SAMPLE_RATE)
                for f in c.decode():
                    if self.closed:
                        break
                    if isinstance(f, av.VideoFrame):
                        self.image = f.to_ndarray(format="rgb24")
                        self.frames += 1
                    else:
                        for part in resample.resample(f):
                            self.play(part.to_ndarray().T.copy())
        except Exception as e:
            if not self.closed:
                log.exception("媒体流解码失败")
                self.fail(str(e))
