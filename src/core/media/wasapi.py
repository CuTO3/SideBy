"""原生 WASAPI 共享模式采集。仅通过显式进程激活捕获应用声音。"""

import ctypes as c
import sys
import threading
import uuid
from contextlib import ExitStack, contextmanager

import numpy as np

from .runtime import BLOCK, SAMPLE_RATE

P, U, HR = c.c_void_p, c.c_uint32, c.c_int32
PTR = c.POINTER
GUID = c.c_ubyte * 16
WIN = c.WINFUNCTYPE
SILENT = 2
LOOPBACK = 0x20000
AUTOCONVERT = 0x80000000
SHARED = 0
CLSCTX_ALL = 23
MIN_PROCESS_BUILD = 20348
FORMAT_PCM = 1


def guid(text):
    return GUID.from_buffer_copy(uuid.UUID(text).bytes_le)


AUDIO = guid("1CB9AD4C-DBFA-4c32-B178-C2F568A703B2")
CAPTURE = guid("C8ADBD64-E71E-48a0-A4DE-185C395CD317")
DEVICES = guid("BCDE0395-E52F-467C-8E3D-C4579291692E")
ENUMERATOR = guid("A95664D2-9614-4F35-A746-DE8DB63617E6")
INTERFACES = {
    uuid.UUID(s).bytes_le
    for s in [
        "00000000-0000-0000-C000-000000000046",  # IUnknown
        "41D949AB-9862-444A-80F6-C261334DA5EB",  # IActivateAudioInterfaceCompletionHandler
        "94ea2b94-e9cc-49e0-c0ff-ee64ca8f5b90",  # IAgileObject
    ]
}


class Blob(c.Structure):
    _fields_ = [("vt", c.c_uint16), ("reserved", c.c_uint16 * 3), ("size", U), ("data", P)]


class Wave(c.Structure):
    _pack_ = 1
    _fields_ = [
        ("tag", c.c_uint16),
        ("channels", c.c_uint16),
        ("rate", U),
        ("bytes", U),
        ("align", c.c_uint16),
        ("bits", c.c_uint16),
        ("extra", c.c_uint16),
    ]


def check(status: int) -> None:
    if status < 0:
        code = status & 0xFFFFFFFF
        if code == 0x80070005:
            raise PermissionError("请在 Windows 隐私设置中允许桌面应用使用麦克风")
        raise OSError(f"Windows 音频设备错误 0x{code:08X}")


def method(ptr, index, *args):
    """按 Windows SDK COM 接口虚表调用，返回 HRESULT。"""
    addr = c.cast(ptr, PTR(PTR(P)))[0][index]
    return WIN(HR, P, *args)(addr)


def release(ptr):
    if ptr:
        method(ptr, 2)(ptr)


@contextmanager
def apartment():
    ole = c.WinDLL("ole32")
    ole.CoUninitialize.restype = None
    status = ole.CoInitializeEx(None, 0)
    # Qt 主线程可能已初始化 STA，沿用原有单元，不替调用者释放 COM。
    if status & 0xFFFFFFFF == 0x80010106:
        yield
        return
    check(status)
    try:
        yield
    finally:
        ole.CoUninitialize()


def process_ids(hwnds) -> list[int]:
    user = c.WinDLL("user32")
    result = []
    for hwnd in hwnds:
        pid = U()
        if (
            not hwnd
            or not user.GetWindowThreadProcessId(P(int(hwnd)), c.byref(pid))
            or not pid.value
        ):
            raise ValueError("选择的音频窗口已关闭，请重新选择")
        if pid.value not in result:
            result.append(pid.value)
    if not result:
        raise ValueError("请选择音频来源窗口")
    return result


def default_client(mic: bool):
    """取得系统默认输入或输出端点，无需假定驱动混合格式。"""
    enum, dev, client = P(), P(), P()
    with ExitStack() as resources:
        check(
            c.WinDLL("ole32").CoCreateInstance(
                c.byref(DEVICES), None, CLSCTX_ALL, c.byref(ENUMERATOR), c.byref(enum)
            )
        )
        resources.callback(release, enum)
        check(method(enum, 4, U, U, PTR(P))(enum, int(mic), 0, c.byref(dev)))
        resources.callback(release, dev)
        check(
            method(dev, 3, P, U, P, PTR(P))(dev, c.byref(AUDIO), CLSCTX_ALL, None, c.byref(client))
        )
        return client


# 原生异步操作可能在超时之后回调，引用计数归零前保留 Python 对象。
_pending = {}


@WIN(U, P)
def addref(this):
    obj = _pending[this]
    obj.refs += 1
    return obj.refs


@WIN(U, P)
def drop(this):
    obj = _pending[this]
    obj.refs -= 1
    if not obj.refs:
        del _pending[this]
    return obj.refs


@WIN(HR, P, P, PTR(P))
def query(this, iid, out):
    if c.string_at(iid, 16) in INTERFACES:
        out[0] = this
        addref(this)
        return 0
    out[0] = None
    return -2147467262


@WIN(HR, P, P)
def complete(this, operation):
    _pending[this].done.set()
    return 0


_vtable = (P * 4)(*[c.cast(f, P) for f in (query, addref, drop, complete)])


class Activation:
    """Windows 进程树激活请求，回调只唤醒音频线程。"""

    def __init__(self, pid):
        self.refs = 1
        self.done = threading.Event()
        self.params = (U * 3)(1, pid, 0)
        self.blob = Blob(vt=65, size=c.sizeof(self.params), data=c.cast(self.params, P))
        self.table = c.cast(_vtable, P)
        self.addr = c.addressof(self.table)

    def open(self):
        if sys.getwindowsversion().build < MIN_PROCESS_BUILD:
            raise RuntimeError("应用声音要求 Windows 内部版本 20348 或更高")
        api = c.WinDLL("Mmdevapi").ActivateAudioInterfaceAsync
        api.argtypes = [c.c_wchar_p, P, P, P, PTR(P)]
        op, client, status = P(), P(), HR()
        _pending[self.addr] = self
        try:
            check(
                api(
                    r"VAD\Process_Loopback",
                    c.byref(AUDIO),
                    c.byref(self.blob),
                    self.addr,
                    c.byref(op),
                )
            )
            if not self.done.wait(5):
                raise TimeoutError("应用声音初始化超时")
            check(method(op, 3, PTR(HR), PTR(P))(op, c.byref(status), c.byref(client)))
            check(status.value)
            if not client:
                raise RuntimeError("应用没有可用音频接口")
            return client
        finally:
            release(op)
            drop(self.addr)


class Reader:
    """固定输出 48kHz 双声道，设备时钟有偏差时限制缓冲深度。"""

    def __init__(self, resources: ExitStack, mic: bool, pid: int | None):
        client = Activation(pid).open() if pid is not None else default_client(mic)
        resources.callback(release, client)
        channels = 1 if mic else 2
        align = channels * 2
        fmt = Wave(FORMAT_PCM, channels, SAMPLE_RATE, SAMPLE_RATE * align, align, 16, 0)
        flags = AUTOCONVERT if mic else AUTOCONVERT | LOOPBACK
        self.channels = channels
        self.data = bytearray()
        self.size = BLOCK * align
        init = method(client, 3, U, U, c.c_int64, c.c_int64, P, P)
        check(init(client, SHARED, flags, 1000000, 0, c.byref(fmt), None))
        stream = self.stream = P()
        check(method(client, 14, P, PTR(P))(client, c.byref(CAPTURE), c.byref(stream)))
        resources.callback(release, stream)
        self.get = method(stream, 3, PTR(P), PTR(U), PTR(U), P, P)
        self.free = method(stream, 4, U)
        check(method(client, 10)(client))
        resources.callback(method(client, 11), client)

    def poll(self):
        data, count, flags = P(), U(), U()
        for _ in range(24):
            hr = self.get(self.stream, c.byref(data), c.byref(count), c.byref(flags), None, None)
            check(hr)
            if hr != 0 or not count.value:
                break
            try:
                n = count.value * self.channels * 2
                self.data.extend(
                    bytes(n) if flags.value & SILENT or not data else c.string_at(data, n)
                )
            finally:
                check(self.free(self.stream, count))
        if len(self.data) > self.size * 3:
            del self.data[: -self.size * 2]

    def block(self):
        chunk = self.data[: self.size]
        del self.data[: self.size]
        chunk.extend(bytes(self.size - len(chunk)))
        return (
            np.frombuffer(chunk, dtype="<i2").reshape(-1, self.channels).astype(np.float32) / 32768
        )


def capture(stop, mic, hwnds, ready):
    """多进程各自采集，按共同节拍混音，未选中的应用不会进入音频流。"""
    with apartment(), ExitStack() as stack:
        pids = process_ids(hwnds) if hwnds is not None else [None]
        streams = [Reader(stack, mic, pid) for pid in pids]
        if stop.is_set():
            return
        if ready:
            ready()
        import time

        interval = BLOCK / SAMPLE_RATE
        deadline = time.monotonic() + interval
        while not stop.wait(0.005):
            for stream in streams:
                stream.poll()
            now = time.monotonic()
            if now >= deadline:
                deadline = max(deadline + interval, now)
                yield np.clip(sum(stream.block() for stream in streams), -1, 1)
