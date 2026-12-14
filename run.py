#!/usr/bin/env python
"""CF-TG-Engine command line entry point."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import os
import sys
import time

from cf_tg_engine.config import Config, ConfigError
from cf_tg_engine.decoy import DecoyError, DecoyInjector
from cf_tg_engine.log import configure, log
from cf_tg_engine.proxy import TelegramProxy
from cf_tg_engine.session import SessionError, SessionManager
from cf_tg_engine.transport import set_decoy_injector


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cf-tg-engine",
        description="Windows-only local MTProto proxy for CF-Workers-TGProxy",
    )
    parser.add_argument(
        "--config",
        default="config.json",
        help="path to config.json (default: ./config.json)",
    )
    parser.add_argument(
        "--print-link",
        action="store_true",
        help="print the Telegram proxy link and exit",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="validate config, start the decoy injector and test Worker authentication, then exit",
    )
    parser.add_argument(
        "--open-telegram",
        action="store_true",
        help="open the tg:// proxy link after the listener is ready (Windows)",
    )
    return parser


async def _refresh_loop(sessions: SessionManager, interval: float) -> None:
    while True:
        await asyncio.sleep(interval)
        try:
            await sessions.warm()
        except Exception as exc:  # noqa: BLE001 - a background task must not die
            log("warning", f"session refresh error: {exc!r}")


async def _decoy_stats_loop(injector, interval: float = 60.0) -> None:
    last = (0, 0, 0)
    while True:
        await asyncio.sleep(interval)
        stats = injector.stats
        current = (stats.decoys, stats.skipped, stats.errors)
        if current != last:
            log(
                "info",
                f"decoy | sent={stats.decoys} skipped={stats.skipped} "
                f"errors={stats.errors}",
            )
            last = current


async def _run(config: Config, *, check_only: bool, open_telegram: bool) -> int:
    sessions = SessionManager(config)
    proxy: TelegramProxy | None = None
    refresher: asyncio.Task | None = None
    injector = None
    started = time.monotonic()
    try:
        if config.transport.decoy_enabled:
            injector = DecoyInjector(
                host=config.worker_host,
                ports=config.transport.target_ips,
                sni=config.transport.decoy_sni,
                flags=config.transport.decoy_flags,
                seq_offset=config.transport.decoy_seq_offset,
            )
            injector.start()
            set_decoy_injector(injector)

        # Fail fast on a wrong BOOT, unreachable Worker, or broken transport.
        log("info", f"authenticating with {config.worker_host} ...")
        lease = await sessions.acquire()
        await lease.release()
        log("info", "Worker authentication succeeded")

        if check_only:
            log("info", "configuration and transport check passed")
            return 0

        proxy = TelegramProxy(config, sessions)
        await proxy.start()
        refresher = asyncio.create_task(
            _refresh_loop(sessions, 60.0), name="session-refresh"
        )
        if injector is not None:
            asyncio.create_task(
                _decoy_stats_loop(injector), name="decoy-stats"
            )
        if open_telegram and os.name == "nt":
            with contextlib.suppress(OSError):
                os.startfile(config.telegram_link)  # type: ignore[attr-defined]
        log(
            "info",
            "ready; configure Telegram Desktop with the proxy link above. "
            "Press Ctrl+C to stop.",
        )
        await proxy.serve_forever()
        return 0
    except (SessionError, ConfigError, OSError) as exc:
        log("error", str(exc))
        return 2
    except DecoyError as exc:
        log("error", f"wrong_seq decoy: {exc}")
        return 2
    except asyncio.CancelledError:
        return 0
    finally:
        if refresher is not None:
            refresher.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await refresher
        if proxy is not None:
            with contextlib.suppress(Exception):
                await proxy.stop()
        with contextlib.suppress(Exception):
            await sessions.close()
        if injector is not None:
            injector.stop()
            st = injector.stats
            log(
                "info",
                f"decoy stats: sent={st.decoys} skipped={st.skipped} errors={st.errors}",
            )
        log("info", f"stopped after {time.monotonic() - started:.1f}s")


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        config = Config.load(args.config)
    except ConfigError as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2

    configure(config.log_level, config.config_dir / "engine.log")
    log("info", "CF-TG-Engine 0.1.0  ·  creator: @iMoh4mm4D")
    log("info", f"worker: {config.worker_host}:{config.worker_port}")
    log("info", f"decoy: {'wrong_seq' if config.transport.decoy_enabled else 'off'}")

    if args.print_link:
        print(config.telegram_link)
        return 0

    try:
        return asyncio.run(
            _run(config, check_only=args.check, open_telegram=args.open_telegram)
        )
    except KeyboardInterrupt:
        log("info", "interrupted")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
