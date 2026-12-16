"""服务器档案。只把当前 Windows 用户可解密的 Token 密文写入独立配置。"""

import base64
import ctypes as ct
import ipaddress
import json
import os
import re
import tempfile
from pathlib import Path
from threading import RLock
from uuid import uuid4

TOKEN = re.compile(r"[A-Za-z0-9_-]{43}\.[A-Za-z0-9_-]{43}")
LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
UI_FORBIDDEN = 1


class _Blob(ct.Structure):
    _fields_ = [("size", ct.c_uint32), ("data", ct.c_void_p)]

    @classmethod
    def make(cls, data: bytes):
        return cls(len(data), ct.cast(ct.create_string_buffer(data), ct.c_void_p))


def _dpapi(data: bytes, endpoint: bytes, *, decrypt: bool = False) -> bytes:
    """通过附加熵绑定服务器地址，避免错配其他服务器的密文。"""
    if os.name != "nt":
        raise ValueError("保存 Token 需要 Windows 系统加密服务")
    crypt = ct.WinDLL("crypt32", use_last_error=True)
    free = ct.WinDLL("kernel32").LocalFree
    free.argtypes = [ct.c_void_p]
    free.restype = ct.c_void_p
    action = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    ptr = ct.POINTER(_Blob)
    action.argtypes = [ptr, ct.c_void_p, ptr, ct.c_void_p, ct.c_void_p, ct.c_uint32, ptr]
    action.restype = ct.c_int
    source, entropy, result = _Blob.make(data), _Blob.make(endpoint), _Blob()
    if not action(
        ct.byref(source), None, ct.byref(entropy), None, None, UI_FORBIDDEN, ct.byref(result)
    ):
        raise ValueError("无法解密，请重新填写 Token" if decrypt else "系统加密失败，未保存 Token")
    try:
        return ct.string_at(result.data, result.size)
    finally:
        free(result.data)


def _fields(info: dict) -> tuple[str, str, int]:
    if not isinstance(info, dict) or not all(
        isinstance(info.get(k), str) for k in ("title", "host")
    ):
        raise ValueError("请填写服务器名称和地址")
    title = info["title"].strip()
    if not 1 <= len(title) <= 48 or not title.isprintable():
        raise ValueError("请填写 1 至 48 字的服务器名称")
    host = info["host"].strip().lower()
    if host.startswith("[") and host.endswith("]") and ":" in host:
        host = host[1:-1]
    if "%" in host:
        raise ValueError("请填写有效的服务器地址")
    try:
        host = str(ipaddress.ip_address(host))
    except ValueError:
        if (
            len(host) > 253
            or re.fullmatch(r"[.0-9]+", host)
            or not all(LABEL.fullmatch(x) for x in host.split("."))
        ):
            raise ValueError("请填写有效的 IP 或域名，端口单独填写") from None
    port = str(info.get("port", "")).strip()
    if not re.fullmatch(r"[0-9]{1,5}", port) or not 1 <= int(port) <= 65535:
        raise ValueError("端口范围 1–65535")
    return title, host, int(port)


class Profiles:
    """维护独立的 Python 版档案，列表永远不返回凭据。"""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.lock = RLock()

    def _load(self) -> list[dict]:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8-sig"))
            if not isinstance(payload, dict) or payload.get("version") != 1:
                raise ValueError
            rows = payload["profiles"]
            if not isinstance(rows, list):
                raise TypeError
            ids = set()
            addresses = set()
            for row in rows:
                title, host, port = _fields(row)
                if (title, host, port) != (row["title"], row["host"], row["port"]):
                    raise ValueError
                key = row["id"]
                if not isinstance(key, str) or not key or key in ids or (host, port) in addresses:
                    raise ValueError
                if not isinstance(row["sealed"], str) or not row["sealed"]:
                    raise ValueError
                ids.add(key)
                addresses.add((host, port))
            return rows
        except FileNotFoundError:
            return []
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            raise ValueError("服务器配置读取失败，请检查或恢复备份") from None

    def _store(self, rows: list[dict]) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=self.path.parent, delete=False
            ) as file:
                tmp = Path(file.name)
                try:
                    json.dump({"version": 1, "profiles": rows}, file, ensure_ascii=False)
                    file.flush()
                    os.fsync(file.fileno())
                    file.close()
                    tmp.replace(self.path)
                finally:
                    file.close()
                    tmp.unlink(missing_ok=True)
        except OSError:
            raise ValueError("服务器配置写入失败，请检查目录权限") from None

    @staticmethod
    def _find(rows: list[dict], id: str) -> dict:
        for row in rows:
            if row["id"] == id:
                return row
        raise ValueError("未找到该服务器")

    def save(self, id: str, info: dict) -> None:
        """修改名称可留空 Token，修改地址或端口则要求重新输入。"""
        title, host, port = _fields(info)
        token = info.get("token", "")
        if not isinstance(token, str):
            raise ValueError("Token 格式不正确")  # noqa: TRY004 - 前端统一接收 ValueError
        token = token.strip()
        with self.lock:
            rows = self._load()
            row = self._find(rows, id) if id else None
            if any(x["id"] != id and x["host"] == host and x["port"] == port for x in rows):
                raise ValueError("地址和端口已保存，请编辑原条目")
            if token:
                if not TOKEN.fullmatch(token):
                    raise ValueError("Token 格式不正确，请完整复制")
                sealed = base64.b64encode(
                    _dpapi(token.encode(), f"{host}:{port}".encode())
                ).decode()
            elif row and row["host"] == host and row["port"] == port:
                sealed = row["sealed"]
            else:
                raise ValueError("新地址需要输入对应的 Token")
            if not row:
                row = {"id": str(uuid4())}
                rows.append(row)
            row.update(title=title, host=host, port=port, sealed=sealed)
            self._store(rows)

    def delete(self, id: str) -> None:
        with self.lock:
            rows = self._load()
            rows.remove(self._find(rows, id))
            self._store(rows)

    def get(self, id: str) -> tuple[str, tuple[str, int, str]]:
        """仅连接时在 Python 端解密。"""
        row = self._find(self._load(), id)
        host, port = row["host"], row["port"]
        try:
            data = base64.b64decode(row["sealed"], validate=True)
            token = _dpapi(data, f"{host}:{port}".encode(), decrypt=True).decode("ascii")
            if not TOKEN.fullmatch(token):
                raise ValueError
        except (ValueError, OSError):
            raise ValueError("无法解密，请重新填写 Token") from None
        return row["title"], (host, port, token)

    def list(self) -> list[dict]:
        return [{key: x[key] for key in ("id", "title", "host", "port")} for x in self._load()]
