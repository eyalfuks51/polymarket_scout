# Requirements: Polymarket Scout v3.0

**Defined:** 2026-04-07
**Core Value:** Generate alpha on Polymarket via calibrated fair value estimates from adversarial debate, with strict structural filters and disciplined sizing.

## v3.0 Requirements

### DASH — Dashboard & Observability

- [x] **DASH-01**: User can view all v2.0 paper trades in the React dashboard showing P&L, edge at entry, domain, and resolution outcome
- [x] **DASH-02**: User can filter the paper trade table by domain and status (open / resolved)
- [x] **DASH-03**: User can see KPI summary cards at the top of the trades panel: win rate, total ROI, total P&L, open trade count
- [x] **DASH-04**: User can view a per-domain performance table showing Brier score, win rate, avg edge, and trade count per domain
- [x] **DASH-05**: User can view a calibration scatter plot (predicted probability vs actual outcome) with perfect-calibration reference line

### PORT — Portfolio Lifecycle

- [x] **PORT-01**: System fetches current CLOB midpoint for all open v2.0 paper trades and updates `current_price` and `unrealized_pnl`
- [x] **PORT-02**: System detects resolved v2.0 markets, computes realized P&L, and marks trades as resolved (settlement)
- [x] **PORT-03**: User can manually trigger MTM + settlement via `scout paper-mtm` CLI command
- [x] **PORT-04**: System records a daily portfolio snapshot after MTM (balance, unrealized P&L, realized P&L, ROI, win rate)
- [x] **PORT-05**: User receives a Telegram digest with v2.0 paper portfolio summary (open trades, unrealized P&L, ROI)
- [x] **PORT-06**: User can print v2.0 portfolio summary to console via `scout paper-digest` CLI command

## Future Requirements

### v3.1 — News Velocity Engine

- **NEWS-01**: System monitors open positions and high-edge markets for breaking news every 15 minutes
- **NEWS-02**: System alerts user via Telegram when material news (severity ≥ MEDIUM) affects a watched market
- **NEWS-03**: System automatically triggers focused re-analysis when news is detected
- **NEWS-04**: System can add to or exit positions based on re-analysis outcome (ADD / EXIT)
- **NEWS-05**: User can view news check history and re-eval outcomes per market

### v3.2 — Auto-Tune

- **TUNE-01**: System computes per-domain calibration report (Brier score, mean bias, worst decile bucket)
- **TUNE-02**: System generates prompt adjustment suggestions based on calibration bias
- **TUNE-03**: User can apply/revert prompt adjustments with safety guard (max ±15pp, revert if Brier worsens)

## Out of Scope

| Feature | Reason |
|---------|--------|
| News monitoring / velocity engine | v3.1 milestone |
| Auto-tune / prompt calibration | v3.2 milestone — data-gated (≥30 resolved trades) |
| Live trading | Blocked until 30+ paper trades prove positive ROI |
| scan_markets domain injection | Tech debt carry-forward, defer to v3.x |
| Geopolitical conflicts domain profile | Tech debt carry-forward, defer to v3.x |
| Pre-existing test failures | Not blocking v3.0 work |

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| DASH-01 | Phase 28 | Complete |
| DASH-02 | Phase 28 | Complete |
| DASH-03 | Phase 28 | Complete |
| DASH-04 | Phase 28 | Complete |
| DASH-05 | Phase 28 | Complete |
| PORT-01 | Phase 29 | Complete |
| PORT-02 | Phase 29 | Complete |
| PORT-03 | Phase 29 | Complete |
| PORT-04 | Phase 29 | Complete |
| PORT-05 | Phase 29 | Complete |
| PORT-06 | Phase 29 | Complete |

**Coverage:**
- v3.0 requirements: 11 total
- Mapped to phases: 11
- Unmapped: 0 ✓

---
*Requirements defined: 2026-04-07*
*Last updated: 2026-04-07 after initial definition*
