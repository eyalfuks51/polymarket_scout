# Requirements: Polymarket Scout

**Defined:** 2026-03-30
**Core Value:** Detect profitable edges in Polymarket by comparing AI probability estimates to market prices, and prove the strategy works through paper trading before going live.

## v1.1 Requirements

Requirements for milestone v1.1: Self-Improving Intelligence & Production Hardening.

### Performance & Stability

- [x] **PERF-01**: System analyzes markets in parallel (up to 3 concurrent Claude CLI processes) reducing scan time from 60+ to ~20 minutes
- [x] **PERF-02**: System prevents opening duplicate positions on the same market condition_id
- [x] **PERF-03**: System skips trades when Kelly sizing returns $0 or below minimum trade size

### Analysis Quality

- [x] **QUAL-01**: AI analysis prompts forbid referencing betting odds, sportsbook lines, or prediction market prices
- [x] **QUAL-02**: Whale tracker displays data on dashboard (root cause diagnosed, threshold adjusted or API fixed)

### Intelligence

- [x] **INTL-01**: Daily agent re-evaluates open positions against fresh news via web search
- [x] **INTL-02**: Agent sends Telegram alert when position probability changes >10% from original estimate
- [x] **INTL-03**: Re-evaluation results are persisted to database with timestamp and reasoning

## v2 Requirements

Deferred to future milestone. Tracked but not in current roadmap.

### Observability

- **OBS-01**: Token usage tracked per run (input/output tokens, cost) and displayed in Telegram digest

### Calibration

- **CAL-01**: Rolling Brier score calculated per market category on resolved markets
- **CAL-02**: Brier score chart displayed on dashboard by category
- **CAL-03**: Short-term markets (<30 days to expiry) receive priority boost in composite score

### Self-Improvement

- **TUNE-01**: Nightly auto-tune agent analyzes calibration data and writes correction factors
- **TUNE-02**: Auto-tune agent updates tier1_scan.md with category-specific bias adjustments
- **TUNE-03**: Prompt versions saved in prompts/versions/ with timestamps

## Out of Scope

| Feature | Reason |
|---------|--------|
| Live trading with real money | Must prove paper trading ROI first |
| Multi-model AI ensemble | Tripled cost, one well-prompted model beats three mediocre |
| Cross-platform arbitrage | Legal review required |
| Real-time WebSocket streaming | Batch scanning sufficient for prediction market edges |
| Auto-approve prompt changes | Risk of silent regression without human review gate |

## Traceability

Which phases cover which requirements. Updated during roadmap creation.

| Requirement | Phase | Status |
|-------------|-------|--------|
| PERF-01 | Phase 11 | Complete |
| PERF-02 | Phase 10 | Complete |
| PERF-03 | Phase 10 | Complete |
| QUAL-01 | Phase 10 | Complete |
| QUAL-02 | Phase 12 | Complete |
| INTL-01 | Phase 13 | Complete |
| INTL-02 | Phase 13 | Complete |
| INTL-03 | Phase 13 | Complete |

**Coverage:**
- v1.1 requirements: 8 total
- Mapped to phases: 8
- Unmapped: 0

---
*Requirements defined: 2026-03-30*
*Last updated: 2026-03-30 — traceability populated after roadmap creation*
