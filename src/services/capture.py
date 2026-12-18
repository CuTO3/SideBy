"""Windows 来源选择器。只在线程池中调用，不依赖 GUI 对象。"""

from __future__ import annotations

import base64
import ctypes as c
import logging
import os
import threading
from ctypes import wintypes as w
from dataclasses import dataclass

log = logging.getLogger(__name__)
_WINDOW = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
_MONITOR = c.WINFUNCTYPE(w.BOOL, w.HMONITOR, w.HDC, c.POINTER(w.RECT), w.LPARAM)
_USER = c.WinDLL("user32")
_GDI = c.WinDLL("gdi32")
_DWM = c.WinDLL("dwmapi")
# GDI 对象是指针大小，不能使用 ctypes 默认的 32 位整数返回值。
_USER.GetDC.restype = w.HDC
_GDI.CreateCompatibleDC.restype = w.HDC
_GDI.CreateDIBSection.restype = w.HBITMAP
_GDI.SelectObject.restype = w.HGDIOBJ
_MAX_PIXELS = 3840 * 2160 * 2
_THUMB_WIDTH = 360
_THUMB_HEIGHT = 202
_DWMWA_CLOAKED = 14
_PW_RENDERFULLCONTENT = 2
_SRCCOPY = 0x00CC0020
_BI_RGB = 0


@dataclass(frozen=True)
class _Item:
    kind: str
    index: int
    title: str
    identity: tuple
    rect: tuple[int, int, int, int]

    @property
    def key(self) -> str:
        return f"{self.kind}:{self.index}"


def _windows() -> list[_Item]:
    result = []
    own_pid = os.getpid()

    @_WINDOW
    def visit(handle, _):
        hwnd = w.HWND(handle)
        pid = w.DWORD()
        thread = _USER.GetWindowThreadProcessId(hwnd, c.byref(pid))
        if (
            not thread
            or pid.value == own_pid
            or not _USER.IsWindowVisible(hwnd)
            or _USER.IsIconic(hwnd)
        ):
            return True
        hidden = w.DWORD()
        _DWM.DwmGetWindowAttribute(hwnd, _DWMWA_CLOAKED, c.byref(hidden), c.sizeof(hidden))
        if hidden.value:
            return True
        title = c.create_unicode_buffer(512)
        name = c.create_unicode_buffer(256)
        rect = w.RECT()
        if not _USER.GetWindowTextW(hwnd, title, len(title)) or not _USER.GetClassNameW(
            hwnd, name, len(name)
        ):
            return True
        if name.value in {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}:
            return True
        if not _USER.GetWindowRect(hwnd, c.byref(rect)):
            return True
        bounds = (rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top)
        if min(bounds[2:]) > 0:
            result.append(
                _Item("window", handle, title.value, (pid.value, thread, name.value), bounds)
            )
        return True

    if not _USER.EnumWindows(visit, 0):
        raise OSError("无法读取窗口列表")
    return result


def _screens() -> list[_Item]:
    result = []

    @_MONITOR
    def visit(handle, dc, ptr, _):
        rect = ptr.contents
        bounds = (rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top)
        # WindowsCapture 使用 EnumDisplayMonitors 的一基枚举序号，不能按坐标排序。
        index = len(result) + 1
        title = f"屏幕 {index}  ·  {bounds[2]} × {bounds[3]}"
        result.append(_Item("screen", index, title, (handle, bounds), bounds))
        return True

    if not _USER.EnumDisplayMonitors(None, None, visit, 0):
        raise OSError("无法读取显示器列表")
    return result


def _enumerate(kind: str) -> list[_Item]:
    if kind == "window":
        return _windows()
    if kind == "screen":
        return _screens()
    raise ValueError("请选择窗口或屏幕")


def _thumbnail(item: _Item) -> str:
    """窗口只用 PrintWindow，禁止退回桌面裁剪，以免把遮挡它的其他窗口带入缩略图。"""
    import cv2
    import numpy as np

    x, y, width, height = item.rect
    if width * height > _MAX_PIXELS or min(width, height) <= 0:
        return ""
    hwnd = w.HWND(item.index)
    if item.kind == "window" and _USER.IsHungAppWindow(hwnd):
        return ""
    screen = w.HDC(_USER.GetDC(None))
    if not screen:
        return ""
    dc = w.HDC()
    bitmap = w.HBITMAP()
    old = w.HGDIOBJ()
    try:
        dc = w.HDC(_GDI.CreateCompatibleDC(screen))
        if not dc:
            return ""
        # 顶向下 32 位 BGRA DIB 的 BITMAPINFOHEADER。
        header = (w.DWORD * 10)(40, width, -height, (32 << 16) | 1, _BI_RGB)
        bits = c.c_void_p()
        bitmap = w.HBITMAP(_GDI.CreateDIBSection(dc, c.byref(header), 0, c.byref(bits), None, 0))
        if not bitmap or not bits:
            return ""
        old = w.HGDIOBJ(_GDI.SelectObject(dc, bitmap))
        if not old:
            return ""
        if item.kind == "window":
            if not _USER.PrintWindow(hwnd, dc, _PW_RENDERFULLCONTENT):
                return ""
        elif not _GDI.BitBlt(dc, 0, 0, width, height, screen, x, y, _SRCCOPY):
            return ""
        _GDI.GdiFlush()
        pixels = (c.c_ubyte * (width * height * 4)).from_address(bits.value)
        frame = np.ctypeslib.as_array(pixels).reshape(height, width, 4)
        scale = min(_THUMB_WIDTH / width, _THUMB_HEIGHT / height, 1)
        image = cv2.resize(
            frame,
            (max(1, int(width * scale)), max(1, int(height * scale))),
            interpolation=cv2.INTER_AREA,
        )
        if not image[:, :, :3].any():
            return ""
        ok, data = cv2.imencode(".jpg", image[:, :, :3], [cv2.IMWRITE_JPEG_QUALITY, 78])
        return "data:image/jpeg;base64," + base64.b64encode(data).decode("ascii") if ok else ""
    finally:
        if old:
            _GDI.SelectObject(dc, old)
        if bitmap:
            _GDI.DeleteObject(bitmap)
        if dc:
            _GDI.DeleteDC(dc)
        _USER.ReleaseDC(None, screen)


class Sources:
    """只允许选择最近一次快速枚举过的来源。缩略图刷新不能替换用户已看到的来源身份。"""

    def __init__(self):
        self._lock = threading.Lock()
        self._items: dict[str, _Item] = {}

    def list(self, kind: str, thumb: bool = False) -> list[list[str]]:
        current = _enumerate(kind)
        with self._lock:
            if not thumb or not any(x.kind == kind for x in self._items.values()):
                self._items = {k: v for k, v in self._items.items() if v.kind != kind}
                self._items.update({v.key: v for v in current})
            known = self._items.copy()
        rows = []
        for item in current:
            original = known.get(item.key)
            if not original or original.identity != item.identity:
                continue
            data = ""
            if thumb:
                try:
                    data = _thumbnail(item)
                except Exception:
                    log.warning("读取单个缩略图失败", exc_info=True)
            rows.append([item.key, item.title, data])
        return rows

    def resolve(self, source_id: str | list[str]) -> dict[str, int] | list[dict[str, int]]:
        """同一快照复核全部来源。禁止混入屏幕、重复窗口或已被复用的句柄。"""
        keys = source_id if isinstance(source_id, list) else [source_id]
        if (
            not 1 <= len(keys) <= 4
            or not all(isinstance(k, str) for k in keys)
            or len(set(keys)) != len(keys)
        ):
            raise ValueError("请选择 1 至 4 个不同窗口或一个屏幕")
        with self._lock:
            selected = [self._items.get(k) for k in keys]
        if any(x is None for x in selected):
            raise ValueError("画面来源已变更或关闭，请重新选择")
        kind = selected[0].kind
        if len(keys) > 1 and any(x.kind != "window" for x in selected):
            raise ValueError("多选只支持应用窗口")
        current = {x.key: x for x in _enumerate(kind)}
        if any(x.key not in current or x.identity != current[x.key].identity for x in selected):
            raise ValueError("画面来源已变更或关闭，请重新选择")
        key = "window_hwnd" if kind == "window" else "monitor_index"
        result = [{key: x.index} for x in selected]
        return result[0] if len(result) == 1 else result
