"""纯合成媒体测试，不打开真实设备。"""

import io
import threading
import time
from collections import deque
from types import SimpleNamespace

import av
import numpy as np
import pytest

from src.core.media import Mixer, Mux, Player, Share, Voice
from src.core.media.runtime import BLOCK, SAMPLE_RATE, SLICE, option, settings


def test_audio_only_webm():
    """验证纯声音不发送视频轨，传输标志仍能通过原中转协议。"""
    from src.core.media.video import AudioMux
    from src.services.protocol import valid

    packets = []
    mux = AudioMux(packets.append)
    for _ in range(12):
        mux.frame(tone())
    mux.close()
    assert packets[0].startswith(bytes([1, 1]))
    assert b"SidebyAudioOnly" in packets[0][:1026]
    assert all(valid(p) for p in packets)
    with av.open(io.BytesIO(b"".join(p[2:] for p in packets))) as demux:
        assert not demux.streams.video
        assert len(demux.streams.audio) == 1
        assert max(np.max(abs(frame.to_ndarray())) for frame in demux.decode()) > 0.1


def tone():
    signal = np.sin(np.arange(BLOCK) * 2 * np.pi * 440 / SAMPLE_RATE).astype("float32") * 0.4
    return np.column_stack((signal, signal))


@pytest.mark.parametrize("sound", [True, False])
def test_webm(sound):
    packets = []
    mux = Mux(320, 180, 60, 700, sound, packets.append)
    samples = deque(tone() for _ in range(15))
    for i in range(30):
        a = np.zeros((180, 320, 4), np.uint8)
        a[:, i : i + 25, 2] = 255
        mux.frame(av.VideoFrame.from_ndarray(a, format="bgra"), i, samples)
    mux.close()
    assert packets[0][:2] == bytes([1, int(sound)])
    assert all(b[:2] == bytes([0, int(sound)]) for b in packets[1:])
    audio, errors = [], []
    player = Player(audio.append, errors.append)
    player.feed(b"".join(b[2:] for b in packets))
    player.feed(b"")
    player.thread.join(5)
    assert not player.thread.is_alive()
    assert not errors
    assert player.frames == 30
    assert player.image.shape == (180, 320, 3)
    assert player.image[60, 34, 0] > 150
    assert bool(audio) == sound
    if sound:
        assert np.max(np.abs(np.concatenate(audio))) > 0.1


def test_voice(monkeypatch):
    mixer = Mixer(pytest.fail)
    monkeypatch.setattr(mixer, "run", lambda: None)
    voice = Voice()
    name = "小明".encode()
    pkt = next(voice.packets(tone()))
    assert pkt[:2] == bytes([2, 1])
    mixer.voice(bytes([2, len(name)]) + name + pkt[1:])
    assert len(mixer.tracks["小明"]) == 4
    assert np.max(abs(mixer.mix())) > 0.05
    for b in (b"", b"\x02\xff", b"\x02\x01A"):
        with pytest.raises(ValueError):
            mixer.voice(b)


def test_mix(monkeypatch):
    m = Mixer(pytest.fail)
    monkeypatch.setattr(m, "run", lambda: None)
    samples = np.ones((SLICE * 3, 2), np.float32)
    m.add(None, samples[:100] * 0.25)
    m.add(None, samples[100:] * 0.25)
    m.add("甲", samples)
    m.volumes["甲"] = 0.5
    assert np.allclose(m.mix(), 0.75)
    m.mute = True
    assert np.allclose(m.mix(), 0.25)
    m.mute = False
    m.volumes["甲"] = 1.0
    assert np.allclose(m.mix(), 1.0)
    assert np.allclose(m.mix(), 0.0)


def test_stop_without_input():
    player = Player(pytest.fail, pytest.fail)
    player.close()
    player.thread.join(2)
    assert not player.thread.is_alive()


def test_share_synthetic(monkeypatch):
    import windows_capture

    stopped = threading.Event()

    class Capture:
        def __init__(self, **kwargs):
            assert kwargs == {"window_hwnd": 7, "draw_border": False}

        def event(self, handler):
            setattr(self, handler.__name__, handler)
            return handler

        def start_free_threaded(self):
            self.on_frame_arrived(
                SimpleNamespace(frame_buffer=np.zeros((180, 320, 4), np.uint8)), self
            )
            return self

        def stop(self):
            stopped.set()

    from src.core.media import desktop

    monkeypatch.setattr(
        desktop, "layout", lambda handles: ((0, 0, 320, 180), ((0, (0, 0, 320, 180)),))
    )
    monkeypatch.setattr(windows_capture, "WindowsCapture", Capture)
    packets, errors = [], []
    share = Share({"window_hwnd": 7}, 180, 60, 500, False, packets.append, errors.append)
    assert share.thread.ident is None
    share.start()
    try:
        deadline = time.monotonic() + 3
        while not packets and time.monotonic() < deadline:
            time.sleep(0.01)
        assert packets
        assert share.captures == 1
        assert share.preview.shape == (180, 320, 3)
    finally:
        share.stop.set()
        share.thread.join(3)
    assert not errors
    assert stopped.is_set()


def test_option_bounds(monkeypatch):
    for value in (True, -1, "30", None, 1000):
        monkeypatch.setitem(settings, "fps", value)
        assert option("fps", 30, 1, 120) == 30


def test_microphone_gain_meter(monkeypatch):
    from src.core.media import audio, wasapi

    levels, packets = [], []
    gains = iter([0.0, 2.0, 10.0])
    opened = threading.Event()

    def source(stop, mic, hwnds, ready):
        assert mic and hwnds is None
        ready()
        for _ in range(3):
            yield tone()[:, :1]

    monkeypatch.setattr(wasapi, "capture", source)
    audio.record(
        threading.Event(),
        True,
        packets.append,
        pytest.fail,
        levels.append,
        lambda: next(gains),
        ready=opened.set,
    )
    assert opened.is_set()
    assert levels == pytest.approx([0, 0.8, 1.0])
    assert [b[1] for b in packets] == [0, 1, 1]


def test_no_global_fallback(monkeypatch):
    from src.core.media import audio, wasapi

    def wrong(*args):
        pytest.fail("禁止从窗口声音回退到全局")

    monkeypatch.setattr(wasapi, "default_client", wrong)
    errors = []
    audio.record_sources(threading.Event(), [], pytest.fail, errors.append)
    assert errors == ["请选择音频来源窗口"]


def test_application_mix(monkeypatch):
    from src.core.media import audio, wasapi

    ids = []

    def lookup(hwnd, pid):
        pid._obj.value = 10 if hwnd.value in (1, 2) else 20
        return 1

    fake = SimpleNamespace(GetWindowThreadProcessId=lookup)
    load = wasapi.c.WinDLL
    monkeypatch.setattr(wasapi.c, "WinDLL", lambda lib: fake if lib == "user32" else load(lib))

    class Reader:
        def __init__(self, stack, mic, pid):
            ids.append(pid)
            self.level = pid / 100

        def poll(self):
            return None

        def block(self):
            return np.full((BLOCK, 2), self.level, dtype=np.float32)

    monkeypatch.setattr(wasapi, "Reader", Reader)
    stop = threading.Event()
    frames = []

    def output(frame):
        frames.append(frame)
        stop.set()

    audio.record_sources(stop, [1, 2, 3], output, pytest.fail)
    assert ids == [10, 20]
    assert np.allclose(frames[0], 0.3)


def test_wasapi_empty_packet():
    from src.core.media import wasapi

    reader = object.__new__(wasapi.Reader)
    reader.stream = None
    reader.size = BLOCK * 4
    reader.channels = 2
    reader.data = bytearray()

    def empty(stream, data, count, *args):
        count._obj.value = 480  # WASAPI 可保留上一包长度，空包不能再次释放。
        return 0x8890001

    reader.get = empty
    reader.free = pytest.fail
    reader.poll()
    assert not reader.data
    assert not np.any(reader.block())
