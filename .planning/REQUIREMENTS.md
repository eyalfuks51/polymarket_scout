# Requirements: Polymarket Scout v3.1

**Defined:** 2026-04-08
**Core Value:** Generate alpha on Polymarket via calibrated fair value estimates from adversarial debate, with strict structural filters and disciplined sizing.

## v3.1 Requirements

### News Check Engine

- [x] **NEWS-01**: User can run `scout news-check` to trigger a news check for all open paper trades and see materiality assessments in the terminal
- [x] **NEWS-02**: System searches the web for recent news about each open trade's market topic using Claude Sonnet with the web search tool
- [x] **NEWS-03**: System flags a news event as material when Sonnet estimates it would shift the market's probability by >5pp, and skips alerting for routine/non-material news

### News Velocity Scheduler

- [x] **NEWS-04**: System automatically runs news checks every 15 minutes during 08:00–22:00 local time via APScheduler daemon
- [x] **NEWS-05**: System enforces an hourly API cost budget cap — skips remaining markets and logs a cutoff message when the cap is reached

### Alerts & Surface

- [x] **NEWS-06**: User receives a Telegram alert when a material news event is detected, containing: market question, news summary, estimated probability direction, and magnitude
- [ ] **NEWS-07**: User can see the latest news check timestamp and any flagged material events for each open trade in the paper trades dashboard

### News Action Engine

- [x] **REEVAL-01**: User can run `scout reeval-news <market_id>` to manually trigger a news-based re-evaluation for a specific open trade
- [x] **REEVAL-02**: System re-computes fair value using news summary as context with a Bear/Bull mini-debate (no Calibrator) and produces a `ReEvalResult(original_fair_value, updated_fair_value, delta_pp, action, reasoning)`
- [x] **REEVAL-03**: System determines action based on thresholds: ADD if delta_pp > +5pp toward position; EXIT if delta_pp > +5pp against position or spread < 3pp (edge gone); HOLD otherwise
- [x] **REEVAL-04**: When action is ADD, system logs a new paper trade at current market price
- [x] **REEVAL-05**: When action is EXIT, system marks the trade as `early_exit` with `exit_reason` (news_stop_loss | news_take_profit) and computes realized P&L
- [x] **REEVAL-06**: User receives Telegram alert for ADD or EXIT actions containing: market question, original fair value, updated fair value, delta, action, and reasoning
- [x] **REEVAL-07**: User can compare average P&L of early-exit trades vs hold-to-resolution trades (accessible via CLI or dashboard)

### Dashboard Fix

- [ ] **DASH-02**: User can see live `current_price` and `unrealized_pnl` for open paper trades in the dashboard (closes v3.0 DASH-01 scoping gap where open trades showed "—" for live P&L)

### Whale Signal Integration

- [x] **WHALE-01**: User can run `scout whale-check` and see a table showing whale direction, YES whale count, NO whale count, and total volume for each open paper trade
- [x] **WHALE-02**: The news re-evaluation Bear/Bull user prompt includes a Whale Signal section (direction, counts, volume) for material trades when whale data is available
- [x] **WHALE-03**: The news daemon automatically fetches whale signals for material trades during each cycle and passes them to reeval_on_news() as context
- [x] **WHALE-04**: `scout/whale_signals.py` module provides `get_whale_signal_for_trade()` — network failures return a zero-signal result without raising exceptions
- [x] **WHALE-05**: User can see whale signal direction badge and count for each open trade in the paper trades dashboard panel

## Future Requirements (Deferred)

### Auto-Tune

- **TUNE-01**: User can generate a calibration report showing Brier score trends and systematic biases per domain
- **TUNE-02**: System suggests specific prompt adjustments for debate agents based on historical over/under-confidence patterns
- **TUNE-03**: User can apply suggested prompt changes and track calibration improvement over subsequent trades

## Out of Scope

| Feature | Reason |
|---------|--------|
| Full adversarial debate on news events | Speed is the point — Sonnet materiality check is sufficient; user triggers full debate manually if needed |
| RSS / external news APIs | Claude web search covers this use case without added dependencies |
| Auto-Tune calibration | Deferred to v3.2 |

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| NEWS-01 | Phase 30 | Complete |
| NEWS-02 | Phase 30 | Complete |
| NEWS-03 | Phase 30 | Complete |
| REEVAL-01 | Phase 31 | Complete |
| REEVAL-02 | Phase 31 | Complete |
| REEVAL-03 | Phase 31 | Complete |
| REEVAL-04 | Phase 31 | Complete |
| REEVAL-05 | Phase 31 | Complete |
| REEVAL-06 | Phase 31 | Complete |
| REEVAL-07 | Phase 31 | Complete |
| NEWS-04 | Phase 32 | Complete |
| NEWS-05 | Phase 32 | Complete |
| NEWS-06 | Phase 32 | Complete |
| NEWS-07 | Phase 33 | Pending |
| DASH-02 | Phase 33 | Pending |
| WHALE-01 | Phase 34 | Complete |
| WHALE-02 | Phase 34 | Complete |
| WHALE-03 | Phase 34 | Complete |
| WHALE-04 | Phase 34 | Complete |
| WHALE-05 | Phase 34 | Complete |

**Coverage:**
- v3.1 requirements: 20 total (15 original + 5 whale)
- Mapped to phases: 20
- Unmapped: 0 ✓

---
*Requirements defined: 2026-04-08*
*Last updated: 2026-04-08 — traceability confirmed after roadmap creation*
*Phase 34 requirements added: 2026-04-08 — WHALE-01 through WHALE-05*
