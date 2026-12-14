"""Wire framing used by the Cloudflare Workers Telegram relay.

The Worker protocol is intentionally small:

    +--------+-----------+--------+----------------+
    | type   | stream id | length | payload        |
    | 1 byte | 3 bytes   | 4 byte | `length` bytes |
    +--------+-----------+--------+----------------+

Types:
    1  open a stream/lane
    2  stream data
    3  close a stream/lane
    4  flow-control credit (uint32 big-endian payload)
    17 session handshake/welcome (only used by POST /api/v1/session)

The session hello body is fixed and mirrors the JavaScript client.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

TYPE_OPEN = 1
TYPE_DATA = 2
TYPE_CLOSE = 3
TYPE_WINDOW = 4
TYPE_HELLO = 17

MAX_FRAME_PAYLOAD = 1024 * 1024
MAX_FRAMES_PER_BATCH = 4096
HEADER = struct.Struct(">B3sI")

# hello(frame_type=0x10, sid=0, body=0x00000001, flags=0x01)
SESSION_HELLO = b"\x10\x00\x00\x00\x00\x00\x00\x01\x01"

# The Worker starts each direction with a 4 MiB flow-control window.
INITIAL_WINDOW = 4 * 1024 * 1024


class ProtocolError(ValueError):
    """The peer sent a frame that does not belong to this protocol."""


@dataclass(frozen=True, slots=True)
class Frame:
    type: int
    sid: int
    payload: bytes = b""


def encode_frame(frame_type: int, sid: int, payload: bytes = b"") -> bytes:
    if not 0 <= sid <= 0xFFFFFF:
        raise ValueError("stream id out of range")
    if not 0 <= frame_type <= 0xFF:
        raise ValueError("frame type out of range")
    data = bytes(payload)
    if len(data) > MAX_FRAME_PAYLOAD:
        raise ValueError("frame payload is too large")
    return HEADER.pack(frame_type, sid.to_bytes(3, "big"), len(data)) + data


def encode_window(sid: int, credit: int) -> bytes:
    if credit <= 0:
        raise ValueError("window credit must be positive")
    if credit > 0xFFFFFFFF:
        credit = 0xFFFFFFFF
    return encode_frame(TYPE_WINDOW, sid, struct.pack(">I", credit))


class FrameParser:
    """Incrementally parse one or more frames from WebSocket binary messages."""

    def __init__(self, max_payload: int = MAX_FRAME_PAYLOAD) -> None:
        self._buf = bytearray()
        self._max_payload = max_payload

    def feed(self, data: bytes) -> list[Frame]:
        if data:
            self._buf.extend(data)
        frames: list[Frame] = []
        while len(self._buf) >= HEADER.size:
            frame_type, raw_sid, length = HEADER.unpack_from(self._buf, 0)
            if length > self._max_payload:
                raise ProtocolError("frame payload exceeds the limit")
            total = HEADER.size + length
            if len(self._buf) < total:
                break
            sid = int.from_bytes(raw_sid, "big")
            payload = bytes(self._buf[HEADER.size:total])
            del self._buf[:total]
            if frame_type not in {TYPE_OPEN, TYPE_DATA, TYPE_CLOSE, TYPE_WINDOW}:
                raise ProtocolError(f"unexpected frame type {frame_type}")
            if frame_type in {TYPE_OPEN, TYPE_CLOSE} and payload:
                raise ProtocolError("open/close frames must be empty")
            if frame_type == TYPE_DATA and not payload:
                raise ProtocolError("empty data frame")
            if frame_type == TYPE_WINDOW and len(payload) != 4:
                raise ProtocolError("window frame must carry a uint32")
            frames.append(Frame(frame_type, sid, payload))
            if len(frames) >= MAX_FRAMES_PER_BATCH:
                raise ProtocolError("too many frames in one message")
        if len(self._buf) > self._max_payload + HEADER.size:
            raise ProtocolError("incomplete frame is too large")
        return frames


def parse_window(frame: Frame) -> int:
    if frame.type != TYPE_WINDOW:
        raise ProtocolError("not a window frame")
    credit = struct.unpack(">I", frame.payload)[0]
    if credit == 0:
        raise ProtocolError("zero-sized window update")
    return credit
