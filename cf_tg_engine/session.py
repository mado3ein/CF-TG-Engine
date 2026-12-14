"""Worker session/token management.

One session token can authorize up to 128 concurrent lanes in the Worker.
Tokens are signed for five minutes, so this process refreshes them after four
minutes. Existing WebSockets remain valid after a refresh; only new lanes use
the newer token.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field

from .config import Config
from .log import log
from .protocol import SESSION_HELLO
from .transport import HttpError, TransportError, http_request


class SessionError(RuntimeError):
    pass


@dataclass(slots=True)
class Session:
    token: str
    expires_at: float
    next_sid: int = 1
    active: int = 0
    used: int = 0
    dead: bool = False

    def allocate(self) -> int:
        sid = self.next_sid
        if sid > 0xFFFFFF:
            raise SessionError("stream id space exhausted")
        self.next_sid += 1
        self.active += 1
        self.used += 1
        return sid


@dataclass(slots=True)
class SessionLease:
    session: Session
    sid: int
    released: bool = False
    _manager: "SessionManager | None" = field(default=None, repr=False)

    async def release(self) -> None:
        if self.released:
            return
        self.released = True
        if self._manager is not None:
            await self._manager.release(self.session)


class SessionManager:
    def __init__(self, config: Config) -> None:
        self.config = config
        self._current: Session | None = None
        self._lock = asyncio.Lock()
        self._used_cap = 3000  # Worker refuses a token after 4096 used stream ids.

    async def acquire(self) -> SessionLease:
        async with self._lock:
            now = time.monotonic()
            current = self._current
            if (
                current is not None
                and not current.dead
                and now < current.expires_at
                and current.active < self.config.max_lanes_per_session
                and current.used < self._used_cap
            ):
                session = current
            else:
                session = await self._create_session()
                self._current = session
            sid = session.allocate()
            return SessionLease(session=session, sid=sid, _manager=self)

    async def release(self, session: Session) -> None:
        async with self._lock:
            session.active = max(0, session.active - 1)

    async def invalidate(self, session: Session) -> None:
        async with self._lock:
            session.dead = True
            if self._current is session:
                self._current = None

    async def warm(self) -> None:
        """Keep a fresh token ready so a new lane never waits for a handshake.

        This also works as a lightweight end-to-end health probe: it goes
        through the same Worker path as real lanes.
        """
        async with self._lock:
            now = time.monotonic()
            current = self._current
            if (
                current is not None
                and not current.dead
                and now < current.expires_at - 30
            ):
                return
            try:
                session = await self._create_session()
            except SessionError as exc:
                log("warning", f"session refresh failed: {exc}")
                return
            self._current = session
            log("debug", "Worker session refreshed in the background")

    async def _create_session(self) -> Session:
        started = time.monotonic()
        response = None
        last_error: SessionError | None = None
        for attempt in range(2):
            try:
                response = await asyncio.wait_for(
                    http_request(
                        self.config,
                        "POST",
                        "/api/v1/session",
                        headers={
                            "Authorization": f"Bearer {self.config.worker_boot}",
                            "Content-Type": "application/octet-stream",
                        },
                        body=SESSION_HELLO,
                    ),
                    timeout=max(10.0, self.config.connect_timeout_seconds * 2),
                )
                break
            except asyncio.TimeoutError:
                last_error = SessionError("Worker session request timed out")
            except TransportError as exc:
                last_error = SessionError(f"cannot create Worker session: {exc}")
            if attempt == 0:
                log("warning", f"session request failed ({last_error}); retrying once")
                await asyncio.sleep(0.5)
        if response is None:
            raise last_error or SessionError("cannot create Worker session")

        if response.status != 200:
            raise SessionError(
                f"Worker rejected the session (HTTP {response.status} {response.reason})"
            )
        token = response.headers.get("x-session-token", "").strip()
        if not token:
            raise SessionError("Worker response has no X-Session-Token")
        if len(token) != 43:
            raise SessionError("Worker returned a malformed session token")
        if len(response.body) < 8 or response.body[0] != 17:
            raise SessionError("Worker returned a malformed session welcome frame")

        session = Session(
            token=token,
            expires_at=time.monotonic() + self.config.session_refresh_seconds,
        )
        log(
            "debug",
            f"new Worker session in {time.monotonic() - started:.2f}s "
            f"(token expires locally in {self.config.session_refresh_seconds:.0f}s)",
        )
        return session

    async def close(self) -> None:
        # Nothing to close on the Worker side: no extra session is created, and
        # each WebSocket closes its own lane. Keeping this method explicit makes
        # shutdown ordering clear.
        async with self._lock:
            self._current = None
