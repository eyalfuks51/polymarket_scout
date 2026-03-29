"""APScheduler-based daemon for unattended scheduled runs.

Provides foreground (blocking) and background (detached) scheduler modes
with PID file management, stale PID detection, and a separate log file.
"""

from __future__ import annotations

import asyncio
import datetime
import logging
import logging.handlers
import os
import signal
import subprocess
import sys
from pathlib import Path

PID_FILE = Path("data/scheduler.pid")
SCHEDULER_LOG = Path("logs/scheduler.log")

logger = logging.getLogger(__name__)


def _setup_scheduler_logging() -> None:
    """Configure logging for the scheduler daemon.

    Routes the 'scout' logger to logs/scheduler.log (5MB, 3 backups) instead
    of the default logs/scout.log, so daemon output doesn't mix with one-off
    CLI runs. Also sets the apscheduler logger to INFO level.
    """
    SCHEDULER_LOG.parent.mkdir(parents=True, exist_ok=True)

    scout_logger = logging.getLogger("scout")
    scout_logger.setLevel(logging.INFO)

    handler = logging.handlers.RotatingFileHandler(
        str(SCHEDULER_LOG),
        maxBytes=5 * 1024 * 1024,  # 5 MB
        backupCount=3,
    )
    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )
    handler.setFormatter(formatter)

    # Remove any existing handlers to avoid duplicate output
    scout_logger.handlers.clear()
    scout_logger.addHandler(handler)
    scout_logger.propagate = False

    # Set apscheduler to INFO so its job-run messages are captured
    logging.getLogger("apscheduler").setLevel(logging.INFO)


def _run_daily_sync() -> None:
    """Sync wrapper around run_daily_async() for APScheduler's thread pool.

    APScheduler calls this in a thread pool (blocking scheduler uses threads
    internally). asyncio.run() creates a fresh event loop each call, which
    is the correct pattern for async code called from sync threads.
    """
    from scout.cli.daily import run_daily_async

    logger.info("Scheduler triggered: starting daily pipeline run")
    try:
        stats = asyncio.run(run_daily_async())
        errors = stats.get("errors", 0)
        logger.info(
            "Daily pipeline complete — errors=%d, trades=%d, resolved=%d",
            errors,
            stats.get("trades", 0),
            stats.get("resolved", 0),
        )
    except Exception:
        logger.exception("Daily pipeline run failed with unhandled exception")


def _is_process_running(pid: int) -> bool:
    """Check whether a process with the given PID exists.

    Uses signal 0 (existence check) — does not send an actual signal.
    Returns True if the process exists, False if it does not.

    On Windows, PermissionError from os.kill means the process exists
    (we lack permission to signal it, but it's running).
    """
    try:
        os.kill(pid, 0)
        return True
    except PermissionError:
        # Windows: process exists but we can't signal it
        return True
    except OSError:
        # ProcessLookupError (Linux/Mac) or other OS error: process gone
        return False


def run_foreground(interval_hours: int) -> None:
    """Run the scheduler in the foreground (blocking).

    Starts immediately and repeats every ``interval_hours`` hours.
    Handles KeyboardInterrupt and SystemExit for clean shutdown.
    Writes a PID file for external status checks and removes it on exit.

    Args:
        interval_hours: How often to run the daily pipeline.
    """
    from apscheduler.schedulers.blocking import BlockingScheduler

    PID_FILE.parent.mkdir(parents=True, exist_ok=True)
    PID_FILE.write_text(str(os.getpid()))

    scheduler = BlockingScheduler()
    scheduler.add_job(
        _run_daily_sync,
        "interval",
        hours=interval_hours,
        next_run_time=datetime.datetime.now(),
    )

    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("Scheduler shutting down")
        scheduler.shutdown(wait=False)
    finally:
        if PID_FILE.exists():
            PID_FILE.unlink(missing_ok=True)


def start_detached(interval_hours: int) -> tuple[bool, str]:
    """Launch the scheduler as a background (detached) process.

    Checks for a running instance via PID file. Cleans up stale PID files
    (process no longer alive). Launches a new process with start_new_session=True
    so it survives terminal closure. Writes the new PID to data/scheduler.pid.

    Args:
        interval_hours: Passed via SCOUT_RUN_INTERVAL env var to the child.

    Returns:
        Tuple of (success: bool, message: str).
    """
    if PID_FILE.exists():
        try:
            pid = int(PID_FILE.read_text().strip())
            if _is_process_running(pid):
                return False, f"Scheduler already running (PID {pid})"
            # Stale PID file — process is gone
            logger.warning("Stale PID file found (PID %d not running); cleaning up", pid)
            PID_FILE.unlink(missing_ok=True)
        except (ValueError, OSError):
            PID_FILE.unlink(missing_ok=True)

    PID_FILE.parent.mkdir(parents=True, exist_ok=True)
    SCHEDULER_LOG.parent.mkdir(parents=True, exist_ok=True)

    env = os.environ.copy()
    env["SCOUT_RUN_INTERVAL"] = str(interval_hours)

    log_file = open(str(SCHEDULER_LOG), "a")  # noqa: SIM115 — kept open for lifetime of proc
    proc = subprocess.Popen(
        [sys.executable, "-m", "scout.cli.bridge", "scheduler", "start"],
        stdout=log_file,
        stderr=subprocess.STDOUT,
        start_new_session=True,
        env=env,
    )

    PID_FILE.write_text(str(proc.pid))
    return True, f"Scheduler started (PID {proc.pid})"


def stop_daemon() -> tuple[bool, str]:
    """Stop the background scheduler by reading the PID file and sending SIGTERM.

    Cleans up the PID file regardless of whether the signal succeeded.

    Returns:
        Tuple of (success: bool, message: str).
    """
    if not PID_FILE.exists():
        return False, "Scheduler is not running (no PID file found)"

    try:
        pid = int(PID_FILE.read_text().strip())
    except (ValueError, OSError) as exc:
        PID_FILE.unlink(missing_ok=True)
        return False, f"Could not read PID file: {exc}"

    try:
        os.kill(pid, signal.SIGTERM)
        PID_FILE.unlink(missing_ok=True)
        return True, f"Scheduler stopped (PID {pid})"
    except ProcessLookupError:
        PID_FILE.unlink(missing_ok=True)
        return False, f"Process {pid} not found (stale PID file cleaned up)"
    except OSError as exc:
        return False, f"Failed to stop scheduler: {exc}"


def get_status() -> str:
    """Return a human-readable status string for the scheduler.

    Checks whether the PID file exists and whether the recorded process
    is actually alive. Cleans up stale PID files transparently.

    Returns:
        A descriptive status string.
    """
    if not PID_FILE.exists():
        return "Scheduler is not running"

    try:
        pid = int(PID_FILE.read_text().strip())
    except (ValueError, OSError):
        PID_FILE.unlink(missing_ok=True)
        return "Scheduler is not running (corrupt PID file cleaned up)"

    if _is_process_running(pid):
        return f"Scheduler is running (PID {pid})"

    PID_FILE.unlink(missing_ok=True)
    return "Scheduler is not running (stale PID file cleaned up)"
