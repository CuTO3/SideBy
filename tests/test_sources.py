"""不访问真实屏幕的来源选择回归测试。"""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from src.services import capture


def item(kind="window", index=5, identity=(100, 50, "Editor"), title="笔记"):
    return capture._Item(kind, index, title, identity, (0, 0, 16, 16))


def test_identity(monkeypatch):
    rows = [item(), item(index=6)]
    monkeypatch.setattr(capture, "_windows", lambda: rows)
    thumbnail = Mock(return_value="data:image/jpeg;base64,AA==")
    monkeypatch.setattr(capture, "_thumbnail", thumbnail)
    api = capture.Sources()
    with pytest.raises(ValueError):
        api.resolve("window:5")
    assert api.list("window") == [["window:5", "笔记", ""], ["window:6", "笔记", ""]]
    thumbnail.assert_not_called()
    rows[:] = [item(title="已编辑"), item(index=6, identity=(222, 333, "Other"))]
    assert [r[0] for r in api.list("window", True)] == ["window:5"]
    thumbnail.assert_called_once_with(rows[0])
    assert api.resolve("window:5") == {"window_hwnd": 5}
    with pytest.raises(ValueError):
        api.resolve("window:6")
    rows.clear()
    with pytest.raises(ValueError):
        api.resolve("window:5")


def test_monitors(monkeypatch):
    rows = [item("screen", 1, (501,)), item("screen", 2, (502,))]
    monkeypatch.setattr(capture, "_screens", lambda: rows)
    api = capture.Sources()
    assert [r[0] for r in api.list("screen")] == ["screen:1", "screen:2"]
    assert api.resolve("screen:2") == {"monitor_index": 2}
    rows[1] = item("screen", 2, (503,))
    with pytest.raises(ValueError):
        api.resolve("screen:2")
    with pytest.raises(ValueError):
        api.list("desktop")


def test_no_desktop_fallback(monkeypatch):
    """模拟窗口不支持 PrintWindow 的情况，不允许从桌面复制相同区域。"""
    user = SimpleNamespace(
        IsHungAppWindow=lambda _: False,
        GetDC=lambda _: 1,
        PrintWindow=Mock(return_value=False),
        ReleaseDC=Mock(),
    )

    def dib(dc, header, mode, bits, file, offset):
        bits._obj.value = 123
        return 2

    gdi = SimpleNamespace(
        CreateCompatibleDC=lambda _: 3,
        CreateDIBSection=dib,
        SelectObject=Mock(return_value=4),
        DeleteObject=Mock(),
        DeleteDC=Mock(),
        BitBlt=Mock(),
    )
    monkeypatch.setattr(capture, "_USER", user)
    monkeypatch.setattr(capture, "_GDI", gdi)
    assert capture._thumbnail(item()) == ""
    user.PrintWindow.assert_called_once()
    gdi.BitBlt.assert_not_called()
    gdi.DeleteObject.assert_called_once()
    gdi.DeleteDC.assert_called_once()
    user.ReleaseDC.assert_called_once()


def test_own_process(monkeypatch):
    def get_pid(handle, out):
        out._obj.value = capture.os.getpid()
        return 50

    user = SimpleNamespace(
        EnumWindows=lambda visit, _: visit(123, 0), GetWindowThreadProcessId=get_pid
    )
    monkeypatch.setattr(capture, "_USER", user)
    assert capture.Sources().list("window") == []


def test_multiple_order_and_authority(monkeypatch):
    rows = [item(index=i) for i in range(1, 6)]
    monkeypatch.setattr(capture, "_windows", lambda: rows)
    monkeypatch.setattr(capture, "_screens", lambda: [item("screen", 1)])
    api = capture.Sources()
    api.list("window")
    api.list("screen")
    assert api.resolve(["window:4", "window:2"]) == [{"window_hwnd": 4}, {"window_hwnd": 2}]
    for ids in [[], ["window:1"] * 2, ["window:1", "screen:1"], [x.key for x in rows]]:
        with pytest.raises(ValueError):
            api.resolve(ids)
    rows.pop(1)
    with pytest.raises(ValueError):
        api.resolve(["window:1", "window:2"])


def test_composition_and_interpolation():
    import numpy as np

    from src.core.media.composite import Smooth, compose

    images = [np.full((90, 160, 4), value, np.uint8) for value in [10, 20, 30, 40]]
    for image in images:
        image[:, :, 3] = 255
    layout = ((-320, 0, 0, 180), ((0, (-340, 0, -180, 90)), (1, (-220, 40, -60, 130))))
    result = compose(images[:2], 180, layout)
    assert result.shape == (180, 320, 4)
    assert result[0, 0, 0] == 10
    assert result[50, 120, 0] == 20
    assert result[150, 120, 0] == 0
    assert not compose(images[:1], 180, (layout[0], ())).any()
    images[1][:] = [0, 0, 0, 0]
    assert compose(images, 180, layout)[50, 120, 0] == 10
    images[1][:] = [0, 0, 120, 128]
    assert compose(images, 180, layout)[50, 120, :3].tolist() == [5, 5, 125]
    images[1][:] = [20, 20, 20, 255]
    smooth = Smooth()
    assert smooth.apply(images[0], 0, 60) is images[0]
    assert smooth.apply(images[1], 1 / 30, 60)[0, 0, 0] == 15
    assert smooth.apply(images[1], 0.05, 60) is images[1]
    assert smooth.apply(result, 0.1, 60) is result


def test_switch_preserves_paused_state(monkeypatch):
    import time

    import numpy as np
    import windows_capture

    from src.core.media import Share

    opened = []

    class Fake:
        def __init__(self, window_hwnd, draw_border):
            self.hwnd = window_hwnd

        def event(self, callback):
            setattr(self, callback.__name__, callback)
            return callback

        def start_free_threaded(self):
            opened.append(self.hwnd)
            self.on_frame_arrived(
                SimpleNamespace(frame_buffer=np.full((90, 160, 4), self.hwnd, np.uint8)), self
            )
            return self

        def stop(self):
            self.on_closed()

    def wait():
        deadline = time.monotonic() + 2
        while share.preview is None and time.monotonic() < deadline:
            time.sleep(0.01)
        assert share.preview is not None

    from src.core.media import desktop

    monkeypatch.setattr(
        desktop, "layout", lambda handles: ((0, 0, 160, 90), ((0, (0, 0, 160, 90)),))
    )
    monkeypatch.setattr(windows_capture, "WindowsCapture", Fake)
    inputs = [{"window_hwnd": i} for i in (1, 2)]
    packets, errors = [], []
    share = Share(inputs, 180, 60, 700, False, packets.append, errors.append)
    share.encoding = False
    share.start()
    try:
        wait()
        share.switch(inputs, False)
        share.switch(inputs[1], False)
        wait()
        assert share.preview.shape == (90, 160, 3)
        assert opened == [1, 2, 2]
        assert not share.encoding and not packets
        with pytest.raises(ValueError):
            share.switch(inputs, [0])
    finally:
        share.stop.set()
        share.thread.join(3)
    assert not errors
