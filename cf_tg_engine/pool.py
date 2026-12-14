"""Pre-opened Worker lanes.

Telegram Desktop gives a new proxy connection roughly one second to produce the
first byte before it closes it and retries. Opening the TLS + WebSocket leg to
Cloudflare takes about half of that budget on an Iranian link, so lanes are
opened ahead of time and handed to new Telegram connections instantly. The
Worker only dials Telegram's KWS when the first data frame arrives, so an idle
pooled lane costs one WebSocket and no KWS session.

Pooled lanes are short lived on purpose: Cloudflare closes WebSockets that have
been quiet for a few minutes, and a stale lane would waste a Telegram attempt.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field

from .config import Config
from .log import log
from .protocol import TYPE_OPEN, encode_frame
from .session import SessionError, SessionLease, SessionManager
from .transport import (
    HttpError,
    TransportError,
    WebSocket,
    WebSocketClosed,
    open_websocket,
)

_AUTH_RETRY_STATUSES = {401, 403, 404, 409, 410, 429, 500, 503}


@dataclass(slots=True)
class PooledLane:
    lease: SessionLease
    ws: WebSocket
    created: float
    monitor: asyncio.Task | None = None
    alive: bool = True
    pending: list[bytes] = field(default_factory=list)


class LanePool:
    def __init__(self, config: Config, sessions: SessionManager) -> None:
        self.config = config
        self.sessions = sessions
        self.size = config.lane_pool_size
        self.ttl = config.lane_pool_ttl_seconds
        self._ready: list[PooledLane] = []
        self._lock = asyncio.Lock()
        self._tasks: set[asyncio.Task] = set()
        self._refill: asyncio.Task | None = None
        self._closing = False

    async def start(self) -> None:
        if self.size <= 0:
            return
        self._refill = asyncio.create_task(self._refill_loop(), name="lane-pool")
        log("info", f"lane pool enabled ({self.size} lanes, ttl {self.ttl:.0f}s)")

    @property
    def ready(self) -> int:
        return len(self._ready)

    async def stop(self) -> None:
        self._closing = True
        if self._refill is not None:
            self._refill.cancel()
            await asyncio.gather(self._refill, return_exceptions=True)
            self._refill = None
        for task in list(self._tasks):
            task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        async with self._lock:
            ready = self._ready
            self._ready = []
        for item in ready:
            await self._discard(item)

    async def take(self) -> tuple[SessionLease, WebSocket, list[bytes]] | None:
        """Remove one ready lane, or return None when the pool is empty.

        The caller owns the lane after this point: it must close the WebSocket
        and release the lease exactly like a lane opened on demand.
        """
        if self.size <= 0:
            return None
        stale: list[PooledLane] = []
        chosen: PooledLane | None = None
        async with self._lock:
            while self._ready:
                item = self._ready.pop(0)
                if (
                    item.alive
                    and not item.ws.closed
                    and time.monotonic() - item.created <= self.ttl
                ):
                    chosen = item
                    break
                stale.append(item)
        for item in stale:
            await self._discard(item)
        if chosen is None:
            return None
        await self._disarm(chosen)
        log(
            "debug",
            f"lane pool hit (sid={chosen.lease.sid}, "
            f"age {time.monotonic() - chosen.created:.1f}s)",
        )
        return chosen.lease, chosen.ws, chosen.pending

    async def _refill_loop(self) -> None:
        while not self._closing:
            try:
                await self._sweep()
                missing = self.size - len(self._ready) - len(self._tasks)
                for _ in range(max(0, missing)):
                    task = asyncio.create_task(
                        self._open_one(), name="lane-pool-open"
                    )
                    self._tasks.add(task)
                    task.add_done_callback(self._tasks.discard)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - the pool must never die
                log("debug", f"lane pool refill error: {exc!r}")
            await asyncio.sleep(0.5)

    async def _sweep(self) -> None:
        now = time.monotonic()
        stale: list[PooledLane] = []
        async with self._lock:
            keep: list[PooledLane] = []
            for item in self._ready:
                if (
                    item.alive
                    and not item.ws.closed
                    and now - item.created <= self.ttl
                ):
                    keep.append(item)
                else:
                    stale.append(item)
            self._ready = keep
        for item in stale:
            await self._discard(item)

    async def _open_one(self) -> None:
        lease: SessionLease | None = None
        ws: WebSocket | None = None
        try:
            lease = await self.sessions.acquire()
            protocol = f"tproxy-lane-v1.{lease.session.token}.{lease.sid}"
            ws = await open_websocket(self.config, "/api/v1/ws", protocol)
            await ws.send_binary(encode_frame(TYPE_OPEN, lease.sid))
            item = PooledLane(lease=lease, ws=ws, created=time.monotonic())
            item.monitor = asyncio.create_task(
                self._monitor(item), name="lane-pool-monitor"
            )
            if self._closing:
                await self._discard(item)
                return
            async with self._lock:
                self._ready.append(item)
        except asyncio.CancelledError:
            if ws is not None:
                await _safe_close(ws)
            if lease is not None:
                await lease.release()
            raise
        except HttpError as exc:
            if ws is not None:
                await _safe_close(ws)
            if lease is not None:
                if exc.status in _AUTH_RETRY_STATUSES:
                    await self.sessions.invalidate(lease.session)
                await lease.release()
            log("debug", f"lane pool: Worker refused lane (HTTP {exc.status})")
            await asyncio.sleep(1.0)
        except (SessionError, TransportError, OSError) as exc:
            if ws is not None:
                await _safe_close(ws)
            if lease is not None:
                await lease.release()
            log("debug", f"lane pool: cannot pre-open lane ({exc})")
            await asyncio.sleep(1.0)

    async def _monitor(self, item: PooledLane) -> None:
        """Read pongs and detect a dead WebSocket while the lane is pooled."""
        interval = max(5.0, self.config.ws_ping_seconds or 20.0)
        try:
            while True:
                try:
                    packet = await asyncio.wait_for(
                        item.ws.recv_binary(), timeout=interval
                    )
                except asyncio.TimeoutError:
                    await item.ws.ping()
                    continue
                # A pooled lane should stay silent until Telegram data flows.
                # Keep anything that does arrive so the handoff does not lose it.
                item.pending.append(packet)
        except asyncio.CancelledError:
            raise
        except (WebSocketClosed, TransportError, OSError):
            item.alive = False

    async def _disarm(self, item: PooledLane) -> None:
        monitor = item.monitor
        item.monitor = None
        if monitor is None:
            return
        monitor.cancel()
        await asyncio.gather(monitor, return_exceptions=True)

    async def _discard(self, item: PooledLane) -> None:
        item.alive = False
        await self._disarm(item)
        await _safe_close(item.ws)
        await item.lease.release()


async def _safe_close(ws: WebSocket) -> None:
    try:
        await ws.close()
    except (OSError, TransportError, asyncio.CancelledError):
        pass
