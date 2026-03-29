# Phase 4: CLI and Scheduler - Context

**Gathered:** 2026-03-29
**Status:** Ready for planning

<domain>
## Phase Boundary

A complete, runnable end-to-end paper trading loop accessible from the command line and schedulable for unattended daily runs. This is the first phase where the system can actually be operated and the strategy validated. Adds Click subcommands, an APScheduler-based daemon, and Telegram bot setup wizard.

</domain>

<decisions>
## Implementation Decisions

### Scan Output & Display
- Rich table (via `rich` library) as default output for `scout scan`
- `--json` flag for machine-readable JSON output (piping to jq, monitoring)
- Summary row per market: question (truncated), YES price, edge, volume, liquidity, hours to expiry
- Footer line with summary counts only: "X markets found | Y scanned | Z filtered"
- No per-filter breakdown in output

### Daily Pipeline Flow
- Continue-and-report on partial failures: if analysis fails, still run portfolio updates and notifications for existing positions. Log errors, include failure count in summary.
- Rich summary panel at end of each run showing: markets scanned, new recommendations, trades executed, positions updated, markets resolved, balance, day P&L, errors
- Both individual subcommands AND full daily command:
  - `scout scan` — scan + filter + display results
  - `scout trade` — execute paper trades for passing recommendations
  - `scout update-portfolio` — mark-to-market + check resolutions + take snapshot
  - `scout run-daily` — all stages in sequence (scan → trade → update → notify)
- Extend existing Click group in `scout/cli/bridge.py` (single `scout` entry point)
- Requirements specify `scripts/scan_markets.py` and `scripts/run_daily.py` — implement as thin wrapper scripts that invoke the Click subcommands

### Scheduling Approach
- APScheduler 3.x persistent daemon via `scout scheduler start`
- Subcommands: `scout scheduler start` (foreground), `scout scheduler start -d` (background/detached), `scout scheduler stop`, `scout scheduler status`
- Default interval: every 6 hours (configurable via SCOUT_RUN_INTERVAL env var)
- Separate log file: `logs/scheduler.log` (rotating) for scheduler runs, existing `logs/scout.log` for one-off CLI runs

### Telegram Setup
- Interactive wizard via `scout setup-telegram`: enter bot token → validate with Telegram API → enter chat ID or auto-detect via /start → send test message → save to .env
- Notifications on-by-default: if TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set in .env, notifications are sent automatically during `run-daily`. Skip silently if not configured.
- No separate enable/disable toggle — presence of credentials = enabled

### Claude's Discretion
- Exact Rich table styling and column widths
- APScheduler job store configuration (memory vs file-based)
- Background daemon implementation (subprocess, nohup, or PID file)
- How `scout scheduler stop` finds and terminates the daemon process
- Error retry strategy within individual pipeline stages

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `scout.analysis.pipeline.run_analysis()` — single async entry point for full analysis pipeline (scan → filter → enrich → analyze → recommend). Built explicitly as Phase 4 entry point.
- `scout.trading.PaperTradeExecutor.execute_trades()` — batch paper trade execution with graceful skip on insufficient balance
- `scout.trading.PortfolioManager` — mark_to_market (injectable price_fetcher), check_resolutions, take_snapshot
- `scout.trading.CalibrationTracker` — fill_outcome, compute_buckets
- `scout.cli.bridge` — existing Click group with `export-candidates` and `import-recommendations` subcommands
- `scout.config.RulesConfig` — dataclass with SCOUT_* env var overrides, already has all trading parameters
- `scout.config.Settings` — has `telegram_bot_token` and database_url fields
- `scout.logging_setup.setup_logging()` — configurable logging with rotating file handler
- `scout.clients.clob.get_midpoint()` — price fetcher for mark-to-market injection
- `scout.clients.gamma.GammaClient` — fetch_market_by_condition for resolution checks

### Established Patterns
- Async httpx for all API calls with `@with_retry()` decorator (exponential backoff)
- Click CLI group at `scout/cli/bridge.py` — module-level helpers defined before Click commands for importability
- Skip-and-continue error handling (never crash the pipeline)
- SQLAlchemy sessions from `scout.db.engine.get_session()`
- `RulesConfig` dataclass for all configurable parameters

### Integration Points
- `run_analysis()` returns list of recommendation dicts → feed to `PaperTradeExecutor.execute_trades()`
- `PortfolioManager` needs session + balance → reads from same DB
- `CalibrationTracker` wired into `PortfolioManager.check_resolutions()` automatically
- Telegram notifications (Phase 5) will hook into the same pipeline — `run-daily` should have a notification hook point even if Phase 5 isn't built yet
- `prompts/tier1_scan.md` and `prompts/tier2_deep.md` already exist for Claude Code tasks

</code_context>

<specifics>
## Specific Ideas

- `scout run-daily` should be the primary "just run everything" command — the one the scheduler calls
- Individual subcommands (`scan`, `trade`, `update-portfolio`) are for debugging and manual operation
- The rich summary panel after `run-daily` serves as a quick health check — at a glance you know if the system is working
- Thin `scripts/*.py` wrapper files satisfy the requirements doc naming while the real logic lives in Click subcommands

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope

</deferred>

---

*Phase: 04-cli-and-scheduler*
*Context gathered: 2026-03-29*
