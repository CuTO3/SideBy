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
