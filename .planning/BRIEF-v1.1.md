# Polymarket Scout — Milestone v1.1 Brief
## "Self-Improving Intelligence & Production Hardening"

---

## Background

v1.0 is complete and running. The system scans 500 markets, analyzes them with Claude Code (Sonnet tier 1 + Opus tier 2), executes paper trades, and sends Telegram notifications. The localhost dashboard is live.

**Findings from real production runs (v1.0):**
- A full scan takes 60+ minutes because Claude CLI runs sequentially, one market at a time
- Edge values are low (2-11%) — the AI agrees with market pricing in most cases
- The AI anchors to betting odds when it searches for news — it returns estimates too close to the market price
- Duplicate positions are opened on the same market (Cornyn and Wembanyama both appear twice in Open Positions)
- Trades with position size $0.00 are opened (Kelly returns 0 but the trade is still recorded)
- No tracking of token usage or costs per run
- Whale Activity is empty on the dashboard — possibly the CLOB endpoint returns no data or the threshold is too high
- AI Calibration is empty — markets haven't resolved yet, need shorter-term markets for faster feedback
- No self-improvement mechanism — the AI repeats the same mistakes every run

**Market research:**
- 30%+ of wallets on Polymarket are already using AI agents
- 14 out of the 20 most profitable wallets on Polymarket are bots
- Polystrat (Olas) executed 4,200+ trades in one month, with returns as high as 376% on individual trades
- A system called "Polymarket Quant Trader" runs an Autoresearch Loop with Brier score 0.18 (meaningful edge territory — baseline random is 0.25, professional is sub-0.12)
- Real edge in this market comes from: execution speed, long-tail market analysis, and self-improving prompts

---

## v1.1 Goal

Transform Polymarket Scout from "a tool that scans and suggests" into "a system that improves over time and generates real edge." Three fronts: performance (speed), quality (prompts + calibration), and intelligence (self-improvement).

---

## Features — Organized by Category

### A. Performance & Stability (Production Hardening)

#### A1. Parallel Analysis
**Problem:** Scanning 500 markets takes 60+ minutes because Claude CLI runs sequentially.
**Solution:** Run up to 3 Claude CLI processes concurrently using asyncio.gather() + semaphore.
**Parameter:** `SCOUT_MAX_PARALLEL` in .env (default: 3)
**Target:** Drop from 60 minutes to ~20 minutes per scan.
**Affected files:** `scout/analysis/pipeline.py`

#### A2. Token Usage Tracking
**Problem:** No visibility on how many tokens each run consumes from the Max plan.
**Solution:** The Claude CLI JSON response already contains `usage` and `total_cost_usd` fields. Log a per-run summary.
**Log format:**
```
Token usage this run:
  Tier 1 (Sonnet): 10 calls, 45K input / 3K output tokens
  Tier 2 (Opus): 3 calls, 22K input / 2K output tokens
  Total estimated: $X.XX
```
**Also add to Telegram daily digest.**
**Affected files:** `scout/analysis/claude_runner.py`, `scout/notifications/telegram.py`

#### A3. Duplicate Position Prevention
**Problem:** Duplicate positions are opened on the same market (John Cornyn and Wembanyama both appear twice in Open Positions).
**Solution:** In `paper_trader.py`, before opening a position — check if an open position already exists for the same `condition_id`. If yes — skip.
**Affected files:** `scout/execution/paper_trader.py`

#### A4. Zero-Size Trade Fix
**Problem:** Trades with position size $0.00 are recorded (Republican Senate, Real Madrid).
**Solution:** If Kelly sizing returns 0 or below `min_trade_usd` — do not open the trade. Do not record a recommendation with size 0.
**Affected files:** `scout/strategy/sizing.py`, `scout/execution/paper_trader.py`

---

### B. Analysis Quality

#### B1. Prompt De-Anchoring
**Problem:** Claude searches for news, finds existing betting odds, and returns an estimate that's nearly identical to the market price. This makes the edge detector useless.
**Solution:** Update `prompts/tier1_scan.md`:
```
CRITICAL RULES:
- Do NOT search for or reference current betting odds, sportsbook lines, 
  or prediction market prices
- Do NOT reference what "the market thinks" or "implied probability"
- Form your estimate PURELY from event fundamentals:
  * Team/candidate strengths and weaknesses
  * Recent performance and trends
  * Historical base rates for similar events
  * Current context (injuries, scandals, momentum)
- Think about what the market might be UNDERWEIGHTING or OVERWEIGHTING
- Be willing to disagree with consensus when you have good reasoning
```
**Affected files:** `prompts/tier1_scan.md`

#### B2. Short-Term Market Priority
**Problem:** Most scanned markets are long-term (NBA Finals, World Cup, 2028 Elections) — calibration data will take months to accumulate.
**Solution:**
- Add a filter that prioritizes markets expiring within 2-4 weeks
- Scan short-term markets separately (expiry < 30 days) — these will provide calibration data quickly
- Weighting: short-term markets receive a boost in composite score
**Parameter:** `SCOUT_SHORT_TERM_BOOST=1.5` (multiplier for composite score on short-term markets)
**Affected files:** `scout/analysis/market_scanner.py`, `scout/analysis/signals.py`

#### B3. Whale Tracker Debug & Fix
**Problem:** Whale Activity section is empty on the dashboard.
**Solution:**
1. Investigate why — is the CLOB API endpoint not returning data? Is the threshold ($10K) too high?
2. Lower threshold to $5K if needed
3. If the endpoint doesn't work — try an alternative Polymarket Data API
4. Log the raw API response to see what's actually coming back
**Affected files:** `scout/analysis/whale_tracker.py`

---

### C. Self-Improving AI ⭐

**This is the most important part of v1.1 — what will turn the system into a tool that actually makes money.**

#### C1. Brier Score Tracking Per Category
**What:** Brier score is the standard metric for probability estimation quality. 0 = perfect, 0.25 = random, 0.5 = terrible.
**Solution:**
- Calculate rolling Brier score on resolved markets
- Break down by category: sports, politics, crypto, culture, geopolitics
- Display on dashboard as a chart (Brier score over time per category)
- Add to Telegram weekly digest
**Formula:** `Brier = (1/N) * Σ(forecast_probability - actual_outcome)²`
**Affected files:** `scout/analysis/calibration.py`, `dashboard/src/components/CalibrationChart.tsx`

#### C2. Nightly Self-Improving Prompt Loop ⭐⭐⭐
**What:** An autonomous agent that runs every night and improves the prompts based on actual performance.
**Flow:**
```
Every night (Claude Code task):
1. Read calibration data from DB (scout export-calibration)
2. Analyze patterns:
   - "On sports markets I overestimate by 15%"
   - "On politics I'm accurate within ±2%"
   - "On markets with low volume I'm wrong by 20%"
3. Write a "correction factors" file:
   {
     "sports": {"bias": -0.15, "note": "historically overestimate favorites"},
     "politics": {"bias": 0.02, "note": "well calibrated"},
     "crypto": {"bias": -0.08, "note": "underestimate volatility"}
   }
4. Rewrite tier1_scan.md with adapted instructions:
   "For SPORTS markets: Your historical data shows you overestimate 
    favorites by ~15%. Adjust your estimate downward accordingly."
5. Save prompt version in prompts/versions/ with timestamp
6. Git commit: "auto-tune: sports bias -15%, crypto bias -8%"
```
**CLI:** `scout export-calibration` → JSON with all calibration data
**Task:** `claude -p --model opus --dangerously-skip-permissions < prompts/auto-tune-task.md`
**Scheduler:** Runs at 02:00 every night (Windows Task Scheduler)
**New files:**
- `prompts/auto-tune-task.md` — the task prompt for Claude Code
- `scout/cli/bridge.py` → new `export-calibration` command
- `data/correction_factors.json` — bias corrections per category
- `prompts/versions/` — directory with prompt history

#### C3. Position Re-Evaluation (Open Position Monitor)
**What:** A daily agent that re-evaluates open positions in light of new news.
**Flow:**
```
Every day at noon (Claude Code task):
1. Read open positions from DB (scout export-positions)
2. For each position — search for fresh news (web search)
3. Re-evaluate: "Has the probability changed significantly?"
4. If change > 10% from original estimate:
   - Send Telegram alert:
     "⚠️ Position Update: Wembanyama MVP
      Original estimate: 22% → New estimate: 35%
      Reason: Wembanyama on 15-game scoring streak
      Recommendation: HOLD / EXIT"
5. Write update to DB (scout import-reeval)
```
**New files:**
- `prompts/reeval-task.md` — the task prompt
- `scout/cli/bridge.py` → new `export-positions` and `import-reeval` commands

---

## Architecture — How Everything Connects

```
Windows Task Scheduler:
├── 08:00 — scout run-daily          (scan + analyze + trade + notify)
├── 14:00 — scout run-daily          (scan + analyze + trade + notify)
├── 21:00 — scout run-daily          (scan + analyze + trade + notify)
├── 12:00 — claude reeval-task       (position re-evaluation)
└── 02:00 — claude auto-tune-task    (self-improving prompt loop)

Data Flow:
Python scanner → SQLite → Claude Code analysis → SQLite → Paper trader → Telegram
                    ↑                                           |
                    └── Calibration data ← Resolved markets ←──┘
                              |
                              ↓
                    Auto-tune agent (nightly)
                              |
                              ↓
                    Updated prompts (versioned)
```

---

## Suggested Execution Order

### Phase 1: Quick Fixes (Day 1)
- A3: Duplicate position prevention
- A4: Zero-size trade fix
- B1: Prompt de-anchoring

**Immediate value:** Clean positions, more independent AI estimates, zero broken paper trades.

### Phase 2: Performance (Day 2)
- A1: Parallel analysis
- A2: Token usage tracking

**Immediate value:** Scan in 20 minutes instead of 60, visibility on usage.

### Phase 3: Calibration Infrastructure (Day 3)
- C1: Brier score tracking per category
- B2: Short-term market priority

**Immediate value:** A real metric for AI quality, faster calibration data.

### Phase 4: Self-Improving Loop (Day 4-5)
- C2: Nightly auto-tune agent
- C3: Position re-evaluation agent

**Immediate value:** The system improves overnight without you doing anything.

### Phase 5: Whale & Polish (Day 6)
- B3: Whale tracker debug
- Dashboard improvements (Brier chart, token usage display)

---

## Definition of Done (v1.1)

✅ Scan runs in 20 minutes or less (parallel)
✅ Zero duplicate positions, zero $0 trades
✅ Prompt de-anchored — AI does not mention betting odds in results
✅ Token usage appears in Telegram daily digest
✅ Brier score is calculated and displayed on dashboard per category
✅ Short-term markets (<30 days) receive priority in scanning
✅ Auto-tune agent runs every night and updates prompts
✅ Position re-eval agent runs daily and sends alerts on significant changes
✅ Prompt versions are saved in git
✅ Whale activity displays data (or documented why not)

---

## Success Metrics (2-4 weeks after v1.1 deployment)

- **Brier score < 0.22** (better than random baseline of 0.25)
- **Paper trading ROI positive** (>0% after 30 resolved trades)
- **Auto-tune has demonstrated improvement** — week 4 Brier score < week 1 Brier score
- **Average edge > 3%** on selected markets
- **Win rate > 55%** on closed paper trades

If these metrics are met → consider transitioning to live trading (v2.0).
