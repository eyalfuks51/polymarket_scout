# Requirements: Polymarket Scout v3.1

**Defined:** 2026-04-08
**Core Value:** Generate alpha on Polymarket via calibrated fair value estimates from adversarial debate, with strict structural filters and disciplined sizing.

## v3.1 Requirements

### News Check Engine

- [ ] **NEWS-01**: User can run `scout news-check` to trigger a news check for all open paper trades and see materiality assessments in the terminal
- [ ] **NEWS-02**: System searches the web for recent news about each open trade's market topic using Claude Sonnet with the web search tool
- [ ] **NEWS-03**: System flags a news event as material when Sonnet estimates it would shift the market's probability by >5pp, and skips alerting for routine/non-material news

### News Velocity Scheduler

- [ ] **NEWS-04**: System automatically runs news checks every 15 minutes during 08:00–22:00 local time via APScheduler daemon
- [ ] **NEWS-05**: System enforces an hourly API cost budget cap — skips remaining markets and logs a cutoff message when the cap is reached

### Alerts & Surface

- [ ] **NEWS-06**: User receives a Telegram alert when a material news event is detected, containing: market question, news summary, estimated probability direction, and magnitude
- [ ] **NEWS-07**: User can see the latest news check timestamp and any flagged material events for each open trade in the paper trades dashboard

### Dashboard Fix

- [ ] **DASH-02**: User can see live `current_price` and `unrealized_pnl` for open paper trades in the dashboard (closes v3.0 DASH-01 scoping gap where open trades showed "—" for live P&L)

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
| NEWS-01 | Phase 30 | Pending |
| NEWS-02 | Phase 30 | Pending |
| NEWS-03 | Phase 30 | Pending |
| NEWS-04 | Phase 31 | Pending |
| NEWS-05 | Phase 31 | Pending |
| NEWS-06 | Phase 31 | Pending |
| NEWS-07 | Phase 32 | Pending |
| DASH-02 | Phase 32 | Pending |

**Coverage:**
- v3.1 requirements: 8 total
- Mapped to phases: 8
- Unmapped: 0 ✓

---
*Requirements defined: 2026-04-08*
*Last updated: 2026-04-08 after initial definition*
