"""只读窗口几何和层级，不抓取真实桌面像素。"""

import ctypes as c
from ctypes import wintypes as w

user = c.WinDLL("user32")
dwm = c.WinDLL("dwmapi")
user.MonitorFromWindow.restype = w.HMONITOR
ENUM = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
EXTENDED_FRAME_BOUNDS = 9
NEAREST = 2


class MonitorInfo(c.Structure):
    _fields_ = [("size", w.DWORD), ("screen", w.RECT), ("work", w.RECT), ("flags", w.DWORD)]


def bounds(r):
    return r.left, r.top, r.right, r.bottom


def layout(handles: list[int]):
    """仅合并所选窗口所在显示器范围，按从底到顶的顺序绘制。"""
    monitors = []
    visible = {}
    for index, handle in enumerate(handles):
        hwnd = w.HWND(handle)
        monitor = user.MonitorFromWindow(hwnd, NEAREST)
        info = MonitorInfo(c.sizeof(MonitorInfo))
        if not monitor or not user.GetMonitorInfoW(w.HMONITOR(monitor), c.byref(info)):
            raise OSError("无法定位窗口所在屏幕")
        monitors.append(bounds(info.screen))
        if user.IsIconic(hwnd) or not user.IsWindowVisible(hwnd):
            continue
        rect = w.RECT()
        hr = dwm.DwmGetWindowAttribute(hwnd, EXTENDED_FRAME_BOUNDS, c.byref(rect), c.sizeof(rect))
        if hr and not user.GetWindowRect(hwnd, c.byref(rect)):
            continue
        visible[handle] = index, bounds(rect)
    layers = []

    @ENUM
    def visit(handle, _):
        if handle in visible:
            layers.append(visible[handle])
        return len(layers) < len(visible)

    if len(visible) > 1:
        user.EnumWindows(visit, 0)
    else:
        layers.extend(visible.values())
    l, t, r, b = zip(*monitors, strict=True)
    return (min(l), min(t), max(r), max(b)), tuple(reversed(layers))
