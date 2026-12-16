"""配置、TLS 固定证书校验和异步传输。"""

import asyncio as aio
import base64
import hashlib
import logging
import re
import ssl
import threading
import time
import tomllib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .protocol import MAX_FRAME, ProtocolError, read, valid, write

__all__ = ["Link", "connect", "read", "write"]
log = logging.getLogger(__name__)
CONFIG_PATH = Path(__file__).resolve().parents[2] / "var/config/src/services/link.toml"


@dataclass(frozen=True)
class Settings:
    connect_seconds: int = 10
    heartbeat_seconds: int = 4
    timeout_seconds: int = 18
    retries: int = 8
    max_backoff_seconds: int = 7
    max_queued_messages: int = 48
    audio_backlog_bytes: int = 160000
    video_backlog_bytes: int = 500000
    resume_backlog_bytes: int = 65000

    @classmethod
    def load(cls, path: Path = CONFIG_PATH):
        """损坏的配置回退到可用的内置参数。"""
        try:
            cfg = cls(**tomllib.loads(path.read_text(encoding="utf-8-sig")))
            if not all(type(x) is int and x > 0 for x in vars(cfg).values()):
                raise ValueError
            if not (
                cfg.heartbeat_seconds < cfg.timeout_seconds <= 120
                and cfg.connect_seconds <= 120
                and cfg.retries <= 30
                and cfg.max_backoff_seconds <= 60
                and 8 <= cfg.max_queued_messages <= 256
                and cfg.resume_backlog_bytes
                < cfg.audio_backlog_bytes
                <= cfg.video_backlog_bytes
                <= 8 * MAX_FRAME
            ):
                raise ValueError
            return cfg
        except (ValueError, OSError, TypeError):
            log.warning("网络配置无效，使用默认值")
            return cls()


SETTINGS = Settings.load()


async def connect(host: str, port: int, token: str) -> tuple[aio.StreamReader, aio.StreamWriter]:
    """只在证书指纹与 Token 的首段匹配后发送凭证。"""
    if not re.fullmatch(r"[\w-]{43}\.[\w-]{43}", token, re.ASCII):
        raise ProtocolError("请填写完整 Token")
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    async with aio.timeout(SETTINGS.connect_seconds):
        reader, writer = await aio.open_connection(host, port, ssl=ctx, ssl_shutdown_timeout=1)
        try:
            pin, key = token.split(".")
            der = writer.get_extra_info("ssl_object").getpeercert(True)
            if base64.urlsafe_b64encode(hashlib.sha256(der).digest()).decode().rstrip("=") != pin:
                raise ProtocolError("服务器证书与 Token 不匹配")
            write(writer, key.encode())
            if await read(reader) != ["ready", "rooms-4"]:
                raise ProtocolError("认证失败或协议版本不匹配")
            return reader, writer
        except BaseException:
            writer.close()
            raise


class Link:
    """独立网络线程。显式启动，用线程安全的有界队列隔离音视频生产者。"""

    def __init__(self, address: tuple[str, int, str], notify: Callable[[bytes | list], None]):
        self.address, self.notify = address, notify
        self.closed = False
        self.ticket = self.writer = self.loop = self.task = None
        self.lock = threading.Lock()
        self.pending = 0
        self.overloaded = False
        self.thread = threading.Thread(target=self.run, daemon=True, name="SidebyLink")

    def start(self) -> None:
        with self.lock:
            if not self.closed and self.thread.ident is None:
                self.thread.start()

    def run(self):
        try:
            aio.run(self.work())
        except aio.CancelledError:
            log.debug("连接任务已取消")
        except Exception:
            log.exception("客户端连接意外结束")
            self.emit(["failed", "连接异常"])
        finally:
            with self.lock:
                self.closed = True
                self.loop = None
                self.address = self.ticket = None

    def emit(self, event):
        if not self.closed:
            self.notify(event)

    def close(self) -> None:
        """可重复关闭，即使刚刚启动或正在等待重连。"""
        with self.lock:
            if self.closed:
                return
            self.closed = True
            if self.loop and not self.loop.is_closed():
                self.loop.call_soon_threadsafe(self.task.cancel)

    def send(self, *args) -> None:
        if not args:
            return
        data = args[0] if isinstance(args[0], bytes) else args
        if not data:
            return
        with self.lock:
            if self.closed or not self.loop or self.loop.is_closed() or not self.writer:
                return
            # 留出控制消息位置。视频中间帧丢失时必须等待新 WebM 头。
            if isinstance(data, bytes) and self.pending >= SETTINGS.max_queued_messages - 4:
                if data[0] < 2 and not self.overloaded:
                    self.overloaded = True
                    self.loop.call_soon_threadsafe(self.congested, self.writer)
                return
            if self.pending >= SETTINGS.max_queued_messages:
                if not self.overloaded:
                    self.overloaded = True
                    self.loop.call_soon_threadsafe(self.writer.close)
                return
            self.pending += 1
            self.loop.call_soon_threadsafe(self.push, self.writer, data)

    def congested(self, writer):
        with self.lock:
            self.overloaded = False
        if self.writer is writer and not self.skipping:
            self.skipping = True
            self.emit(["slow"])

    def push(self, writer, data):
        with self.lock:
            self.pending -= 1
        if writer is not self.writer or self.closed or writer.is_closing():
            return
        if isinstance(data, bytes):
            backlog = writer.transport.get_write_buffer_size()
            if data[0] == 2 and backlog > SETTINGS.audio_backlog_bytes:
                return
            if data[0] < 2 and (backlog > SETTINGS.video_backlog_bytes or len(data) > MAX_FRAME):
                self.congested(writer)
                return
            if data[0] < 2 and self.skipping:
                if backlog < SETTINGS.resume_backlog_bytes:
                    self.skipping = False
                    self.emit(["refresh"])
                return
        elif data[0] == "leave":
            self.ticket = None
        try:
            write(writer, data)
        except (OSError, ValueError, RuntimeError):
            log.warning("写入失败", exc_info=True)
            writer.close()

    async def ping(self):
        try:
            while True:
                self.sent = time.monotonic()
                write(self.writer, ["ping"])
                await aio.wait_for(self.writer.drain(), SETTINGS.timeout_seconds)
                await aio.sleep(SETTINGS.heartbeat_seconds)
        except (OSError, RuntimeError):
            log.warning("心跳发送失败", exc_info=True)
            self.writer.close()

    async def work(self):
        with self.lock:
            if self.closed:
                return
            self.loop = aio.get_running_loop()
            self.task = aio.current_task()
        attempt = 0
        while not self.closed:
            heartbeat = None
            try:
                reader, self.writer = await connect(*self.address)
                self.overloaded = False
                self.skipping = False
                self.sent = time.monotonic()
                heartbeat = aio.create_task(self.ping())
                if self.ticket:
                    write(self.writer, ["resume", *self.ticket])
                else:
                    self.emit(["online"])
                while True:
                    msg = await aio.wait_for(read(reader), SETTINGS.timeout_seconds)
                    if not valid(msg):
                        raise ProtocolError("无效服务端消息")
                    if msg[0] == "room":
                        self.ticket = msg[1:4]
                        attempt = 0
                    if msg[0] in ("expired", "left"):
                        self.ticket = None
                    if msg[0] == "pong":
                        msg = ["ping", round(1000 * (time.monotonic() - self.sent))]
                    self.emit(msg)
            except (OSError, EOFError, ValueError) as exc:
                attempt += 1
                log.info("连接中断 %s", type(exc).__name__)
                if not self.ticket or attempt > SETTINGS.retries or isinstance(exc, ProtocolError):
                    self.emit(
                        [
                            "failed",
                            str(exc)
                            if isinstance(exc, ProtocolError)
                            else "连接失败，请检查地址、Token 和端口",
                        ]
                    )
                    return
                self.emit(["retry", attempt])
            finally:
                writer, self.writer = self.writer, None
                if writer:
                    writer.close()
                if heartbeat:
                    heartbeat.cancel()
                    await aio.gather(heartbeat, return_exceptions=True)
                if writer:
                    try:
                        await writer.wait_closed()
                    except OSError:
                        log.debug("传输已关闭", exc_info=True)
            await aio.sleep(min(SETTINGS.max_backoff_seconds, attempt))
