# Pitfalls Research

**Domain:** Polymarket prediction market analysis and paper trading tool
**Researched:** 2026-03-28
**Confidence:** HIGH (most pitfalls verified against official docs, GitHub issues, and peer-reviewed research)

---

## Critical Pitfalls

### Pitfall 1: LLM Anchoring on Market Prices When Estimating Probability

**What goes wrong:**
Claude is given the current market price (e.g., "YES is trading at 0.72") alongside the question context, and its probability estimate anchors to that number rather than forming an independent assessment. The "edge" computed is then nearly zero by construction — the AI is just echoing the market.

**Why it happens:**
Research across GPT-4, Claude 2, Gemini Pro, and GPT-3.5 confirms that all LLMs show measurable anchoring bias — forecasts are significantly influenced by prior mention of high or low values. This is not a model deficiency that can be prompted away entirely; it is a documented property of transformer architectures.

**How to avoid:**
Design the analysis prompt in two separate phases. Phase 1: give Claude only the question text, resolution criteria, and relevant news/context — no price information. Record Claude's independent probability estimate. Phase 2: optionally present the market price and ask Claude to update given market wisdom. Use Phase 1 as the primary edge signal. Never include the current price in the same prompt as the probability estimation task.

**Warning signs:**
- Claude's estimates cluster tightly around the market midpoint
- Edge distributions are normally distributed around 0 with small variance (expected for noise; suspicious if systematic)
- Running the same prompt twice with different "current prices" injected produces proportionally shifted estimates

**Phase to address:**
Phase that builds the AI analysis module (market analysis / Claude integration phase)

---

### Pitfall 2: Order Book Data Staleness — `/book` Returns Ghost Markets

**What goes wrong:**
`py-clob-client`'s `get_order_book()` uses the `/book` endpoint, which is documented as returning stale snapshot data in many cases (best bid 0.01, best ask 0.99 — the "ghost market" state). Meanwhile `get_price()` returns accurate live prices. Code that reads spread or depth from the order book will see artificially wide spreads and conclude the market is illiquid or unpriceable.

**Why it happens:**
This is a confirmed bug in Polymarket's CLOB infrastructure (GitHub issue #180 in py-clob-client). The `/book` endpoint serves cached snapshots that are not always fresh, while `/price` and `/midpoint` endpoints serve live data.

**How to avoid:**
Use `/midpoint` or `/prices` for pricing and edge detection. Only use `/book` for depth-of-market visualizations, and always validate order book data against `/midpoint` — if the spread implied by the book is > 20%, treat the book data as stale and fall back to the price endpoint.

**Warning signs:**
- Order books showing 0.01 bid / 0.99 ask on markets known to be active
- Spread metric that appears permanently wide across multiple markets
- `get_order_book()` and `get_price()` returning contradictory values for the same token_id

**Phase to address:**
Phase building the market data ingestion layer

---

### Pitfall 3: WebSocket Silent Freeze — Connection Accepted, No Data Sent

**What goes wrong:**
The CLOB WebSocket (`wss://ws-subscriptions-clob.polymarket.com/ws/market`) accepts TCP connections and subscription acknowledgments but silently stops emitting market events. Code appears healthy (no errors, no disconnection), but the data pipeline stops receiving updates. Paper trades execute on stale prices.

**Why it happens:**
Documented Polymarket infrastructure behavior (GitHub issue #292 in py-clob-client). The connection enters a zombie state after 15–30 minutes. The server never sends a disconnect; the client must detect data inactivity.

**How to avoid:**
Implement a data inactivity watchdog: if no message is received within 120 seconds, force-close and reconnect. Supplement WebSocket prices with periodic REST `/midpoint` polling (every 60 seconds) as a fallback and freshness validator. This project is a CLI-driven scanner, not a real-time stream — REST polling is sufficient for the initial phases and avoids this entire class of bug.

**Warning signs:**
- Prices in the UI stop updating but the WebSocket connection indicator shows green
- Last-updated timestamps on market prices becoming stale (> 5 minutes old)
- No 1006 disconnect events in logs for extended periods during active monitoring

**Phase to address:**
Phase building real-time data feeds (if WebSocket is used); otherwise addressed in REST polling implementation phase

---

### Pitfall 4: Paper Trading Assumes Instant Fill at Midprice

**What goes wrong:**
Paper trade execution records the midpoint price at scan time as the fill price. In reality, prediction market order books are thin. A $20 position (10% of the $200 paper balance) on a market with $5,000 volume/day would move the price by 1–3 cents. Cumulative fill slippage causes paper P&L to be materially better than live performance would be, invalidating the paper trading validation premise.

**Why it happens:**
Paper trading systems default to idealized execution because it is simpler to implement. The developer sees the quoted price in the API and uses it directly.

**How to avoid:**
Model fill slippage explicitly: for a paper trade of size $X in a market with ask depth $D, estimate fill price as `midpoint + (X / D) * spread`. A simple approximation: add 0.5–1.0% price penalty per paper trade. Document this assumption. Track "slippage-adjusted P&L" vs "idealized P&L" as separate metrics so the comparison to live trading is honest.

**Warning signs:**
- Paper ROI exceeds 20%+ over 2–4 weeks (too good — real markets have friction)
- All paper trades fill at exactly the API midpoint
- No fill quality tracking in the portfolio schema

**Phase to address:**
Phase building the paper trading engine and portfolio schema

---

### Pitfall 5: Kelly Criterion Overbetting on Overestimated Edge

**What goes wrong:**
Kelly Criterion position sizing is mathematically optimal only when the win probability input is accurate. If Claude estimates 65% probability and the market prices 55%, the apparent edge is 10 points. If Claude's estimate is miscalibrated by even 5 points (true probability is 60%), the edge drops to 5 points. Full-Kelly on a 10-point edge with a $200 balance can recommend $40+ positions; the same formula on a 5-point edge recommends $10. Using the AI estimate directly as input to Kelly produces positions that are 2–4x too large, causing ruinous drawdowns during the paper period.

**Why it happens:**
Kelly's sensitivity to input error is nonlinear. A 50% overestimate of edge doubles the recommended position size. LLM probability estimates have documented calibration errors of ±5–15 percentage points.

**How to avoid:**
Use fractional Kelly (Half-Kelly or Quarter-Kelly). Cap individual position size at a hard maximum (e.g., 5% of portfolio = $10 on $200 balance). Apply a confidence discount to the edge: `effective_edge = claude_edge * confidence_multiplier` where `confidence_multiplier` starts at 0.5 and can be tuned upward based on backtesting. Never let Kelly recommend more than max_position_pct regardless of computed edge.

**Warning signs:**
- Kelly formula recommending positions > 10% of portfolio balance
- Single market capturing > 15% of total paper portfolio
- P&L variance so high that win/loss determination is statistically ambiguous after 4 weeks

**Phase to address:**
Phase implementing position sizing and rules engine

---

### Pitfall 6: SQLite "Database Is Locked" Under Concurrent FastAPI + Scheduler Writes

**What goes wrong:**
The FastAPI server and the CLI scan scheduler both write to the SQLite database. FastAPI is async (multiple concurrent write sessions possible), and the scheduler runs as a background process. Without WAL mode and a busy timeout, concurrent writes produce `OperationalError: database is locked` at runtime, often silently dropping market scan results.

**Why it happens:**
SQLite's default journal mode allows only one writer and fails immediately (SQLITE_BUSY) when a second write attempt arrives while a write lock is held. FastAPI's async model means multiple request handlers can attempt writes in the same millisecond. Even `BEGIN IMMEDIATE` transactions fail this way.

**How to avoid:**
Set SQLite WAL mode (`PRAGMA journal_mode=WAL`) and a high busy timeout (`PRAGMA busy_timeout=5000`) at connection creation. In SQLAlchemy, configure this via `connect_args={"timeout": 30}` and a `@event.listens_for(engine, "connect")` hook that issues the WAL pragma. Route all writes through a single connection pool with `check_same_thread=False`. For the scheduler, use a dedicated write queue if concurrent pressure becomes observable.

**Warning signs:**
- `OperationalError: database is locked` in FastAPI logs
- Scan results not appearing in the database despite the scanner reporting success
- Intermittent failures that are hard to reproduce (concurrency-timing-dependent)

**Phase to address:**
Phase building the database layer and FastAPI server

---

### Pitfall 7: API Keys Committed to Git or Logged

**What goes wrong:**
`ANTHROPIC_API_KEY` or `TELEGRAM_BOT_TOKEN` ends up in `config.py`, a hardcoded default in `settings.py`, or printed in debug logging. Once pushed to any Git remote (including private repos), the key is effectively compromised — Git history retains it forever even after deletion in a new commit.

**Why it happens:**
Personal tools frequently skip secret hygiene steps taken in production systems. Debug logging of "loaded config" objects serializes all fields including secrets. The Telegram token is often treated as "less sensitive" than the Anthropic key, but it grants full bot control.

**How to avoid:**
`python-dotenv` loads `.env` at startup; `.env` is in `.gitignore` from day one (before any initial commit). Never log config objects. Use a `Settings` dataclass/Pydantic BaseSettings that masks secret fields in `__repr__`. Add a pre-commit hook or GitHub secret scanning. Verify `.gitignore` covers `.env` before `git init && git add .`.

**Warning signs:**
- `.env` appears in `git status` output (not ignored)
- Log output contains 40+ character strings that look like API keys
- Config object is printed with `print(settings)` or `logger.debug(settings)` anywhere in codebase
- `grep -r "ANTHROPIC" src/` finds hardcoded values

**Phase to address:**
Project initialization phase — before any code is written

---

### Pitfall 8: Thin Market Edge Mirage — Low Liquidity Creates False Edges

**What goes wrong:**
The scanner identifies a market where Claude estimates 70% and the market price is 55% — a 15-point edge. But the market has $800 total liquidity. The apparent mispricing is not exploitable alpha; it is the spread and thinness of the market. Whale activity signals in thin markets are also unreliable — a single $500 order creates "unusual volume" that the whale tracker flags as a signal.

**Why it happens:**
Edge detection algorithms applied uniformly across all markets treat price as equally meaningful regardless of liquidity depth. Research confirms markets under $100K total volume have 61% accuracy (near coin-flip), versus 94%+ for liquid markets.

**How to avoid:**
Apply hard liquidity filters before any edge analysis: minimum volume filter (e.g., $10,000 24h volume), minimum liquidity depth (e.g., $5,000 order book depth), minimum time-to-expiry (e.g., > 7 days). Do not apply whale activity signals to markets below $50,000 total volume. These filters should be the first step in the scan pipeline, not a post-processing step.

**Warning signs:**
- Scanner consistently flagging the same low-volume markets as high-edge opportunities
- Whale tracker firing alerts on markets with < $5,000 volume
- Recommended markets that fail to resolve within expected timeframes

**Phase to address:**
Phase building the market scanning and filtering engine

---

### Pitfall 9: Windows Path Handling Breaking Subprocess and Shell Commands

**What goes wrong:**
`pathlib.Path` on Windows produces `WindowsPath` objects with backslash separators. When passed to `subprocess`, `os.system`, or string-interpolated into shell commands, backslashes either escape the next character or cause "file not found" errors. Python scripts that work in the Windows shell break in CI or when ported to Linux.

**Why it happens:**
`str(Path("C:/data/file.json"))` returns `C:\data\file.json` on Windows. Subprocess commands and some libraries (including certain database URL constructors) interpret backslashes as escape sequences.

**How to avoid:**
Use `Path.as_posix()` when constructing strings for subprocess commands, database URLs, or any shell-facing API. Use `pathlib.Path` for all file operations internally; only convert to string at the point of external interface. For SQLAlchemy SQLite URLs: `f"sqlite:///{db_path.as_posix()}"`. Set `PYTHONPATH` with forward slashes in `.env`.

**Warning signs:**
- `FileNotFoundError` or `No such file or directory` when the file visibly exists
- SQLAlchemy `sqlite:///` connection string errors on Windows
- Scripts work in PowerShell but fail when run via `subprocess.run()`

**Phase to address:**
Project initialization and database layer phases

---

### Pitfall 10: Telegram Notification Flooding Causing Bot Throttling

**What goes wrong:**
The scanner runs and finds 20+ markets meeting criteria. Each recommendation fires a Telegram notification immediately. Telegram's Bot API has a 30 messages/second global rate limit and a 1 message/second per-chat limit. Rapid-fire notifications either get silently dropped by Telegram or trigger a 429 error that causes the scanner to crash mid-run.

**Why it happens:**
Notification code is typically implemented as a fire-and-forget call per recommendation. Testing with 2–3 markets does not surface the throttling behavior. Production scans against 500+ markets can generate 10–30 alerts in seconds.

**How to avoid:**
Batch notifications: collect all recommendations from a scan run, then send a single digest message or rate-limit sends to one per 1.5 seconds with a queue. The daily digest requirement already exists in the project spec — extend this pattern to real-time alerts with a `max_immediate_alerts=5` cap and overflow going to the digest. Implement retry with exponential backoff on Telegram 429 errors.

**Warning signs:**
- Some recommendations appear in database but have no corresponding Telegram notification
- `RetryAfter` exceptions in logs from python-telegram-bot
- Telegram bot stops responding after a scan run

**Phase to address:**
Phase building notifications / Telegram integration

---

## Technical Debt Patterns

| Shortcut | Immediate Benefit | Long-term Cost | When Acceptable |
|----------|-------------------|----------------|-----------------|
| Fetch all markets without pagination | Simpler initial code | Breaks when Gamma API returns 1000+ markets; memory spike | Never — implement pagination from the start |
| Store AI probability as a string in DB | Avoids schema design | Cannot run statistical queries; must re-parse everywhere | Never |
| Single global SQLAlchemy session | No dependency injection | Thread-unsafe with FastAPI; "database is locked" errors | Never in async context |
| Log raw API responses in DEBUG mode | Useful for debugging | Exposes token_ids, prices, volumes in log files; log files grow unbounded | Only in local dev, gated behind a flag, never in CI/prod |
| Hard-code min_edge threshold | Faster to prototype | Cannot tune strategy without code changes; defeats the rules engine purpose | Never — use the dataclass config from day one |
| Skip slippage modeling in paper trades | Simpler paper engine | Paper P&L is systematically optimistic; live trading will underperform | Acceptable only for first 1-week smoke test; implement before evaluation |

---

## Integration Gotchas

| Integration | Common Mistake | Correct Approach |
|-------------|----------------|------------------|
| Gamma API `/markets` | Fetching without `active=true` filter returns resolved and expired markets, polluting the scan pipeline | Always pass `active=true&closed=false` query params; also filter by `end_date_iso > now` |
| CLOB API token_id vs condition_id | `condition_id` is the market identifier in Gamma; `token_id` is the specific outcome identifier in CLOB (YES/NO are separate token_ids). Using condition_id in CLOB price calls returns 404 | Map Gamma `condition_id` → CLOB `token_id` by fetching `GET /markets?condition_id={id}` from CLOB before price lookups |
| Claude API | Sending all market analysis in a single mega-prompt to reduce API calls; results in context window exhaustion and degraded per-market accuracy | One market per Claude call; use a retry wrapper with exponential backoff on 529 (overloaded) errors |
| Telegram Bot | Using `bot.send_message()` synchronously inside an async FastAPI route | Use `await bot.send_message()` with python-telegram-bot v20+ async API, or run sync calls in `run_in_threadpool` |
| SQLAlchemy + SQLite on Windows | Default `sqlite:///relative_path.db` fails depending on working directory at server start | Always use absolute paths: `sqlite:///` + `str(BASE_DIR / "data" / "scout.db").replace("\\", "/")` |
| Polymarket resolution | Treating market prices near 0.99 as "near certain" and skipping analysis | Prices near 0.99 are unresolved markets — the market resolves to 1.0 only on-chain. A 0.99 YES is still open and tradeable |

---

## Performance Traps

| Trap | Symptoms | Prevention | When It Breaks |
|------|----------|------------|----------------|
| Fetching all CLOB prices sequentially per market | Scan of 100 markets takes 10+ minutes | Use `/prices` batch endpoint (up to 500 token_ids in one call) instead of 100 individual `/price` calls | At > 20 markets in the scan set |
| Claude API call per market with no concurrency | Analysis phase takes 5+ minutes for 50 markets | Use `asyncio.gather()` with a semaphore (max 5 concurrent Claude calls) to parallelize; respect API rate limits | At > 10 markets |
| Storing full market metadata JSON in every DB row | DB file grows > 500MB after 30 days | Store only the fields needed for display and analysis; fetch full metadata on demand | After ~2 weeks of daily scans |
| No index on `market_id` in positions/recommendations tables | Dashboard queries slow as history grows | Add SQLAlchemy index on `market_id`, `created_at`, and `resolved_at` at schema creation time | After ~1,000 records |
| Loading entire scan history into memory for P&L chart | FastAPI response time exceeds 5 seconds | Paginate history queries; compute rolling P&L incrementally with a running total column | After ~500 paper trades |

---

## Security Mistakes

| Mistake | Risk | Prevention |
|---------|------|------------|
| Committing `.env` file to Git | `ANTHROPIC_API_KEY` and `TELEGRAM_BOT_TOKEN` permanently exposed in history even after deletion | `.gitignore` must include `.env` before `git init && git add .`; verify with `git check-ignore -v .env` |
| Printing full config object in logs | Secrets visible in log files; log files may be shared for debugging | Use `__repr__` override that masks secret fields; use Pydantic `SecretStr` type |
| Phase 1 read-only assumption leading to no auth on FastAPI | Dashboard accessible by anyone on the local network | Add `--host 127.0.0.1` (not `0.0.0.0`) to `uvicorn` startup; or add simple API key header check |
| Trusting `POLYMARKET_API_KEY` env var contains actual Polymarket credentials when none are needed for Phase 1 | Confusion causes developers to accidentally implement auth for read-only endpoints, wasting time | Document clearly: Gamma API and CLOB read endpoints require no auth in Phase 1; no Polymarket API key needed until live trading |

---

## UX Pitfalls

| Pitfall | User Impact | Better Approach |
|---------|-------------|-----------------|
| Displaying raw probability (0.72) without confidence interval | User treats AI estimate as precise; makes decisions on noise | Display as range: "65–79% (Claude estimate)" based on temperature/retry variance |
| Dashboard showing edge score without liquidity context | User paper-trades a 15-point edge market with $800 volume | Show liquidity tier badge next to each market; suppress edge score if below liquidity threshold |
| Daily digest with raw P&L but no benchmark | User cannot tell if +$8 is good or bad | Include benchmark: "Market returned X% if you'd held cash"; show win rate and expectation value |
| No last-scan timestamp visible | User cannot tell if dashboard shows current data or stale data from 3 hours ago | Prominent "Last scanned: X minutes ago" indicator on every dashboard page |
| Recommendations with no expiration-date context | User paper-trades a market expiring in 2 days with a 20-point edge | Show time-to-expiry prominently; filter out markets expiring < 3 days unless edge is very high |

---

## "Looks Done But Isn't" Checklist

- [ ] **Market Scanner:** Often missing pagination loop — verify that > 100 markets are returned correctly (Gamma API defaults to 100 per page)
- [ ] **Edge Detection:** Often missing the two-phase prompt design — verify Claude is NOT seeing market prices when producing its probability estimate
- [ ] **Paper Trading Engine:** Often missing slippage model — verify fill prices are not exactly equal to API midpoint
- [ ] **Position Sizing:** Often missing the fractional Kelly cap — verify no single position exceeds `max_position_pct` regardless of computed edge
- [ ] **Portfolio P&L:** Often missing resolved-market settlement — verify that when a market resolves YES, paper positions holding YES shares actually credit the portfolio balance
- [ ] **SQLite Setup:** Often missing WAL pragma — verify `PRAGMA journal_mode` returns `wal` not `delete` at application startup
- [ ] **Telegram Notifications:** Often missing rate limiting — verify that a 30-market scan run sends at most 5 immediate notifications, not 30
- [ ] **Windows Paths:** Often missing `as_posix()` on DB URL — verify SQLAlchemy connection string has forward slashes on Windows

---

## Recovery Strategies

| Pitfall | Recovery Cost | Recovery Steps |
|---------|---------------|----------------|
| API key committed to Git | HIGH | Immediately revoke key in Anthropic/Telegram console; generate new key; use `git filter-repo` to scrub from history; force-push (if private repo only) |
| Stale order book data caused wrong edge signals | MEDIUM | Invalidate all paper trades from affected time window; add staleness validation to data layer; re-run analysis with corrected price source |
| SQLite corruption from concurrent write crashes | MEDIUM | SQLite WAL mode is crash-safe; run `PRAGMA integrity_check`; if corrupt, restore from daily backup (implement backup as part of the database phase) |
| Paper trading P&L inflated due to no slippage | LOW | Add slippage model; recalculate historical paper P&L with slippage applied retrospectively using stored entry price and market volume at time of entry |
| Kelly overbetting caused deep paper drawdown | LOW | Adjust `kelly_fraction` parameter in config dataclass; paper portfolio resets are acceptable — it's paper money |

---

## Pitfall-to-Phase Mapping

| Pitfall | Prevention Phase | Verification |
|---------|------------------|--------------|
| LLM anchoring on market price | AI analysis module phase | Run A/B test: same market with/without price in prompt; verify estimates diverge meaningfully |
| Order book staleness | Data ingestion phase | Assert `abs(book_midpoint - price_endpoint) < 0.02` in data validation layer |
| WebSocket silent freeze | Real-time data phase (if applicable) | Inactivity watchdog fires in integration test with mocked silent server |
| Paper trading instant fill | Paper trading engine phase | Unit test: fill price != midpoint for any non-zero position size |
| Kelly overbetting | Position sizing phase | Unit test: position size capped at `max_position_pct` regardless of edge input |
| SQLite database locked | Database layer phase | Stress test: concurrent FastAPI writes + scheduler writes under load; zero `OperationalError` |
| API keys in Git | Project initialization | `git log --all -- .env` returns no results; `git check-ignore -v .env` confirms ignored |
| Thin market false edge | Market filtering phase | Scanner unit test: markets below liquidity threshold never reach edge analysis step |
| Windows path breaking | Project initialization + database phase | Run full test suite via `pytest` in Windows PowerShell; verify no path-related errors |
| Telegram flooding | Notifications phase | Integration test: 30-market scan produces <= 5 immediate Telegram messages |

---

## Sources

- [Polymarket Rate Limits — Official Docs](https://docs.polymarket.com/quickstart/introduction/rate-limits)
- [Polymarket CLOB Introduction](https://docs.polymarket.com/developers/CLOB/introduction)
- [py-clob-client Issue #180: /book returns stale data while /price is accurate](https://github.com/Polymarket/py-clob-client/issues/180)
- [py-clob-client Issue #292: WebSocket silent freeze](https://github.com/Polymarket/py-clob-client/issues/292)
- [py-clob-client Issues: Authentication, balance, precision errors](https://github.com/Polymarket/py-clob-client/issues)
- [Anchoring Bias in LLMs — arXiv 2412.06593](https://arxiv.org/html/2412.06593v1)
- [LLM Forecasting Evaluation Pitfalls — SPY Lab](https://spylab.ai/blog/forecasting-pitfalls/)
- [SQLite Concurrent Writes and Database Is Locked Errors](https://tenthousandmeters.com/blog/sqlite-concurrent-writes-and-database-is-locked-errors/)
- [SQLite WAL Mode Documentation](https://www.sqlite.org/wal.html)
- [The Complete Polymarket Playbook — Medium/The Capital](https://medium.com/thecapital/the-complete-polymarket-playbook-finding-real-edges-in-the-9b-prediction-market-revolution-a2c1d0a47d9d)
- [Why Are Polymarket Bettors Losing Money? — Medium](https://medium.com/@balajibal/why-are-polymarket-betters-losing-money-af3cc506fd9a)
- [Kelly Criterion: Why Even Excellent Traders Go Broke — Medium](https://medium.com/@idsts2670/why-do-even-excellent-traders-go-broke-the-kelly-criterion-and-position-sizing-risk-62c17d279c1c)
- [Polymarket Accuracy Report 2026](https://www.tradetheoutcome.com/polymarket-accuracy-report-data/)
- [Paper Trading vs Live Trading: Slippage Analysis](https://markrbest.github.io/paper-vs-live/)
- [Python Secrets Management Best Practices — GitGuardian](https://blog.gitguardian.com/how-to-handle-secrets-in-python/)
- [Async SQLAlchemy with FastAPI — TestDriven.io](https://testdriven.io/blog/fastapi-sqlmodel/)

---
*Pitfalls research for: Polymarket prediction market analysis and paper trading tool*
*Researched: 2026-03-28*
