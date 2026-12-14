"""Best-effort inspection of the MTProto obfuscation header.

Only used for diagnostics. The engine never needs to understand the inner
traffic: it relays bytes opaquely. Decoding the 64-byte header tells us which
datacenter Telegram asked for, which is very useful when a lane dies right
after opening.
"""

from __future__ import annotations

import hashlib
import struct

_TAGS = {
    b"\xdd\xdd\xdd\xdd": "dd",
    b"\xee\xee\xee\xee": "ee",
    b"\xef\xef\xef\xef": "ef",
}


def decode_header(head: bytes, secret_key_hex: str) -> tuple[str, int] | None:
    """Return (mode, dc_id) or None when the header cannot be decoded."""
    if len(head) < 64:
        return None
    try:
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    except ImportError:  # diagnostics are optional
        return None
    try:
        secret = bytes.fromhex(secret_key_hex)
        key = hashlib.sha256(bytes(head[8:40]) + secret).digest()
        decryptor = Cipher(algorithms.AES(key), modes.CTR(bytes(head[40:56]))).decryptor()
        decryptor.update(b"\x00" * 56)
        tail = decryptor.update(head[56:64])
    except Exception:  # noqa: BLE001 - diagnostics must never raise
        return None
    mode = _TAGS.get(bytes(tail[:4]))
    if mode is None:
        return None
    dc = struct.unpack_from("<h", tail, 4)[0]
    return mode, dc


def describe_dc(dc: int) -> str:
    if dc == 0:
        return "0 (unknown)"
    media = " media" if dc < 0 else ""
    return f"{abs(dc)}{media}"
