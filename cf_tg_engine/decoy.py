"""Native ``wrong_seq`` DPI evasion (no external tool, no extra process).

The trick is the one used by SniMirage / zapret: the middlebox must
see a TLS ClientHello for a *whitelisted* domain, while the real server must
never receive it. We get both by cloning the real outbound ClientHello,
rewriting only its SNI, and sending the clone with a TCP sequence number far
behind the real one. On-path DPI reassembles by sequence number and parses the
clone; the server silently drops it as out-of-window, so the TLS session is
untouched.

WinDivert is the only way to send a packet with a forged sequence number from
user space, so this module needs Administrator. It is scoped as tightly as
WinDivert allows: only outbound TCP to the configured Worker endpoints, only
packets that carry a TLS handshake record, and only source ports that the
engine has explicitly registered for the connection it is about to open.

Per connection the flow is:

    transport binds a socket, learns its local port, registers it here,
    connects, and starts TLS.  The first ClientHello packet then matches our
    filter, so we clone it, rewrite the SNI, send the clone behind the real
    sequence space, and pass the original through unchanged.
"""

from __future__ import annotations

import logging
import os
import random
import struct
import threading
import time
from dataclasses import dataclass

try:  # imported lazily by callers; keep module importable on non-Windows
    from pydivert import Packet, WinDivert
except Exception:  # pragma: no cover - pydivert is Windows only
    Packet = None  # type: ignore[assignment]
    WinDivert = None  # type: ignore[assignment]

from .log import log


class DecoyError(RuntimeError):
    pass

_TLS_HANDSHAKE = 0x16
_HANDSHAKE_CLIENT_HELLO = 0x01
_EXT_SERVER_NAME = 0x0000
_NAME_TYPE_HOST = 0x00
_MAX_SNI = 255
_MIN_OFFSET = 2048


class DecoyError(RuntimeError):
    pass


def rewrite_sni(payload: bytes, new_name: str) -> bytes | None:
    """Return *payload* with the ClientHello SNI replaced by *new_name*.

    Lengths at every level (SNI name, SNI list, extension, handshake, TLS
    record) are adjusted, so the result is a valid ClientHello. Returns None
    when the payload is not a complete single-record ClientHello with an SNI.
    """
    try:
        name = new_name.encode("idna")
    except UnicodeError:
        return None
    if not 1 <= len(name) <= _MAX_SNI:
        return None
    if len(payload) < 5 + 4 + 2 + 32 + 1:
        return None
    if payload[0] != _TLS_HANDSHAKE or payload[1] != 0x03:
        return None
    record_len = struct.unpack(">H", payload[3:5])[0]
    if 5 + record_len > len(payload):
        return None  # the hello spans several TCP segments
    if payload[5] != _HANDSHAKE_CLIENT_HELLO:
        return None
    hello_len = int.from_bytes(payload[6:9], "big")
    if 9 + hello_len > 5 + record_len:
        return None

    pos = 9
    pos += 2  # legacy_version
    pos += 32  # random
    if pos >= len(payload):
        return None
    session_id_len = payload[pos]
    pos += 1 + session_id_len
    if pos + 2 > len(payload):
        return None
    cipher_len = struct.unpack(">H", payload[pos : pos + 2])[0]
    pos += 2 + cipher_len
    if pos + 1 > len(payload):
        return None
    compression_len = payload[pos]
    pos += 1 + compression_len
    if pos + 2 > len(payload):
        return None
    extensions_len = struct.unpack(">H", payload[pos : pos + 2])[0]
    extensions_start = pos + 2
    extensions_end = min(extensions_start + extensions_len, len(payload))
    pos = extensions_start

    while pos + 4 <= extensions_end:
        ext_type, ext_len = struct.unpack(">HH", payload[pos : pos + 4])
        ext_body = pos + 4
        if ext_body + ext_len > extensions_end:
            return None
        if ext_type == _EXT_SERVER_NAME:
            if ext_len < 5:
                return None
            list_len = struct.unpack(">H", payload[ext_body : ext_body + 2])[0]
            name_type = payload[ext_body + 2]
            if name_type != _NAME_TYPE_HOST or list_len < 3:
                return None
            old_len = struct.unpack(">H", payload[ext_body + 3 : ext_body + 5])[0]
            old_name_at = ext_body + 5
            old_name_end = old_name_at + old_len
            if old_name_end > len(payload):
                return None
            delta = len(name) - old_len
            out = bytearray(payload)
            out[old_name_at:old_name_end] = name
            struct.pack_into(">H", out, old_name_at - 2, len(name))
            struct.pack_into(">H", out, ext_body, list_len + delta)
            struct.pack_into(">H", out, pos + 2, ext_len + delta)
            struct.pack_into(">H", out, 3, record_len + delta)
            out[6:9] = (hello_len + delta).to_bytes(3, "big")
            return bytes(out)
        pos = ext_body + ext_len
    return None


def parse_flags(text: str) -> set[str]:
    """Turn ``"psh,ack"`` into ``{"psh", "ack"}``; unknown names raise."""
    allowed = {"fin", "syn", "rst", "psh", "ack", "urg", "ece", "cwr", "ns"}
    flags = {part.strip().lower() for part in text.split(",") if part.strip()}
    unknown = flags - allowed
    if unknown:
        raise DecoyError(f"unknown TCP flag(s): {', '.join(sorted(unknown))}")
    return flags


@dataclass(slots=True)
class DecoyStats:
    decoys: int = 0
    skipped: int = 0
    errors: int = 0


@dataclass(slots=True)
class _Pending:
    registered_at: float
    expires_at: float


class DecoyInjector:
    """WinDivert-based ``wrong_seq`` decoy sender."""

    def __init__(
        self,
        *,
        host: str,
        ports: list[str] | None = None,
        sni: str = "auth.vercel.com",
        flags: str = "psh,ack",
        seq_offset: int = 0x8000,
        log_level: int = logging.INFO,
    ) -> None:
        self.host = host
        self.targets = [ip for ip in (ports or []) if ip]
        self.sni = sni
        self.flags = parse_flags(flags)
        self.seq_offset = max(_MIN_OFFSET, int(seq_offset))
        self.stats = DecoyStats()
        self._pending: dict[int, _Pending] = {}
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._handle = None
        self._stop = threading.Event()
        self._warned = False
        self.log_level = log_level

    # ------------------------------------------------------------- lifecycle
    @property
    def enabled(self) -> bool:
        return self._thread is not None

    def start(self) -> None:
        if os.name != "nt":
            raise DecoyError("wrong_seq decoys need Windows (WinDivert)")
        if WinDivert is None:
            raise DecoyError(
                "pydivert is not installed; run: python -m pip install pydivert"
            )
        if self._thread is not None:
            return
        self._handle = self._open()
        self._thread = threading.Thread(
            target=self._run, name="decoy-windivert", daemon=True
        )
        self._thread.start()
        log(
            "info",
            "wrong_seq decoy injector armed "
            f"(sni={self.sni} flags={','.join(sorted(self.flags))} "
            f"offset={self.seq_offset}, "
            f"{len(self.targets) or 1} endpoint(s))",
        )

    def stop(self) -> None:
        self._stop.set()
        handle = self._handle
        self._handle = None
        if handle is not None:
            try:
                handle.close()
            except Exception:  # noqa: BLE001
                pass
        thread = self._thread
        self._thread = None
        if thread is not None:
            thread.join(timeout=2.0)

    # ---------------------------------------------------------- registration
    def register(self, local_port: int, ttl: float = 15.0) -> None:
        """Declare that the next ClientHello from *local_port* is ours.

        The entry removes itself after the decoy is sent (or after *ttl*
        seconds), so an ephemeral port reused by another program later is never
        touched.
        """
        if self._thread is None:
            return
        now = time.monotonic()
        with self._lock:
            self._pending[local_port] = _Pending(now, now + ttl)

    def unregister(self, local_port: int) -> None:
        with self._lock:
            self._pending.pop(local_port, None)

    # -------------------------------------------------------------- internals
    def _filter(self) -> str:
        parts = ["outbound", "tcp", "tcp.DstPort == 443"]
        addresses = self.targets
        if addresses:
            clauses = " or ".join(f"ip.DstAddr == {ip}" for ip in addresses)
            parts.append(f"({clauses})")
        return " and ".join(parts)

    def _open(self):
        try:
            handle = WinDivert(self._filter())
            handle.open()  # pydivert 3.x opens lazily
            return handle
        except Exception as exc:  # noqa: BLE001
            raise DecoyError(
                "cannot start WinDivert (run the engine as Administrator): "
                f"{exc!r}"
            ) from exc

    def _claim(self, port: int) -> bool:
        now = time.monotonic()
        with self._lock:
            entry = self._pending.get(port)
            if entry is None:
                return False
            if now > entry.expires_at:
                self._pending.pop(port, None)
                return False
            # One decoy per connection: the hello only needs to be seen once.
            self._pending.pop(port, None)
            return True

    def _run(self) -> None:
        assert self._handle is not None
        log("debug", f"decoy thread started (filter: {self._filter()})")
        while not self._stop.is_set():
            try:
                packet = self._handle.recv()
            except Exception as exc:  # noqa: BLE001 - closing the handle lands here
                if not self._stop.is_set():
                    log("warning", f"decoy WinDivert recv failed: {exc!r}")
                break
            try:
                self._maybe_inject(packet)
            except Exception as exc:  # noqa: BLE001
                self.stats.errors += 1
                if not self._warned:
                    self._warned = True
                    log("warning", f"decoy injection failed: {exc!r}")
            finally:
                try:
                    self._handle.send(packet)
                except Exception:  # noqa: BLE001
                    break
        log("debug", "decoy thread stopped")

    def _maybe_inject(self, packet) -> None:
        payload = bytes(packet.payload or b"")
        if len(payload) < 6 or payload[0] != _TLS_HANDSHAKE:
            return
        if payload[1] != 0x03:
            return
        if not self._claim(packet.src_port):
            return
        rewritten = rewrite_sni(payload, self.sni)
        if rewritten is None:
            self.stats.skipped += 1
            return

        clone = Packet(raw=bytes(packet.raw))
        clone.payload = rewritten
        offset = self.seq_offset if self.seq_offset else random.randint(_MIN_OFFSET, 0xFFFF)
        clone.tcp.seq_num = (packet.tcp.seq_num - offset) & 0xFFFFFFFF
        for name in ("fin", "syn", "rst", "psh", "ack", "urg", "ece", "cwr", "ns"):
            setattr(clone.tcp, name, name in self.flags)
        assert self._handle is not None
        self._handle.send(clone)
        self.stats.decoys += 1
