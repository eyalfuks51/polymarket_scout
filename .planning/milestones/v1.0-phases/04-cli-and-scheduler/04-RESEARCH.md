# Phase 4: CLI and Scheduler - Research

**Researched:** 2026-03-29
**Domain:** Click CLI, Rich terminal output, APScheduler 3.x, python-telegram-bot, python-dotenv write API
**Confidence:** HIGH

---

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Scan Output & Display**
- Rich table (via `rich` library) as default output for `scout scan`
- `--json` flag for machine-readable JSON output (piping to jq, monitoring)
- Summary row per market: question (truncated), YES price, edge, volume, liquidity, hours to expiry
- Footer line with summary counts only: "X markets found | Y scanned | Z filtered"
- No per-filter breakdown in output

**Daily Pipeline Flow**
- Continue-and-report on partial failures: if analysis fails, still run portfolio updates and notifications for existing positions. Log errors, include failure count in summary.
- Rich summary panel at end of each run showing: markets scanned, new recommendations, trades executed, positions updated, markets resolved, balance, day P&L, errors
- Both individual subcommands AND full daily command:
  - `scout scan` — scan + filter + display results
  - `scout trade` — execute paper trades for passing recommendations
  - `scout update-portfolio` — mark-to-market + check resolutions + take snapshot
  - `scout run-daily` — all stages in sequence (scan → trade → update → notify)
- Extend existing Click group in `scout/cli/bridge.py` (single `scout` entry point)
- Requirements specify `scripts/scan_markets.py` and `scripts/run_daily.py` — implement as thin wrapper scripts that invoke the Click subcommands

**Scheduling Approach**
- APScheduler 3.x persistent daemon via `scout scheduler start`
- Subcommands: `scout scheduler start` (foreground), `scout scheduler start -d` (background/detached), `scout scheduler stop`, `scout scheduler status`
- Default interval: every 6 hours (configurable via SCOUT_RUN_INTERVAL env var)
- Separate log file: `logs/scheduler.log` (rotating) for scheduler runs, existing `logs/scout.log` for one-off CLI runs

**Telegram Setup**
- Interactive wizard via `scout setup-telegram`: enter bot token → validate with Telegram API → enter chat ID or auto-detect via /start → send test message → save to .env
- Notifications on-by-default: if TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set in .env, notifications are sent automatically during `run-daily`. Skip silently if not configured.
- No separate enable/disable toggle — presence of credentials = enabled

### Claude's Discretion
- Exact Rich table styling and column widths
- APScheduler job store configuration (memory vs file-based)
- Background daemon implementation (subprocess, nohup, or PID file)
- How `scout scheduler stop` finds and terminates the daemon process
- Error retry strategy within individual pipeline stages

### Deferred Ideas (OUT OF SCOPE)
None — discussion stayed within phase scope
</user_constraints>

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| CLI-01 | `scripts/scan_markets.py` performs one-off market scan and displays results | Thin wrapper calling `subprocess.run(["scout", "scan"])` or `from scout.cli.bridge import cli; cli(["scan"])` — Click's `standalone_mode=False` allows programmatic invocation |
| CLI-02 | `scripts/run_daily.py` runs full pipeline: scan → filter → enrich → analyze → recommend → paper trade → update P&L → send notifications | Thin wrapper calling `scout run-daily` Click subcommand; `run_analysis()` in `scout.analysis.pipeline` is the existing Phase 4 entry point |
| CLI-03 | `scripts/setup_telegram.py` configures Telegram bot token and chat ID | `scout setup-telegram` wizard: validate via `GET https://api.telegram.org/bot{TOKEN}/getMe` with httpx, persist with `python-dotenv` `set_key()` |
</phase_requirements>

---

## Summary

Phase 4 builds the operator-facing surface of the system: Click subcommands that invoke the already-complete analysis/trading/portfolio machinery, a Rich-formatted display layer, an APScheduler-based daemon for unattended runs, and a Telegram bot setup wizard. All core business logic (analysis pipeline, paper trading, portfolio management) is already implemented in Phases 1-3. This phase is almost entirely wiring and presentation.

The `scout` CLI entry point already exists in `scout/cli/bridge.py` and is registered via `pyproject.toml`'s `[project.scripts]`. The `run_analysis()` function in `scout.analysis.pipeline` was explicitly designed as the Phase 4 entry point. `PaperTradeExecutor.execute_trades()` and `PortfolioManager` are ready for direct invocation. The phase adds three categories of new code: (1) Click subcommands wired to existing machinery, (2) a Rich display layer (Table for scan results, Panel for run-daily summary), and (3) an APScheduler daemon with PID-file-based start/stop/status.

**Primary recommendation:** Add new Click subcommands directly to `scout/cli/bridge.py` (or split into `scout/cli/commands.py` and import), use `BlockingScheduler` with an interval trigger for `scout scheduler start` (foreground) and `subprocess.Popen` + PID file for `-d` detached mode, and use a bare `httpx.get` call (project already has httpx) to validate the Telegram token — no python-telegram-bot dependency needed for setup-telegram alone.

---

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| click | >=8.0 (8.3.1 in lock) | CLI group/subcommands | Already installed; existing `cli` group in bridge.py |
| rich | >=13.0 (14.3.3 latest) | Table display, Panel summary | Industry standard for Python terminal UI; no alternatives considered per locked decision |
| apscheduler | >=3.10,<4.0 | Persistent interval scheduler daemon | 3.x is production-stable (3.11.2); 4.x is alpha — locked decision |
| python-dotenv | >=1.0 (already installed) | Read/write .env for Telegram credentials | Already in pyproject.toml; `set_key()` API writes targeted key updates |

### Supporting
| Library | Purpose | When to Use |
|---------|---------|-------------|
| httpx | Telegram token validation via `GET /getMe` | Already installed (>=0.27,<0.29); use directly rather than adding python-telegram-bot just for setup wizard |
| asyncio (stdlib) | Bridge between sync Click commands and async pipeline | `asyncio.run()` called inside each Click command body |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| bare httpx for Telegram validation | python-telegram-bot | PTB adds a heavy dependency (requires httpx pin >=0.27,<0.29 which matches existing constraint, but adds ~5MB and async complexity) just for a one-time setup wizard call — bare httpx is simpler |
| BlockingScheduler + subprocess + PID file | python-daemon + daemonize | python-daemon is Unix-only, adds dependency; subprocess + PID file works cross-platform (INFRA-06) |
| APScheduler memory job store | APScheduler SQLAlchemy job store | SQLAlchemy job store requires separate SQLite DB or sharing tables — memory store is correct for a single-process scheduler that just runs one job on a fixed interval |

### Installation
```bash
uv add "rich>=13.0" "apscheduler>=3.10,<4.0"
```

Note: `click` and `python-dotenv` are already in `pyproject.toml`. `httpx` is already installed.

---

## Architecture Patterns

### Recommended Project Structure
```
scout/
├── cli/
│   ├── __init__.py
│   ├── bridge.py        # existing: export-candidates, import-recommendations; EXTEND with new commands
│   └── scheduler.py     # NEW: scheduler subgroup (start/stop/status) + APScheduler logic
├── display/             # NEW (optional): Rich table/panel helpers, separated for testability
│   ├── __init__.py
│   └── tables.py        # build_scan_table(), build_daily_summary_panel()
scripts/
├── scan_markets.py      # thin wrapper: calls `scout scan`
├── run_daily.py         # thin wrapper: calls `scout run-daily`
└── setup_telegram.py    # thin wrapper: calls `scout setup-telegram`
logs/
├── scout.log            # existing: one-off CLI runs
└── scheduler.log        # NEW: scheduler daemon runs (RotatingFileHandler)
data/
└── scheduler.pid        # NEW: PID file for background daemon process tracking
```

### Pattern 1: Adding Subcommands to Existing Click Group

The existing `cli` group in `bridge.py` accepts commands via `@cli.command()`. Add new commands in the same file or import them from a new module and register with `cli.add_command()`.

**Nested subgroup pattern** (for `scout scheduler start/stop/status`):

```python
# Source: Click 8.3.x docs — Commands and Groups
@cli.group("scheduler")
def scheduler_group() -> None:
    """Manage the background scheduler daemon."""

@scheduler_group.command("start")
@click.option("-d", "--detach", is_flag=True, help="Run in background.")
def scheduler_start(detach: bool) -> None:
    ...

@scheduler_group.command("stop")
def scheduler_stop() -> None:
    ...
```

Invoked as `scout scheduler start`, `scout scheduler start -d`, `scout scheduler stop`.

### Pattern 2: Calling Async Pipeline from Sync Click Commands

Click is synchronous; the analysis pipeline is `async`. Use `asyncio.run()` inside each Click command body.

```python
import asyncio
from scout.analysis.pipeline import run_analysis

@cli.command("run-daily")
def run_daily() -> None:
    """Run full pipeline: scan → trade → update → notify."""
    setup_logging()
    results = asyncio.run(_run_daily_async())
    # display Rich summary panel from results
```

The `asyncio.run()` call creates a new event loop each time — this is correct for CLI entry points and matches the existing `ClaudeRunner` pattern (`asyncio.run_in_executor`).

### Pattern 3: APScheduler BlockingScheduler (Foreground)

For `scout scheduler start` (no `-d` flag):

```python
# Source: APScheduler 3.x userguide, betterstack.com guide
from apscheduler.schedulers.blocking import BlockingScheduler
import logging

logging.getLogger("apscheduler").setLevel(logging.INFO)

scheduler = BlockingScheduler()
interval_hours = int(os.environ.get("SCOUT_RUN_INTERVAL", "6"))
scheduler.add_job(
    _run_daily_sync,       # wrapper that calls asyncio.run(run_daily_async())
    "interval",
    hours=interval_hours,
    next_run_time=datetime.datetime.now(),  # run immediately on start
)
try:
    scheduler.start()
except (KeyboardInterrupt, SystemExit):
    scheduler.shutdown()
```

Key: `next_run_time=datetime.datetime.now()` runs the job immediately at start, then on the configured interval.

### Pattern 4: Background Daemon via subprocess + PID File

For `scout scheduler start -d`:

```python
import subprocess
import sys
from pathlib import Path

PID_FILE = Path("data/scheduler.pid")

def start_detached() -> None:
    if PID_FILE.exists():
        click.echo("Scheduler already running (pid file exists).")
        return
    # Re-invoke self without -d flag
    proc = subprocess.Popen(
        [sys.executable, "-m", "scout.cli.bridge", "scheduler", "start"],
        stdout=open("logs/scheduler.log", "a"),
        stderr=subprocess.STDOUT,
        start_new_session=True,   # detach from terminal on Unix
    )
    PID_FILE.write_text(str(proc.pid))
    click.echo(f"Scheduler started (PID {proc.pid})")

def stop_scheduler() -> None:
    if not PID_FILE.exists():
        click.echo("No scheduler running.")
        return
    import signal
    pid = int(PID_FILE.read_text())
    try:
        os.kill(pid, signal.SIGTERM)
        PID_FILE.unlink()
        click.echo(f"Scheduler stopped (PID {pid})")
    except ProcessLookupError:
        PID_FILE.unlink()
        click.echo("Scheduler was not running (stale PID file removed).")
```

On Windows, `start_new_session=True` detaches from the console. `SIGTERM` is supported on Windows since Python 3.8+.

### Pattern 5: Rich Table for `scout scan`

```python
# Source: Rich 14.x docs — Tables, calmcode.io Rich course
from rich.console import Console
from rich.table import Table

def build_scan_table(recommendations: list[dict]) -> Table:
    table = Table(
        title="Scout Scan Results",
        show_footer=True,
        caption=f"{len(recommendations)} markets found",
    )
    table.add_column("Question", style="cyan", no_wrap=False, max_width=50)
    table.add_column("YES Price", justify="right", style="magenta", footer="")
    table.add_column("Edge", justify="right", style="green", footer="")
    table.add_column("Volume 24h", justify="right", footer="")
    table.add_column("Liquidity", justify="right", footer="")
    table.add_column("Hrs to Expiry", justify="right", footer="")

    for rec in recommendations:
        table.add_row(
            rec["question"][:50],
            f"{rec['market_price']:.3f}",
            f"{rec['edge']:+.3f}",
            f"${rec.get('volume_24h', 0):,.0f}",
            f"${rec.get('liquidity', 0):,.0f}",
            f"{rec.get('hours_to_expiry', 0):.1f}",
        )
    return table

console = Console()
console.print(table)
```

### Pattern 6: Rich Panel for run-daily Summary

```python
# Source: Rich 14.x docs — Panel
from rich.panel import Panel
from rich.text import Text

def build_daily_summary(stats: dict) -> Panel:
    text = Text()
    text.append(f"Markets scanned: {stats['scanned']}\n")
    text.append(f"New recommendations: {stats['recommendations']}\n")
    text.append(f"Trades executed: {stats['trades']}\n")
    text.append(f"Positions updated: {stats['positions_updated']}\n")
    text.append(f"Markets resolved: {stats['resolved']}\n")
    text.append(f"Balance: ${stats['balance']:.2f}\n")
    text.append(f"Day P&L: {stats['day_pnl']:+.2f}\n")
    if stats['errors']:
        text.append(f"Errors: {stats['errors']}", style="bold red")
    return Panel(text, title="Daily Run Summary", border_style="blue")
```

### Pattern 7: Telegram Token Validation (no extra dependency)

```python
# Source: Telegram Bot API docs — https://core.telegram.org/bots/api#getme
import httpx

async def validate_telegram_token(token: str) -> dict | None:
    """Validate bot token via getMe. Returns bot info dict or None."""
    url = f"https://api.telegram.org/bot{token}/getMe"
    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.get(url)
        if response.status_code == 200:
            data = response.json()
            if data.get("ok"):
                return data["result"]
    return None
```

### Pattern 8: Writing to .env via python-dotenv set_key

```python
# Source: python-dotenv source — dotenv.main.set_key
# set_key performs a targeted in-place update, preserving comments and other keys
from dotenv import set_key
from pathlib import Path

env_path = Path(".env")
set_key(str(env_path), "TELEGRAM_BOT_TOKEN", token)
set_key(str(env_path), "TELEGRAM_CHAT_ID", chat_id)
```

`set_key(dotenv_path, key_to_set, value_to_set)` — modifies only the affected lines without re-writing the entire file.

### Pattern 9: Thin Wrapper Scripts

```python
# scripts/scan_markets.py
"""Thin wrapper: delegates to `scout scan` Click subcommand."""
import subprocess
import sys

if __name__ == "__main__":
    sys.exit(subprocess.call(["scout", "scan"] + sys.argv[1:]))
```

```python
# scripts/run_daily.py
"""Thin wrapper: delegates to `scout run-daily` Click subcommand."""
import subprocess
import sys

if __name__ == "__main__":
    sys.exit(subprocess.call(["scout", "run-daily"] + sys.argv[1:]))
```

### Anti-Patterns to Avoid
- **Calling `asyncio.run()` inside an already-running event loop:** `run_analysis()` and portfolio async methods must only be called from a sync Click context via `asyncio.run()`, never nested inside another `asyncio.run()` or inside an `async def`.
- **Using APScheduler 4.x (alpha):** 4.x has a completely different API. Pin `<4.0`.
- **Sharing an APScheduler SQLAlchemy job store with the application SQLite DB:** This will cause WAL-mode locking conflicts. Use separate file or memory store.
- **Using `click.echo()` for table output when Rich is active:** Mix of Rich console and plain echo can break formatting. Use `Console().print()` consistently for structured output.
- **Creating the `scheduler` group as a separate top-level Click group:** It must be a subgroup of the existing `cli` group in `bridge.py` so the `scout` entry point works (`scout scheduler start`, not `scheduler start`).

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Terminal tables and panels | Custom string formatting with `\t` and `─` | `rich.table.Table` + `rich.panel.Panel` | Column alignment, wrapping, Unicode box characters, color support — all edge cases |
| Interval scheduling | `while True: time.sleep(6*3600); run()` | APScheduler BlockingScheduler | Handles missed jobs, jitter, graceful shutdown, logging integration |
| Writing .env files | Manual file open/write/replace | `python-dotenv set_key()` | Preserves comments and existing keys; handles quoting edge cases |
| Telegram token format validation | Regex check on token string | `GET /getMe` HTTP call | Token format is not documented; only the API can confirm a token is valid and active |
| Async-in-sync bridging | Custom event loop management | `asyncio.run()` one-liner | Correct pattern for CLI entry points; project already uses it in `ClaudeRunner` |

**Key insight:** The phase is primarily integration work — every non-trivial problem is already solved by an installed or well-vetted library. Custom solutions add maintenance debt with no benefit.

---

## Common Pitfalls

### Pitfall 1: APScheduler 4.x Alpha API
**What goes wrong:** `pip install apscheduler` without a version pin installs the latest, which may be 4.x alpha with a completely different API (no `BlockingScheduler`, different import paths).
**Why it happens:** PyPI serves the latest version by default; 4.x alphas are available.
**How to avoid:** Pin `apscheduler>=3.10,<4.0` in pyproject.toml.
**Warning signs:** Import errors like `ImportError: cannot import name 'BlockingScheduler' from 'apscheduler'`.

### Pitfall 2: asyncio.run() Nesting
**What goes wrong:** `run_analysis()` calls `asyncio.run()` internally (or the caller does), then a second `asyncio.run()` is attempted inside a running loop, raising `RuntimeError: This event loop is already running`.
**Why it happens:** APScheduler's `BlockingScheduler` runs jobs in threads by default, but the job function itself calls `asyncio.run()`. If the job function is already inside an event loop context this fails.
**How to avoid:** The job function called by APScheduler should be a plain sync function that calls `asyncio.run(_async_func())`. Never make the APScheduler job itself an `async def` unless using `AsyncIOScheduler`.
**Warning signs:** `RuntimeError: This event loop is already running`.

### Pitfall 3: PID File Stale After Crash
**What goes wrong:** Scheduler crashes without removing PID file. `scout scheduler start -d` reports "already running" and refuses to start.
**Why it happens:** The PID file is only cleaned up on graceful stop, not on crash.
**How to avoid:** In `scheduler start -d`, check if the PID in the file corresponds to a running process (`os.kill(pid, 0)` — signal 0 checks existence without killing). If process is not found, remove stale PID file and proceed.
**Warning signs:** `scout scheduler status` shows "running" but no process exists.

### Pitfall 4: Scheduler Log File Collision
**What goes wrong:** `logs/scheduler.log` and `logs/scout.log` both get written to by the same root logger, mixing scheduler output into the main log.
**Why it happens:** `setup_logging()` configures the root `scout` logger — all `scout.*` loggers inherit it, including scheduler job runs.
**How to avoid:** In the scheduler daemon process, call a modified setup that routes to `scheduler.log` instead of `scout.log` (pass a `log_file` parameter to `setup_logging`, or create a second `RotatingFileHandler` for `logs/scheduler.log` attached to the `scout.scheduler` logger).
**Warning signs:** `logs/scout.log` contains scheduler job execution entries.

### Pitfall 5: `scout run-daily` Balance Mismatch
**What goes wrong:** `PaperTradeExecutor` and `PortfolioManager` both take a `balance` parameter, but the actual current balance lives in the portfolio snapshot DB. If `run-daily` hardcodes `balance=200.0`, the Kelly sizing ignores realized gains/losses.
**Why it happens:** The constructors default to `balance=200.0` (starting balance).
**How to avoid:** At the start of `run-daily`, query the most recent `PortfolioSnapshotRow.balance` from DB and pass it to both `PaperTradeExecutor` and `PortfolioManager`.
**Warning signs:** Trade sizes are always based on $200 regardless of actual portfolio growth.

### Pitfall 6: `scout scan` Requires Prior Gamma Scan
**What goes wrong:** `get_candidates_from_db()` returns no results because `markets` table is empty — the Gamma scanner hasn't been run yet.
**Why it happens:** `scout scan` reads from DB, not directly from Gamma API. Markets must be populated first.
**How to avoid:** `scout scan` should first trigger a fresh Gamma scan to populate the DB, then run analysis. Or document that `scout scan` requires the DB to be seeded (e.g., via `scout export-candidates` workflow). The `run_analysis()` function already calls `get_candidates_from_db()` — confirm it's populated.
**Warning signs:** `scout scan` shows 0 markets with no error.

---

## Code Examples

### Extending the Existing CLI Group

```python
# scout/cli/bridge.py — extend the existing cli group
# Source: click 8.3.x docs

# Existing group:
@click.group()
def cli() -> None:
    """Scout CLI: tools for the Polymarket analysis pipeline."""

# New commands added in same file (or imported and registered):
@cli.command("scan")
@click.option("--json", "output_json", is_flag=True, help="Output JSON instead of table.")
@click.option("--limit", default=50, show_default=True)
def scan(output_json: bool, limit: int) -> None:
    """Scan markets and display results."""
    setup_logging()
    recs = asyncio.run(run_analysis())
    if output_json:
        click.echo(json.dumps(recs, default=str))
    else:
        console = Console()
        console.print(build_scan_table(recs))

# Nested subgroup for scheduler:
@cli.group("scheduler")
def scheduler_group() -> None:
    """Manage the APScheduler daemon."""

@scheduler_group.command("start")
@click.option("-d", "--detach", is_flag=True)
def scheduler_start(detach: bool) -> None: ...

@scheduler_group.command("stop")
def scheduler_stop() -> None: ...

@scheduler_group.command("status")
def scheduler_status() -> None: ...
```

### APScheduler BlockingScheduler with Interval

```python
# Source: APScheduler 3.11.2 docs, betterstack guide
from apscheduler.schedulers.blocking import BlockingScheduler
import datetime, os, asyncio, logging

logging.getLogger("apscheduler").setLevel(logging.INFO)

def _run_daily_sync() -> None:
    """Sync wrapper for scheduler — calls async pipeline."""
    asyncio.run(_run_daily_async())

def run_foreground_scheduler() -> None:
    interval_hours = int(os.environ.get("SCOUT_RUN_INTERVAL", "6"))
    scheduler = BlockingScheduler()
    scheduler.add_job(
        _run_daily_sync,
        "interval",
        hours=interval_hours,
        next_run_time=datetime.datetime.now(),  # run immediately
    )
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        scheduler.shutdown()
```

### python-dotenv set_key Usage

```python
# Source: python-dotenv source code — dotenv.main.set_key
# Signature: set_key(dotenv_path, key_to_set, value_to_set, quote_mode="always", export=False)
from dotenv import set_key
from pathlib import Path

def save_telegram_credentials(token: str, chat_id: str) -> None:
    env_path = Path(".env")
    if not env_path.exists():
        env_path.touch()
    set_key(str(env_path), "TELEGRAM_BOT_TOKEN", token)
    set_key(str(env_path), "TELEGRAM_CHAT_ID", chat_id)
```

### Telegram Token Validation (bare httpx)

```python
# Source: Telegram Bot API — https://core.telegram.org/bots/api#getme
import httpx

async def validate_token(token: str) -> dict | None:
    url = f"https://api.telegram.org/bot{token}/getMe"
    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            resp = await client.get(url)
            data = resp.json()
            if resp.status_code == 200 and data.get("ok"):
                return data["result"]  # {"id": ..., "username": "mybot", ...}
        except httpx.RequestError:
            pass
    return None

async def send_test_message(token: str, chat_id: str, text: str) -> bool:
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            resp = await client.post(url, json={"chat_id": chat_id, "text": text})
            data = resp.json()
            return resp.status_code == 200 and data.get("ok", False)
        except httpx.RequestError:
            return False
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| APScheduler 3.x (stable) | APScheduler 3.11.2 (still production) | 4.x alpha available since 2024 | Stay on 3.x; 4.x API is incompatible and not stable |
| `print()` for CLI output | `rich.Console.print()` | Rich 13+ mainstream | Tables, panels, color without manual ANSI codes |
| Manual .env file editing | `python-dotenv set_key()` | python-dotenv 0.15+ | Preserves existing file structure |
| `cron` / `systemd` | APScheduler embedded daemon + PID file | Ongoing preference for portable Python apps | No system-level config required; works on Windows (INFRA-06) |

**Deprecated/outdated:**
- APScheduler 4.x alpha: new API with `AsyncScheduler`, `Worker`, different job store abstraction — do not use, not stable.
- `python-telegram-bot` for setup-only use: heavyweight for a one-time wizard; `httpx` does the same with zero new dependencies.

---

## Open Questions

1. **Gamma scan trigger in `scout scan`**
   - What we know: `run_analysis()` calls `get_candidates_from_db()` which reads existing DB rows — it does NOT fetch fresh data from Gamma.
   - What's unclear: Should `scout scan` first trigger a Gamma fetch, or is it expected that the DB is already populated from a prior external step?
   - Recommendation: For the first usable version, `scout run-daily` should explicitly call Gamma fetch before `run_analysis()`. Check if a `GammaClient.scan_markets()` or equivalent exists in Phase 1 code (`scout/clients/gamma.py`) — if so, wire it at the start of `run_daily_async()`.

2. **Balance persistence between runs**
   - What we know: `PaperTradeExecutor` and `PortfolioManager` take `balance` as a constructor arg; `PortfolioSnapshotRow` stores balance.
   - What's unclear: The pipeline currently defaults to $200. The planner needs to decide whether to query the latest snapshot balance at `run-daily` start.
   - Recommendation: Always query `session.query(PortfolioSnapshotRow).order_by(PortfolioSnapshotRow.snapshot_at.desc()).first()` and use `.balance` if available, else $200.

3. **Notification hook for Phase 5**
   - What we know: CONTEXT.md notes "Telegram notifications (Phase 5) will hook into the same pipeline — `run-daily` should have a notification hook point even if Phase 5 isn't built yet."
   - What's unclear: The exact hook interface.
   - Recommendation: In `run_daily_async()`, after portfolio update, call `await _send_notifications(stats)` where the function is a no-op stub in Phase 4 (checks `Settings.telegram_bot_token` and returns early if not set). Phase 5 fills it in.

---

## Sources

### Primary (HIGH confidence)
- PyPI: APScheduler 3.11.2 — version confirmation, Python 3.12 compatibility
- PyPI: rich 14.3.3 — version confirmation
- PyPI: python-telegram-bot 22.7 — httpx pin confirmed as `>=0.27,<0.29` (matches existing project constraint)
- betterstack.com APScheduler guide — BlockingScheduler API, interval trigger, job store options
- Rich GitHub examples (table_movie.py) — Table/Console/Panel API

### Secondary (MEDIUM confidence)
- WebSearch: Click 8.3.x nested group pattern (`@cli.group()` + `@subgroup.command()`) — consistent across multiple sources
- WebSearch: `python-dotenv set_key()` — API signature confirmed from multiple sources; exact import verified from source reference
- Telegram Bot API docs (core.telegram.org) — `getMe` endpoint URL format confirmed
- WebSearch: `asyncio.run()` as sync-to-async bridge in Click commands — consistent pattern across Click issue tracker and community guides

### Tertiary (LOW confidence)
- Background daemon PID file pattern via subprocess — common Python pattern, not library-documented; needs testing on Windows (start_new_session behavior)

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — all versions verified from PyPI; httpx compatibility with python-telegram-bot confirmed
- Architecture: HIGH — existing codebase examined directly; all integration points verified in source
- Pitfalls: HIGH for 3 of 6 (APScheduler version pin, asyncio nesting, balance mismatch verified from code); MEDIUM for 3 (scan requires populated DB, PID staleness, log collision — logical deductions from codebase structure)

**Research date:** 2026-03-29
**Valid until:** 2026-04-29 (stable libraries; APScheduler 3.x maintenance-only)
