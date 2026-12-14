"""TLS/WebSocket transport to the Cloudflare Worker."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import os
import socket
import ssl
import struct
import time
from dataclasses import dataclass
from typing import Iterable

from .config import Config

try:
    from .log import log
except ImportError:  # pragma: no cover - only used in very small scripts
    def log(level: str, message: str) -> None:
        print(f"[{level}] {message}")


_WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
_MAX_WS_MESSAGE = 4 * 1024 * 1024

# Set by the engine when native decoy injection is enabled. It is a single
# injector for the whole process because WinDivert is a system-wide hook.
_injector = None


def set_decoy_injector(injector) -> None:
    global _injector
    _injector = injector


def tune_socket(writer: asyncio.StreamWriter) -> None:
    """Small-packet friendly socket options.

    MTProto sends many tiny packets (acks, pings, short RPCs). With Nagle's
    algorithm enabled, Windows can hold them for ~200 ms waiting for an ACK,
    which looks exactly like "the connection is laggy and keeps reconnecting".
    """
    sock = writer.get_extra_info("socket")
    if sock is None:
        return
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
    except OSError:
        pass


class TransportError(ConnectionError):
    pass


class HttpError(TransportError):
    def __init__(self, status: int, reason: str, headers: dict[str, str] | None = None) -> None:
        super().__init__(f"HTTP {status} {reason}")
        self.status = status
        self.reason = reason
        self.headers = headers or {}


class WebSocketClosed(TransportError):
    def __init__(self, code: int = 1006, reason: str = "") -> None:
        super().__init__(f"WebSocket closed ({code}) {reason}".rstrip())
        self.code = code
        self.reason = reason


@dataclass(slots=True)
class HttpResponse:
    status: int
    reason: str
    headers: dict[str, str]
    body: bytes


def _ssl_context() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    # Cloudflare supports HTTP/1.1 WebSockets; do not negotiate HTTP/2 here.
    ctx.set_alpn_protocols(["http/1.1"])
    return ctx


def _host_header(config: Config) -> str:
    if config.worker_port == 443:
        return config.worker_host
    return f"{config.worker_host}:{config.worker_port}"


def _pick_direct_target(config: Config) -> str:
    targets = config.transport.target_ips
    if not targets:
        return config.worker_host
    # Rotate only at process level. Each new TCP connection picks the next
    # endpoint; failed endpoints simply cause the caller to retry/fail.
    _pick_direct_target.counter = (getattr(_pick_direct_target, "counter", 0) + 1) % len(targets)
    return targets[_pick_direct_target.counter]


async def open_tls_connection(config: Config) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    """Open the TLS stream to the Worker.

    When ``transport.decoy_enabled`` is on, the socket is bound and its local
    port registered with the decoy injector *before* the handshake, so the very
    first ClientHello packet is eligible for the wrong_seq clone.
    """
    ctx = _ssl_context()
    host = _pick_direct_target(config)
    port = config.worker_port
    bound = _injector if getattr(_injector, "enabled", False) else None

    if bound is None:
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(
                    host,
                    port,
                    ssl=ctx,
                    server_hostname=config.worker_host,
                    limit=2 * 1024 * 1024,
                ),
                timeout=config.connect_timeout_seconds,
            )
        except asyncio.TimeoutError as exc:
            raise TransportError(f"TLS connection timed out ({host}:{port})") from exc
        except (OSError, ssl.SSLError) as exc:
            raise TransportError(f"TLS connection failed ({host}:{port}): {exc}") from exc
        tune_socket(writer)
        return reader, writer

    loop = asyncio.get_running_loop()
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    local_port = 0
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.setblocking(False)
        sock.bind(("", 0))
        local_port = sock.getsockname()[1]
        bound.register(local_port)
        await asyncio.wait_for(
            loop.sock_connect(sock, (host, port)),
            timeout=config.connect_timeout_seconds,
        )
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(
                sock=sock,
                ssl=ctx,
                server_hostname=config.worker_host,
                limit=2 * 1024 * 1024,
            ),
            timeout=config.connect_timeout_seconds,
        )
    except asyncio.TimeoutError as exc:
        bound.unregister(local_port)
        sock.close()
        raise TransportError(f"TLS connection timed out ({host}:{port})") from exc
    except (OSError, ssl.SSLError) as exc:
        bound.unregister(local_port)
        sock.close()
        raise TransportError(f"TLS connection failed ({host}:{port}): {exc}") from exc
    except BaseException:
        bound.unregister(local_port)
        sock.close()
        raise
    tune_socket(writer)
    return reader, writer


async def _read_http_head(reader: asyncio.StreamReader) -> tuple[int, str, dict[str, str]]:
    try:
        raw = await reader.readuntil(b"\r\n\r\n")
    except (asyncio.IncompleteReadError, asyncio.LimitOverrunError) as exc:
        raise TransportError("connection closed during HTTP headers") from exc
    lines = raw[:-4].decode("iso-8859-1").split("\r\n")
    if not lines:
        raise TransportError("empty HTTP response")
    parts = lines[0].split(" ", 2)
    if len(parts) < 2 or not parts[0].startswith("HTTP/"):
        raise TransportError(f"invalid HTTP status line: {lines[0]!r}")
    try:
        status = int(parts[1])
    except ValueError as exc:
        raise TransportError(f"invalid HTTP status: {parts[1]!r}") from exc
    reason = parts[2] if len(parts) > 2 else ""
    headers: dict[str, str] = {}
    for line in lines[1:]:
        if not line or ":" not in line:
            continue
        name, value = line.split(":", 1)
        key = name.strip().lower()
        val = value.strip()
        if key in headers:
            headers[key] = f"{headers[key]}, {val}"
        else:
            headers[key] = val
    return status, reason, headers


async def _read_chunked(reader: asyncio.StreamReader) -> bytes:
    chunks: list[bytes] = []
    while True:
        line = await reader.readuntil(b"\r\n")
        size_text = line[:-2].split(b";", 1)[0].strip()
        try:
            size = int(size_text, 16)
        except ValueError as exc:
            raise TransportError("invalid HTTP chunk size") from exc
        if size == 0:
            # Consume trailers, if any.
            while True:
                trailer = await reader.readuntil(b"\r\n")
                if trailer == b"\r\n":
                    break
            break
        chunks.append(await reader.readexactly(size))
        suffix = await reader.readexactly(2)
        if suffix != b"\r\n":
            raise TransportError("invalid HTTP chunk terminator")
    return b"".join(chunks)


async def _read_http_body(reader: asyncio.StreamReader, headers: dict[str, str]) -> bytes:
    if headers.get("transfer-encoding", "").lower() == "chunked":
        return await _read_chunked(reader)
    length_text = headers.get("content-length")
    if length_text is not None:
        try:
            length = int(length_text)
        except ValueError as exc:
            raise TransportError("invalid HTTP content-length") from exc
        if length < 0 or length > 8 * 1024 * 1024:
            raise TransportError("HTTP body is too large")
        return await reader.readexactly(length)
    return await reader.read()


async def http_request(
    config: Config,
    method: str,
    path: str,
    headers: dict[str, str] | None = None,
    body: bytes = b"",
) -> HttpResponse:
    """Make one HTTP/1.1 request over the same evasion transport.

    A fresh connection is used for every request. This is deliberately simple:
    only session creation uses HTTP; all data goes through WebSocket lanes.
    """
    reader, writer = await open_tls_connection(config)
    try:
        req_headers = {
            "Host": _host_header(config),
            "User-Agent": "cf-tg-engine/0.1",
            "Accept-Encoding": "identity",
            "Connection": "close",
        }
        if headers:
            req_headers.update(headers)
        if body:
            req_headers["Content-Length"] = str(len(body))
        head = [f"{method} {path} HTTP/1.1"]
        head.extend(f"{name}: {value}" for name, value in req_headers.items())
        writer.write(("\r\n".join(head) + "\r\n\r\n").encode("iso-8859-1"))
        if body:
            writer.write(body)
        timeout = max(5.0, config.connect_timeout_seconds)
        await asyncio.wait_for(writer.drain(), timeout=timeout)

        status, reason, response_headers = await asyncio.wait_for(
            _read_http_head(reader), timeout=timeout
        )
        response_body = await asyncio.wait_for(
            _read_http_body(reader, response_headers), timeout=timeout
        )
        return HttpResponse(status, reason, response_headers, response_body)
    finally:
        writer.close()
        try:
            await writer.wait_closed()
        except (OSError, asyncio.CancelledError):
            pass


class WebSocket:
    def __init__(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        *,
        host: str,
        status_headers: dict[str, str] | None = None,
    ) -> None:
        self._reader = reader
        self._writer = writer
        self.host = host
        self.headers = status_headers or {}
        self._send_lock = asyncio.Lock()
        self._closed = False
        self.last_rx = time.monotonic()

    @property
    def closed(self) -> bool:
        return self._closed

    @property
    def writer(self) -> asyncio.StreamWriter:
        return self._writer

    async def _send_frame(self, opcode: int, payload: bytes) -> None:
        if self._closed and opcode != 0x8:
            raise WebSocketClosed()
        data = bytes(payload)
        if len(data) > _MAX_WS_MESSAGE:
            raise TransportError("outgoing WebSocket message is too large")
        mask = os.urandom(4)
        header = bytearray([0x80 | opcode])
        length = len(data)
        if length < 126:
            header.append(0x80 | length)
        elif length < 65536:
            header.append(0x80 | 126)
            header += struct.pack(">H", length)
        else:
            header.append(0x80 | 127)
            header += struct.pack(">Q", length)
        header += mask
        masked = bytes(byte ^ mask[index & 3] for index, byte in enumerate(data))
        async with self._send_lock:
            self._writer.write(bytes(header) + masked)
            await self._writer.drain()

    async def send_binary(self, payload: bytes) -> None:
        await self._send_frame(0x2, payload)

    async def ping(self, payload: bytes = b"") -> None:
        await self._send_frame(0x9, payload)

    async def close(self, code: int = 1000, reason: str = "") -> None:
        if self._closed:
            return
        body = struct.pack(">H", code) + reason.encode("utf-8")[:123]
        try:
            await self._send_frame(0x8, body)
        except (OSError, TransportError):
            pass
        self._closed = True
        self._writer.close()
        try:
            await self._writer.wait_closed()
        except (OSError, asyncio.CancelledError):
            pass

    async def _read_frame(self) -> tuple[bool, int, bytes]:
        try:
            first, second = await self._reader.readexactly(2)
        except asyncio.IncompleteReadError as exc:
            self._closed = True
            raise WebSocketClosed(1006, "connection closed by peer") from exc
        except OSError as exc:
            self._closed = True
            raise WebSocketClosed(1006, type(exc).__name__) from exc
        fin = bool(first & 0x80)
        opcode = first & 0x0F
        masked = bool(second & 0x80)
        length = second & 0x7F
        if length == 126:
            length = struct.unpack(">H", await self._reader.readexactly(2))[0]
        elif length == 127:
            length = struct.unpack(">Q", await self._reader.readexactly(8))[0]
        if length > _MAX_WS_MESSAGE:
            self._closed = True
            raise TransportError("incoming WebSocket message is too large")
        mask = await self._reader.readexactly(4) if masked else b""
        payload = await self._reader.readexactly(length) if length else b""
        if masked:
            payload = bytes(byte ^ mask[index & 3] for index, byte in enumerate(payload))
        self.last_rx = time.monotonic()
        return fin, opcode, payload

    async def recv_binary(self) -> bytes:
        fragments: list[bytes] = []
        fragmented = False
        while True:
            try:
                fin, opcode, payload = await self._read_frame()
            except (OSError, asyncio.IncompleteReadError) as exc:
                self._closed = True
                raise WebSocketClosed(1006, type(exc).__name__) from exc
            if opcode == 0x8:
                code = 1000
                reason = ""
                if len(payload) >= 2:
                    code = struct.unpack(">H", payload[:2])[0]
                    reason = payload[2:].decode("utf-8", "replace")
                self._closed = True
                try:
                    await self._send_frame(0x8, payload[:125])
                except (OSError, TransportError):
                    pass
                raise WebSocketClosed(code, reason)
            if opcode == 0x9:
                await self._send_frame(0xA, payload)
                continue
            if opcode == 0xA:
                continue
            if opcode == 0x0:
                if not fragmented:
                    raise TransportError("unexpected continuation frame")
                fragments.append(payload)
                if sum(len(x) for x in fragments) > _MAX_WS_MESSAGE:
                    raise TransportError("fragmented WebSocket message is too large")
                if fin:
                    return b"".join(fragments)
                continue
            if opcode not in (0x1, 0x2):
                raise TransportError(f"unsupported WebSocket opcode {opcode}")
            if opcode == 0x1:
                raise TransportError("text WebSocket messages are not supported")
            if fin:
                return payload
            fragmented = True
            fragments = [payload]

    async def wait_closed(self) -> None:
        try:
            await self._writer.wait_closed()
        except (OSError, asyncio.CancelledError):
            pass


async def open_websocket(config: Config, path: str, protocol: str) -> WebSocket:
    reader, writer = await open_tls_connection(config)
    key = base64.b64encode(os.urandom(16)).decode("ascii")
    request = (
        f"GET {path} HTTP/1.1\r\n"
        f"Host: {_host_header(config)}\r\n"
        "User-Agent: cf-tg-engine/0.1\r\n"
        "Upgrade: websocket\r\n"
        "Connection: Upgrade\r\n"
        f"Sec-WebSocket-Key: {key}\r\n"
        "Sec-WebSocket-Version: 13\r\n"
        f"Sec-WebSocket-Protocol: {protocol}\r\n"
        "\r\n"
    )
    try:
        timeout = max(5.0, config.connect_timeout_seconds)
        writer.write(request.encode("iso-8859-1"))
        await asyncio.wait_for(writer.drain(), timeout=timeout)
        status, reason, headers = await asyncio.wait_for(
            _read_http_head(reader), timeout=timeout
        )
        if status != 101:
            # Read a bounded amount of the error body for diagnostics.
            detail = b""
            try:
                detail = (await asyncio.wait_for(reader.read(1024), 1.0))[:1024]
            except (asyncio.TimeoutError, OSError):
                pass
            raise HttpError(status, reason, headers)
        expected = base64.b64encode(
            hashlib.sha1((key + _WS_GUID).encode("ascii")).digest()
        ).decode("ascii")
        if headers.get("sec-websocket-accept", "") != expected:
            raise TransportError("invalid Sec-WebSocket-Accept from server")
        selected = headers.get("sec-websocket-protocol", "")
        if selected != protocol:
            raise TransportError(
                f"server selected unexpected WebSocket protocol: {selected!r}"
            )
        return WebSocket(reader, writer, host=config.worker_host, status_headers=headers)
    except asyncio.TimeoutError as exc:
        writer.close()
        try:
            await writer.wait_closed()
        except (OSError, asyncio.CancelledError):
            pass
        raise TransportError("WebSocket handshake timed out") from exc
    except BaseException:
        writer.close()
        try:
            await writer.wait_closed()
        except (OSError, asyncio.CancelledError):
            pass
        raise
