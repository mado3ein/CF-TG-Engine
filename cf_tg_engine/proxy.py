"""Local MTProto listener and Telegram-to-Worker lane relay."""

from __future__ import annotations

import asyncio
import contextlib
import time
from dataclasses import dataclass, field

from .config import Config
from .inspect import decode_header, describe_dc
from .log import log
from .pool import LanePool
from .protocol import (
    INITIAL_WINDOW,
    TYPE_CLOSE,
    TYPE_DATA,
    TYPE_OPEN,
    TYPE_WINDOW,
    FrameParser,
    ProtocolError,
    encode_frame,
    encode_window,
    parse_window,
)
from .session import SessionError, SessionLease, SessionManager
from .transport import (
    HttpError,
    TransportError,
    WebSocket,
    WebSocketClosed,
    open_websocket,
    tune_socket,
)

_CLOSE_DRAIN_SECONDS = 3.0
_MAX_UP_CREDIT = 16 * 1024 * 1024
_MAX_CREDIT_WAIT = 60.0
_AUTH_RETRY_STATUSES = {401, 403, 404, 409, 410, 429, 500, 503}


@dataclass(slots=True)
class ProxyStats:
    total: int = 0
    active: int = 0
    up_bytes: int = 0
    down_bytes: int = 0
    errors: int = 0
    retries: int = 0
    pool_hits: int = 0
    pool_misses: int = 0


@dataclass(slots=True)
class LaneTrace:
    """Per-connection diagnostics; nothing here is used for routing."""

    sid: int = 0
    dc: str = "?"
    mode: str = "?"
    up: int = 0
    down: int = 0
    ready: float = 0.0
    first_down: float = 0.0
    windows: int = 0
    closes: int = 0
    head: bytearray = field(default_factory=bytearray)


class TelegramProxy:
    def __init__(self, config: Config, sessions: SessionManager) -> None:
        self.config = config
        self.sessions = sessions
        self.stats = ProxyStats()
        self.pool = LanePool(config, sessions) if config.lane_pool_size > 0 else None
        self._server: asyncio.AbstractServer | None = None
        self._tasks: set[asyncio.Task] = set()
        self._closing = False
        self._started_at = time.monotonic()
        self._idle_warned = False

    async def start(self) -> None:
        self._server = await asyncio.start_server(
            self._accept,
            self.config.listen_host,
            self.config.listen_port,
            limit=2 * 1024 * 1024,
            backlog=128,
        )
        log(
            "info",
            f"local Telegram MTProto proxy listening on "
            f"{self.config.listen_host}:{self.config.listen_port}",
        )
        log("info", f"Telegram proxy link: {self.config.telegram_link}")
        if self.pool is not None:
            await self.pool.start()
        self._spawn(self._stats_loop(), name="stats")

    async def serve_forever(self) -> None:
        if self._server is None:
            raise RuntimeError("proxy is not started")
        async with self._server:
            await self._server.serve_forever()

    async def stop(self) -> None:
        self._closing = True
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None
        tasks = list(self._tasks)
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        if self.pool is not None:
            await self.pool.stop()

    def _accept(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        if self._closing:
            writer.close()
            return
        self._spawn(self._handle(reader, writer), name="telegram-connection")

    def _spawn(self, coro, *, name: str) -> asyncio.Task:
        task = asyncio.create_task(coro, name=name)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    async def _handle(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        peer = writer.get_extra_info("peername")
        peer_text = f"{peer[0]}:{peer[1]}" if peer else "unknown"
        tune_socket(writer)
        started = time.monotonic()
        trace = LaneTrace()
        self.stats.total += 1
        self.stats.active += 1
        lease: SessionLease | None = None
        ws: WebSocket | None = None
        reason = "closed"
        try:
            pooled = await self.pool.take() if self.pool is not None else None
            if pooled is None:
                self.stats.pool_misses += 1
                lease, ws = await self._open_lane()
                pending: list[bytes] = []
            else:
                lease, ws, pending = pooled
                self.stats.pool_hits += 1
                if ws.closed:
                    # The pooled WebSocket died between the pool sweep and this
                    # handoff. Telegram has not sent a byte yet, so open a fresh
                    # lane instead of failing the connection.
                    with contextlib.suppress(Exception):
                        await ws.close()
                    await lease.release()
                    lease, ws = await self._open_lane()
                    pending = []
            trace.sid = lease.sid
            trace.ready = time.monotonic() - started
            reason = await self._run_lane(
                lease, ws, reader, writer, trace, started, pending
            )
        except asyncio.CancelledError:
            reason = "cancelled"
            raise
        except SessionError as exc:
            self.stats.errors += 1
            reason = f"session: {exc}"
            log("error", f"{peer_text}: {exc}")
        except (WebSocketClosed, TransportError, ProtocolError, OSError, asyncio.TimeoutError) as exc:
            self.stats.errors += 1
            reason = f"{type(exc).__name__}: {exc}"
        except Exception as exc:  # noqa: BLE001 - keep one bad flow from killing the engine
            self.stats.errors += 1
            reason = f"unexpected: {exc!r}"
            log("error", f"{peer_text}: unexpected error: {exc!r}")
        finally:
            if ws is not None:
                with contextlib.suppress(Exception):
                    await ws.close()
            if lease is not None:
                await lease.release()
            self.stats.active = max(0, self.stats.active - 1)
            writer.close()
            with contextlib.suppress(Exception):
                await writer.wait_closed()
            elapsed = time.monotonic() - started
            if not self._closing:
                prefix = (
                    f"{peer_text}: lane sid={trace.sid} dc={trace.dc} mode={trace.mode} "
                    f"after {elapsed:.1f}s ready={trace.ready:.2f}s "
                    f"first_down={trace.first_down:.2f}s "
                    f"up={trace.up}B down={trace.down}B "
                    f"window={trace.windows} close={trace.closes}"
                )
                if trace.down == 0:
                    log("warning", f"{prefix} closed without downstream data ({reason})")
                else:
                    log("info", f"{prefix} closed ({reason})")
            log("debug", f"{peer_text}: done (active {self.stats.active})")

    async def _open_lane(self) -> tuple[SessionLease, WebSocket]:
        """Acquire a session and open one authenticated Worker lane.

        Retrying is safe here because no bytes have been read from Telegram
        yet. Once the lane starts relaying data, reconnecting a broken lane
        would require stream-resume support in the Worker, so the local
        connection is closed instead and Telegram reconnects by itself.
        """
        last_error: Exception | None = None
        for attempt in range(2):
            lease = await self.sessions.acquire()
            protocol = f"tproxy-lane-v1.{lease.session.token}.{lease.sid}"
            ws: WebSocket | None = None
            try:
                ws = await open_websocket(
                    self.config, "/api/v1/ws", protocol
                )
                await ws.send_binary(encode_frame(TYPE_OPEN, lease.sid))
                return lease, ws
            except HttpError as exc:
                await lease.release()
                if ws is not None:
                    await ws.close()
                last_error = exc
                if exc.status in _AUTH_RETRY_STATUSES:
                    self.stats.retries += 1
                    log(
                        "warning",
                        f"Worker refused lane (HTTP {exc.status}); "
                        "renewing the session token",
                    )
                    await self.sessions.invalidate(lease.session)
                    if attempt == 0:
                        continue
                raise TransportError(
                    f"Worker refused lane: HTTP {exc.status} {exc.reason}"
                ) from exc
            except (TransportError, OSError) as exc:
                await lease.release()
                if ws is not None:
                    await ws.close()
                last_error = exc
                if attempt == 0:
                    self.stats.retries += 1
                    log("warning", f"lane open failed ({exc}); retrying once")
                    await asyncio.sleep(0.25)
                    continue
                raise
        raise TransportError(f"cannot open Worker lane: {last_error}")

    async def _run_lane(
        self,
        lease: SessionLease,
        ws: WebSocket,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        trace: LaneTrace,
        started: float,
        pending: list[bytes],
    ) -> str:
        up_credit = INITIAL_WINDOW
        up_ready = asyncio.Event()
        up_ready.set()
        parser = FrameParser()

        async def pump_up() -> str:
            nonlocal up_credit
            while True:
                if up_credit <= 0:
                    up_ready.clear()
                    blocked_since = time.monotonic()
                    while up_credit <= 0:
                        # Telegram may have already given up on this lane. It
                        # cannot see the EOF while we are blocked on upstream
                        # credit, so check explicitly and release the lane.
                        if reader.at_eof():
                            with contextlib.suppress(Exception):
                                await ws.send_binary(
                                    encode_frame(TYPE_CLOSE, lease.sid)
                                )
                            return "eof"
                        if time.monotonic() - blocked_since > _MAX_CREDIT_WAIT:
                            with contextlib.suppress(Exception):
                                await ws.send_binary(
                                    encode_frame(TYPE_CLOSE, lease.sid)
                                )
                            return "stalled"
                        try:
                            await asyncio.wait_for(up_ready.wait(), timeout=1.0)
                        except asyncio.TimeoutError:
                            pass
                limit = min(64 * 1024, up_credit)
                chunk = await reader.read(limit)
                if not chunk:
                    await ws.send_binary(encode_frame(TYPE_CLOSE, lease.sid))
                    return "eof"
                if len(trace.head) < 64:
                    need = 64 - len(trace.head)
                    trace.head.extend(chunk[:need])
                    if len(trace.head) == 64:
                        info = decode_header(bytes(trace.head), self.config.worker_key)
                        if info is not None:
                            trace.mode, dc = info
                            trace.dc = describe_dc(dc)
                        log(
                            "info",
                            f"lane sid={lease.sid} dc={trace.dc} "
                            f"mode={trace.mode} requested by Telegram",
                        )
                up_credit -= len(chunk)
                trace.up += len(chunk)
                self.stats.up_bytes += len(chunk)
                await ws.send_binary(encode_frame(TYPE_DATA, lease.sid, chunk))

        async def handle_down(packet: bytes) -> str | None:
            nonlocal up_credit
            for frame in parser.feed(packet):
                if frame.sid != lease.sid:
                    raise ProtocolError(
                        f"lane received frame for sid {frame.sid}, expected {lease.sid}"
                    )
                if frame.type == TYPE_DATA:
                    if not trace.first_down:
                        trace.first_down = time.monotonic() - started
                    writer.write(frame.payload)
                    await writer.drain()
                    trace.down += len(frame.payload)
                    self.stats.down_bytes += len(frame.payload)
                    await ws.send_binary(
                        encode_window(lease.sid, len(frame.payload))
                    )
                elif frame.type == TYPE_WINDOW:
                    trace.windows += 1
                    credit = parse_window(frame)
                    up_credit = min(_MAX_UP_CREDIT, up_credit + credit)
                    up_ready.set()
                elif frame.type == TYPE_CLOSE:
                    trace.closes += 1
                    log(
                        "warning",
                        f"lane sid={lease.sid} dc={trace.dc}: worker sent "
                        f"close after up={trace.up}B down={trace.down}B",
                    )
                    return "closed"
                elif frame.type == TYPE_OPEN:
                    # The lane is already open. Ignore a duplicate open.
                    continue
                else:
                    raise ProtocolError(f"unexpected frame type {frame.type}")
            return None

        async def pump_down() -> str:
            for buffered in pending:
                result = await handle_down(buffered)
                if result is not None:
                    return result
            pending.clear()
            while True:
                packet = await ws.recv_binary()
                result = await handle_down(packet)
                if result is not None:
                    return result

        async def heartbeat() -> None:
            interval = self.config.ws_ping_seconds
            idle_timeout = self.config.ws_idle_timeout_seconds
            while True:
                await asyncio.sleep(interval)
                if idle_timeout and time.monotonic() - ws.last_rx > idle_timeout:
                    raise TransportError(
                        f"WebSocket idle for more than {idle_timeout:.0f}s"
                    )
                await ws.ping()

        up_task = asyncio.create_task(pump_up(), name="lane-up")
        down_task = asyncio.create_task(pump_down(), name="lane-down")
        tasks: set[asyncio.Task] = {up_task, down_task}
        if self.config.ws_ping_seconds > 0:
            ping_task = asyncio.create_task(heartbeat(), name="lane-ping")
        else:
            ping_task = None
        if ping_task is not None:
            tasks.add(ping_task)

        reason = "closed"
        try:
            done, pending = await asyncio.wait(
                tasks, return_when=asyncio.FIRST_COMPLETED
            )
            # Surface exceptions from the task that ended first. This also
            # makes an idle/ping failure tear down the whole lane.
            for task in done:
                result = task.result()
                if task is up_task and result == "eof":
                    reason = "telegram closed"
                elif task is up_task and result == "stalled":
                    reason = "upstream credit stalled"
                elif task is down_task and result == "closed":
                    reason = "worker closed the lane"

            if up_task in done and up_task.result() == "eof" and not down_task.done():
                # Telegram half-closed first. Give the Worker a short window to
                # deliver the tail before tearing the lane down.
                with contextlib.suppress(Exception):
                    await asyncio.wait_for(down_task, timeout=_CLOSE_DRAIN_SECONDS)
            for task in pending:
                task.cancel()
            return reason
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    async def _stats_loop(self) -> None:
        while True:
            await asyncio.sleep(60)
            s = self.stats
            pool_text = ""
            if self.pool is not None:
                pool_text = (
                    f" pool={self.pool.ready}/{self.pool.size}"
                    f" hit={s.pool_hits} miss={s.pool_misses}"
                )
            log(
                "info",
                f"stats | active={s.active} total={s.total} "
                f"up={s.up_bytes / 1024:.1f}KiB down={s.down_bytes / 1024:.1f}KiB "
                f"retry={s.retries} errors={s.errors}{pool_text}",
            )
            if (
                not self._idle_warned
                and s.total == 0
                and time.monotonic() - self._started_at > 90
            ):
                self._idle_warned = True
                log(
                    "warning",
                    "Telegram has not connected to the local proxy yet. "
                    "Open this link and enable the proxy: "
                    f"{self.config.telegram_link}",
                )
