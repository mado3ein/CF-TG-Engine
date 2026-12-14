"""Small dependency-free logger."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

_LEVELS = {"debug": 10, "info": 20, "warning": 30, "error": 40}
_current = 20
_file: Path | None = None
_MAX_LOG_BYTES = 5 * 1024 * 1024


def configure(level: str, path: str | Path | None = None) -> None:
    global _current, _file
    _current = _LEVELS.get(level.lower(), 20)
    _file = None
    if path is None:
        return
    target = Path(path)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and target.stat().st_size > _MAX_LOG_BYTES:
            backup = target.with_suffix(target.suffix + ".1")
            if backup.exists():
                backup.unlink()
            os.replace(target, backup)
        target.touch(exist_ok=True)
        _file = target
    except OSError:
        _file = None


def log(level: str, message: str) -> None:
    if _LEVELS.get(level.lower(), 20) < _current:
        return
    stamp = time.strftime("%H:%M:%S")
    line = f"{stamp} {level.upper():<7} {message}"
    stream = sys.stderr if level.lower() in {"warning", "error"} else sys.stdout
    # pythonw.exe has no console, so stdout/stderr are None there. The file
    # handler below still records everything.
    if stream is not None:
        print(line, file=stream, flush=True)
    if _file is not None:
        try:
            with _file.open("a", encoding="utf-8") as handle:
                handle.write(time.strftime("%Y-%m-%d ") + line + "\n")
        except OSError:
            pass
