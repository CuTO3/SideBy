"""麦克风、系统回环和按成员混音。"""

import ctypes
import logging
import threading
from collections import deque
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from fractions import Fraction

import av
import numpy as np

from .runtime import AUDIO_BUFFER_MS, SAMPLE_RATE, SLICE, SPEECH_THRESHOLD, VOICE_RATE, spawn

log = logging.getLogger(__name__)


@contextmanager
def audio_device():
    """SoundCard 导入只初始化一次 COM，每个读写线程仍需配对初始化。"""
    import soundcard as sc

    ole = ctypes.OleDLL("ole32")
    ole.CoUninitialize.restype = None
    ole.CoInitializeEx(None, 0)
    try:
        yield sc
    finally:
        ole.CoUninitialize()


def audio_frame(samples: np.ndarray, pts: int) -> av.AudioFrame:
    """将交错 PCM 包装为带 48kHz 时间戳的单声道或双声道帧。"""
    layout = "mono" if samples.ndim == 1 else "stereo"
    packed = np.ascontiguousarray(samples.reshape(1, -1), dtype=np.float32)
    f = av.AudioFrame.from_ndarray(packed, format="flt", layout=layout)
    f.sample_rate = SAMPLE_RATE
    f.time_base = Fraction(1, SAMPLE_RATE)
    f.pts = pts
    return f


class Voice:
    """每个 40ms Opus 包前加语音类型和说话指示。"""

    def __init__(self):
        self.codec = av.CodecContext.create("libopus", "w")
        self.codec.layout = "mono"
        self.codec.sample_rate = SAMPLE_RATE
        self.codec.format = "flt"
        self.codec.bit_rate = VOICE_RATE
        self.codec.options = {"frame_duration": "40", "application": "voip"}
        self.pts = 0

    def packets(self, samples: np.ndarray) -> Iterator[bytes]:
        mono = samples.mean(axis=1)
        flag = int(np.max(abs(mono)) > SPEECH_THRESHOLD)
        for p in self.codec.encode(audio_frame(mono, self.pts)):
            yield bytes([2, flag]) + bytes(p)
        self.pts += len(mono)


def record(
    stop: threading.Event,
    mic: bool,
    output: Callable,
    fail: Callable,
    meter=None,
    gain=1.0,
    window_hwnd=None,
    ready=None,
) -> None:
    """采集默认麦克风、系统声音或指定应用声音。增益可传入实时回调。"""
    hwnds = [window_hwnd] if window_hwnd is not None else None
    _record(stop, mic, output, fail, meter, gain, hwnds, ready)


def record_sources(stop: threading.Event, hwnds, output: Callable, fail: Callable) -> None:
    """选中窗口按进程去重，失败时绝不回退到全局声音。"""
    _record(stop, False, output, fail, None, 1.0, list(hwnds or []), None)


def _record(stop, mic, output, fail, meter, gain, hwnds, ready):
    if stop.is_set():
        return
    from .wasapi import capture

    try:
        enc = Voice() if mic else None
        with closing(capture(stop, mic, hwnds, ready)) as stream:
            for samples in stream:
                if stop.is_set():
                    break
                level = gain() if callable(gain) else gain
                scale = min(4.0, max(0.0, float(level)))
                samples = np.clip(samples * scale, -1.0, 1.0)
                if meter:
                    meter(float(np.abs(samples).max()))
                if mic:
                    for packet in enc.packets(samples):
                        output(packet)
                else:
                    output(samples)
    except Exception as exc:
        if not stop.is_set():
            log.exception("音频采集失败")
            fail(str(exc) or "音频设备初始化失败")


class Mixer:
    """每路保留短缓冲，系统声音使用 None 轨道，不受语音静音开关影响。"""

    def __init__(self, fail: Callable):
        self.fail = fail
        self.volumes = {}
        self.decoders = {}
        self.tracks = {}
        self.tail = {}
        self.mute = False
        self.stop = threading.Event()
        self.thread = None
        self.lock = threading.Lock()

    def add(self, name: str | None, pcm: np.ndarray) -> None:
        if self.stop.is_set():
            return
        with self.lock:
            if name not in self.tracks:
                self.tracks[name] = deque(maxlen=AUDIO_BUFFER_MS // 10)
                self.tail.pop(name, None)
            q = self.tracks[name]
            # Opus 首包可能有预跳过采样。保留余量，避免每包丢失不足 10ms 的尾音。
            if name in self.tail:
                pcm = np.concatenate((self.tail.pop(name), pcm))
            end = len(pcm) // SLICE * SLICE
            for i in range(0, end, SLICE):
                q.append(pcm[i : i + SLICE])
            if end < len(pcm):
                self.tail[name] = pcm[end:].copy()
            if self.thread is None:
                self.thread = spawn(self.run)

    def voice(self, b: bytes) -> None:
        if len(b) < 5 or b[0] != 2 or not 1 <= b[1] <= 80 or len(b) <= b[1] + 3:
            raise ValueError("语音包长度错误")
        n = b[1]
        name = b[2 : 2 + n].decode()
        if name not in self.decoders:
            d = self.decoders[name] = av.CodecContext.create("libopus", "r")
            d.layout = "mono"
            d.sample_rate = SAMPLE_RATE
        for f in self.decoders[name].decode(av.Packet(b[n + 3 :])):
            mono = f.to_ndarray().reshape(-1, 1)
            if mono.dtype == np.int16:
                mono = mono.astype("float32") / 32768
            self.add(name, np.repeat(mono, 2, axis=1))

    def mix(self) -> np.ndarray:
        """每次混合 10ms，输出限幅以防止多人说话产生溢出。"""
        out = np.zeros((SLICE, 2), np.float32)
        for key, q in list(self.tracks.items()):
            if q:
                pcm = q.popleft()
                if key is None or not self.mute:
                    out += pcm * self.volumes.get(key, 1.0)
        return np.clip(out, -1, 1)

    def run(self):
        try:
            with audio_device() as sc:
                self._play(sc)
        except Exception as e:
            if not self.stop.is_set():
                log.exception("音频输出失败")
                self.fail(str(e))

    def _play(self, sc):
        with sc.default_speaker().player(
            samplerate=SAMPLE_RATE, channels=2, blocksize=SLICE * 2
        ) as dest:
            while not self.stop.is_set():
                dest.play(self.mix())
