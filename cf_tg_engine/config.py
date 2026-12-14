"""Configuration loading and validation."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .decoy import DecoyError, parse_flags

_SECRET_RE = re.compile(r"^(?:(?:dd|ee|ef))?[0-9a-f]{32}$", re.IGNORECASE)
_HOST_RE = re.compile(r"^[a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?$", re.IGNORECASE)


class ConfigError(ValueError):
    pass


@dataclass(slots=True)
class TransportConfig:
    # Endpoints the engine dials directly. Empty means "resolve worker_host".
    target_ips: list[str] = field(default_factory=list)
    # Native wrong_seq decoy: clone the outbound ClientHello, rewrite its SNI to
    # a whitelisted domain and send the clone behind the real sequence space so
    # only the middlebox parses it.
    decoy_enabled: bool = True
    decoy_sni: str = "auth.vercel.com"
    decoy_flags: str = "psh,ack"
    decoy_seq_offset: int = 0x8000


@dataclass(slots=True)
class Config:
    worker_host: str
    worker_boot: str
    worker_secret: str
    worker_port: int = 443
    listen_host: str = "127.0.0.1"
    listen_port: int = 8443
    transport: TransportConfig = field(default_factory=TransportConfig)
    session_refresh_seconds: float = 240.0
    max_lanes_per_session: int = 100
    connect_timeout_seconds: float = 12.0
    ws_ping_seconds: float = 20.0
    ws_idle_timeout_seconds: float = 0.0
    # Pre-opened Worker lanes. Telegram abandons a proxy connection that does
    # not answer within about a second; a warm lane removes the Cloudflare
    # TLS/WebSocket handshake from that budget. 0 disables the pool.
    lane_pool_size: int = 0
    lane_pool_ttl_seconds: float = 40.0
    log_level: str = "info"
    config_path: Path | None = None

    @property
    def worker_key(self) -> str:
        """The 16-byte AES key as hex, without the dd/ee/ef tag."""
        value = self.worker_secret.strip().lower()
        return value[-32:]

    @property
    def mtproto_secret(self) -> str:
        """Secret Telegram Desktop should use for the local MTProto proxy.

        Always use the `dd` transport tag. The Worker only uses the final 32
        hexadecimal characters as the AES key, so changing the tag does not
        change the stream key.
        """
        return "dd" + self.worker_key

    @property
    def telegram_link(self) -> str:
        host = self.listen_host
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"
        return (
            f"tg://proxy?server={host}&port={self.listen_port}"
            f"&secret={self.mtproto_secret}"
        )

    @property
    def config_dir(self) -> Path:
        return self.config_path.parent if self.config_path else Path.cwd()

    @classmethod
    def load(cls, path: str | Path) -> "Config":
        config_path = Path(path).expanduser().resolve()
        try:
            raw = json.loads(config_path.read_text(encoding="utf-8-sig"))
        except FileNotFoundError as exc:
            raise ConfigError(f"config file not found: {config_path}") from exc
        except json.JSONDecodeError as exc:
            raise ConfigError(f"invalid JSON in {config_path}: {exc}") from exc
        if not isinstance(raw, dict):
            raise ConfigError("config root must be a JSON object")
        cfg = cls._from_mapping(raw)
        cfg.config_path = config_path
        # Optional override file tracked in git: CF-TG-Engine/transport_targets.json
        try:
            targets_path = config_path.parent / "transport_targets.json"
            if targets_path.is_file():
                t_raw = json.loads(targets_path.read_text(encoding="utf-8-sig"))
                if isinstance(t_raw, dict) and "target_ips" in t_raw:
                    ips = [
                        str(x).strip()
                        for x in (t_raw.get("target_ips") or [])
                        if str(x).strip()
                    ]
                    if ips:
                        cfg.transport.target_ips = ips
        except (OSError, json.JSONDecodeError):
            pass
        cfg.validate()
        return cfg

    @classmethod
    def _from_mapping(cls, raw: dict[str, Any]) -> "Config":
        transport_raw = raw.get("transport") or {}
        if not isinstance(transport_raw, dict):
            raise ConfigError("transport must be an object")
        transport = TransportConfig(
            target_ips=[
                str(x).strip()
                for x in (transport_raw.get("target_ips") or [])
                if str(x).strip()
            ],
            decoy_enabled=bool(transport_raw.get("decoy_enabled", True)),
            decoy_sni=str(transport_raw.get("decoy_sni", "auth.vercel.com")).strip(),
            decoy_flags=str(transport_raw.get("decoy_flags", "psh,ack")).strip(),
            decoy_seq_offset=int(transport_raw.get("decoy_seq_offset", 0x8000)),
        )
        return cls(
            worker_host=str(raw.get("worker_host", "")).strip(),
            worker_port=int(raw.get("worker_port", 443)),
            worker_boot=str(raw.get("worker_boot", "")).strip(),
            worker_secret=str(raw.get("worker_secret", "")).strip(),
            listen_host=str(raw.get("listen_host", "127.0.0.1")).strip(),
            listen_port=int(raw.get("listen_port", 8443)),
            transport=transport,
            session_refresh_seconds=float(raw.get("session_refresh_seconds", 240)),
            max_lanes_per_session=int(raw.get("max_lanes_per_session", 100)),
            connect_timeout_seconds=float(raw.get("connect_timeout_seconds", 12)),
            ws_ping_seconds=float(raw.get("ws_ping_seconds", 20)),
            ws_idle_timeout_seconds=float(raw.get("ws_idle_timeout_seconds", 0)),
            lane_pool_size=int(raw.get("lane_pool_size", 0)),
            lane_pool_ttl_seconds=float(raw.get("lane_pool_ttl_seconds", 40)),
            log_level=str(raw.get("log_level", "info")).strip().lower(),
        )

    def validate(self) -> None:
        host = self.worker_host
        if host.startswith(("http://", "https://")) or "/" in host or not host:
            raise ConfigError("worker_host must be a bare hostname, without a scheme or path")
        if not _HOST_RE.match(host) or "." not in host:
            raise ConfigError(f"invalid worker_host: {host!r}")
        if not 1 <= self.worker_port <= 65535:
            raise ConfigError("worker_port is out of range")
        if not _SECRET_RE.match(self.worker_secret.strip()):
            raise ConfigError("worker_secret must be 32 hex chars, optionally prefixed with dd/ee/ef")
        if not self.worker_boot:
            raise ConfigError("worker_boot is required")
        if any(not 0x21 <= ord(char) <= 0x7E for char in self.worker_boot):
            raise ConfigError("worker_boot must contain visible ASCII characters only")
        if not 1 <= self.listen_port <= 65535:
            raise ConfigError("listen_port is out of range")
        if self.listen_host not in {"127.0.0.1", "localhost", "::1"}:
            raise ConfigError("listen_host must stay on loopback")
        if self.transport.decoy_enabled:
            if (
                not _HOST_RE.match(self.transport.decoy_sni)
                or "." not in self.transport.decoy_sni
            ):
                raise ConfigError("transport.decoy_sni must be a domain name")
            try:
                parse_flags(self.transport.decoy_flags)
            except DecoyError as exc:
                raise ConfigError(f"transport.decoy_flags: {exc}") from exc
            if not 2048 <= self.transport.decoy_seq_offset <= 0xFFFF:
                raise ConfigError(
                    "transport.decoy_seq_offset must be between 2048 and 65535"
                )
        if not 30 <= self.session_refresh_seconds <= 290:
            raise ConfigError("session_refresh_seconds must be between 30 and 290")
        if not 1 <= self.max_lanes_per_session <= 120:
            raise ConfigError("max_lanes_per_session must be between 1 and 120")
        if self.connect_timeout_seconds <= 0:
            raise ConfigError("connect_timeout_seconds must be positive")
        if self.ws_ping_seconds < 0 or self.ws_idle_timeout_seconds < 0:
            raise ConfigError("WebSocket timers cannot be negative")
        if not 0 <= self.lane_pool_size <= 32:
            raise ConfigError("lane_pool_size must be between 0 and 32")
        if not 5 <= self.lane_pool_ttl_seconds <= 120:
            raise ConfigError("lane_pool_ttl_seconds must be between 5 and 120")
        if self.log_level not in {"debug", "info", "warning", "error"}:
            raise ConfigError("log_level must be debug/info/warning/error")
