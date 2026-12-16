"""中转证书与 Token。支持复用旧版 Go 证书。"""

import base64
import os
import re
import secrets
import ssl
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path


def atomic_write(dest: Path, data: bytes) -> None:
    """文件在同一目录以私有权限创建，写完后再替换。"""
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
            f.close()
            temp.replace(dest)
        finally:
            f.close()
            temp.unlink(missing_ok=True)


def identity(folder: Path, rotate: bool = False) -> tuple[ssl.SSLContext, bytes]:
    """返回 TLS 1.3 上下文及口令部分。环境变量中的 Token 不写入磁盘。"""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives import serialization as ser
    from cryptography.hazmat.primitives.asymmetric import ec

    env_token = os.getenv("SIDEBY_TOKEN")
    if env_token is not None and rotate:
        raise ValueError("Cannot rotate SIDEBY_TOKEN")
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    pem, tok = folder / "identity.pem", folder / "token.txt"
    if not pem.exists():
        if tok.exists() or env_token is not None:
            raise ValueError("Missing identity.pem")
        key = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "Sideby")])
        now = datetime.now(UTC)
        cert = (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(name)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(hours=1))
            .not_valid_after(now + timedelta(days=3650))
            .sign(key, hashes.SHA256())
        )
        atomic_write(
            pem,
            cert.public_bytes(ser.Encoding.PEM)
            + key.private_bytes(
                ser.Encoding.PEM, ser.PrivateFormat.TraditionalOpenSSL, ser.NoEncryption()
            ),
        )
    cert = x509.load_pem_x509_certificate(pem.read_bytes())
    pin = base64.urlsafe_b64encode(cert.fingerprint(hashes.SHA256())).decode().rstrip("=")
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.load_cert_chain(pem)
    if env_token is None:
        if rotate or not tok.exists():
            atomic_write(tok, (pin + "." + secrets.token_urlsafe(32)).encode())
        token = tok.read_text(encoding="ascii").strip()
    else:
        token = env_token
    if not token.startswith(pin + ".") or not re.fullmatch(r"[a-zA-Z0-9_-]{43}", token[44:]):
        raise ValueError("Token mismatch")
    return ctx, token[44:].encode()
