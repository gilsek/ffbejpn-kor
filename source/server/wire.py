#!/usr/bin/env python3
from __future__ import annotations

import base64
import os
import subprocess
import sys

IV = b"dZMjkk8gFDzKHlsx"
CIPHER = "aes-128-cbc"

_OVERRIDE = os.environ.get("FFBE_CRYPTO", "auto").strip().lower()
if _OVERRIDE not in ("auto", "openssl", "cryptography"):
    sys.stderr.write(f"ffbe_crypto: unknown FFBE_CRYPTO={_OVERRIDE!r}; using auto\n")
    _OVERRIDE = "auto"
try:
    if _OVERRIDE == "openssl":
        raise ImportError("FFBE_CRYPTO=openssl")
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    _HAVE_LIB = True
except ImportError:
    if _OVERRIDE == "cryptography":
        raise
    _HAVE_LIB = False


def backend() -> str:
    return "cryptography" if _HAVE_LIB else "openssl"


def key16(token: str) -> bytes:
    raw = token.encode("utf-8")[:16]
    return raw + b"\x00" * (16 - len(raw))


def _raw_lib(key: bytes, data: bytes, iv: bytes, encrypt: bool) -> bytes:
    cipher = Cipher(algorithms.AES(key), modes.CBC(iv))
    op = cipher.encryptor() if encrypt else cipher.decryptor()
    return op.update(data) + op.finalize()


def _raw_openssl(decrypt: bool, key: bytes, data: bytes, iv: bytes = IV) -> bytes:
    cmd = ["openssl", "enc", "-" + CIPHER, "-nopad", "-K", key.hex(), "-iv", iv.hex()]
    if decrypt:
        cmd.insert(2, "-d")
    proc = subprocess.run(cmd, input=data, capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError("openssl failed: " + proc.stderr.decode(errors="replace").strip())
    return proc.stdout


def _raw_cbc(decrypt: bool, key: bytes, data: bytes, iv: bytes = IV) -> bytes:
    if _HAVE_LIB:
        return _raw_lib(key, data, iv, encrypt=not decrypt)
    return _raw_openssl(decrypt, key, data, iv)


def cbc_decrypt(key: bytes, b64: str, iv: bytes = IV) -> bytes:
    data = base64.b64decode(b64)
    if len(data) % 16:
        raise ValueError(f"ciphertext not 16-byte aligned (len={len(data)})")
    out = _raw_cbc(True, key, data, iv)
    if not out or not 1 <= out[-1] <= 16 or out[-out[-1]:] != bytes([out[-1]]) * out[-1]:
        raise ValueError(f"bad PKCS5 padding (len={len(out)})")
    return out[: -out[-1]]


def cbc_encrypt(key: bytes, plain: bytes, iv: bytes = IV, double_pad: bool = False) -> str:
    if double_pad:
        pad = 16 - (len(plain) % 16)
        data = plain + bytes([pad]) * pad + bytes([0x10]) * 16
    else:
        pad = 16 - (len(plain) % 16)
        data = plain + bytes([pad]) * pad
    return base64.b64encode(_raw_cbc(False, key, data, iv)).decode()


def aes_ecb_decrypt(key: bytes, data: bytes) -> bytes:
    if len(key) != 16:
        raise ValueError("key must be 16 bytes")
    if len(data) % 16:
        raise ValueError("ciphertext not 16-byte aligned")
    if not data:
        return b""
    if _HAVE_LIB:
        op = Cipher(algorithms.AES(key), modes.ECB()).decryptor()
        return op.update(data) + op.finalize()
    proc = subprocess.run(
        ["openssl", "enc", "-d", "-aes-128-ecb", "-nopad", "-K", key.hex()],
        input=data,
        capture_output=True,
    )
    if proc.returncode != 0:
        raise RuntimeError("openssl failed: " + proc.stderr.decode(errors="replace").strip())
    return proc.stdout
