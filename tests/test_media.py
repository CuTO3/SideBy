"""纯合成媒体测试，不打开真实设备。"""

import threading
import time
from collections import deque
from types import SimpleNamespace

import av
import numpy as np
import pytest

from src.core.media import Mixer, Mux, Player, Share, Voice
from src.core.media.runtime import BLOCK, SAMPLE_RATE, SLICE, option, settings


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
            assert kwargs == {"window_hwnd": 7}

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
