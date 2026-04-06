"""Centralized logging configuration with console and rotating file output."""

from __future__ import annotations

import io
import sys

# Force UTF-8 on Windows consoles to prevent Rich UnicodeEncodeError.
# Windows terminals default to cp1252 which cannot encode non-ASCII market names.
# errors="replace" ensures we never crash — worst case a character becomes "?".
if sys.platform == "win32":
    if hasattr(sys.stdout, "buffer"):
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "buffer"):
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path


_LOG_FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
_LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
_LOG_FILE = _LOG_DIR / "scout.log"
_MAX_BYTES = 5 * 1024 * 1024  # 5 MB
_BACKUP_COUNT = 3


class _WindowsSafeRotatingFileHandler(RotatingFileHandler):
    """RotatingFileHandler that skips rotation when the log file is locked.

    On Windows another process (e.g. a running scan) can hold an open handle
    on the log file, causing PermissionError when the handler tries to rename
    it during rollover.  Rather than crashing, we swallow the error and
    continue writing to the current file — the rotation will succeed on the
    next trigger once the lock is released.
    """

    def doRollover(self) -> None:  # type: ignore[override]
        try:
            super().doRollover()
        except PermissionError:
            # Lock held by another process — skip this rotation cycle silently.
            pass


def setup_logging(level: str = "INFO") -> logging.Logger:
    """Configure and return the root 'scout' logger.

    Sets up two handlers:
    - Console handler at the specified level (default INFO)
    - Rotating file handler at DEBUG level (logs/scout.log, 5MB, 3 backups)

    The logs/ directory is created automatically if it does not exist.

    Args:
        level: Logging level for console output. Defaults to "INFO".

    Returns:
        Configured logging.Logger instance for the 'scout' namespace.
    """
    _LOG_DIR.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger("scout")
    logger.setLevel(logging.DEBUG)

    # Avoid adding duplicate handlers on repeated calls
    if logger.handlers:
        return logger

    formatter = logging.Formatter(_LOG_FORMAT)

    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setLevel(getattr(logging, level.upper(), logging.INFO))
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # Rotating file handler (Windows-safe: skips rotation when file is locked)
    file_handler = _WindowsSafeRotatingFileHandler(
        _LOG_FILE,
        maxBytes=_MAX_BYTES,
        backupCount=_BACKUP_COUNT,
        encoding="utf-8",
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    return logger
