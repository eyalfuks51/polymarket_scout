# Requirements: Polymarket Scout v2.1

**Defined:** 2026-04-06
**Core Value:** Generate alpha on Polymarket by combining empirical base rates with bounded LLM adjustments through adversarial debate, applying strict structural filters and disciplined position sizing.

## v2.0 Requirements (Complete)

All v2.0 requirements shipped. See git history for details. Key categories: Market Data, Calibration, Context Aggregation, Adversarial Debate, Pipeline, Paper Trading.

## v2.1 Requirements

### Domain Registry

- [x] **DOM-01**: System provides a DomainProfile dataclass with all fields (name, display_name, context_system_prompt, context_focus_areas, bear_domain_guidance, bull_domain_guidance, calibrator_domain_guidance, category_slugs, base_rate_adjustment)
- [x] **DOM-02**: User can look up a DomainProfile by category slug — returns matching profile or default when slug not found
- [x] **DOM-03**: All 106+ politics category slugs resolve to the politics profile (no silent fallthrough to default)

### Specialization Profiles

- [x] **SPEC-01**: Politics profile defines domain-specific context focus areas (polls, fundraising, procedural stage, institutional factors, comparable elections/votes)
- [x] **SPEC-02**: Politics profile defines specialized bear guidance (procedural friction, kill points, opposition signals, timeline risks) and bull guidance (coalition strength, procedural momentum, external pressure, historical success rates) and calibrator guidance (weight procedural stage, distinguish elections vs legislation, partisan composition)
- [x] **SPEC-03**: Default profile wraps current generic behavior — no behavioral change for markets with unknown categories

### Pipeline Wiring

- [x] **WIRE-01**: generate_context_report uses domain profile's focus areas appended to system prompt when profile is provided; behavior unchanged when None
- [x] **WIRE-02**: run_debate injects bear_domain_guidance, bull_domain_guidance, calibrator_domain_guidance from domain profile into respective agent prompts; behavior unchanged when None
- [x] **WIRE-03**: Pipeline auto-looks up domain profile by market.category after fetch_market_data and passes it through to both context_engine and debate stages

### Category Calibration

- [x] **CALS-01**: compute_base_rate_table accepts optional category filter, returning resolution rates computed only from markets in that category
- [x] **CALS-02**: Category-specific base rate computation falls back to global table when a bucket has fewer than 20 samples
- [x] **CALS-03**: compute_fair_value accepts optional category parameter, uses category-specific base rate first with automatic fallback to global
- [x] **CALS-04**: User can run `scout base-rates show --category <slug>` and see category-filtered calibration table with per-bucket sample counts

## Future Requirements

### Domain Expansion
- **SPEC-04**: Sports domain profile with injury/form/odds-specific prompts — deferred until politics profile validates the pattern
- **SPEC-05**: Geopolitical conflicts domain profile — treaty/escalation/sanctions-specific guidance

### Auto-Calibration
- **ACAL-01**: Domain profiles auto-tune base_rate_adjustment based on accumulated Brier scores per category
- **ACAL-02**: Systematic bias detection per domain (e.g., consistently overconfident on incumbent elections)

### Live Trading
- **LIVE-01**: User can execute real trades on Polymarket when paper trading proves positive ROI over 30+ trades
- **LIVE-02**: User can set bankroll limits and risk parameters for live trading

## Out of Scope

Explicitly excluded. Documented to prevent scope creep.

| Feature | Reason |
|---------|--------|
| Sports/crypto/entertainment markets | Different dynamics, less LLM advantage — SPEC-04 deferred |
| OpenAI or local models | Claude API only — consistency, quality, web search capability |
| PostgreSQL | SQLite sufficient for single-user paper trading |
| Live trading with real money | Must prove ROI on paper first (30+ trades) |
| Mobile app | CLI + web dashboard sufficient |
| Multi-user support | Single user system |
| Auto-tuning domain profiles | Deferred to future milestone after pattern validated |

## Traceability

Which phases cover which requirements. Updated during roadmap creation.

| Requirement | Phase | Status |
|-------------|-------|--------|
| DOM-01 | Phase 22 | Complete |
| DOM-02 | Phase 22 | Complete |
| DOM-03 | Phase 22 | Complete |
| SPEC-01 | Phase 23 | Complete |
| SPEC-02 | Phase 23 | Complete |
| SPEC-03 | Phase 23 | Complete |
| WIRE-01 | Phase 24 | Complete |
| WIRE-02 | Phase 24 | Complete |
| WIRE-03 | Phase 24 | Complete |
| CALS-01 | Phase 25 | Complete |
| CALS-02 | Phase 25 | Complete |
| CALS-03 | Phase 25 | Complete |
| CALS-04 | Phase 25 | Complete |

**Coverage:**
- v2.1 requirements: 13 total
- Mapped to phases: 13
- Unmapped: 0

---
*Requirements defined: 2026-04-06*
*Last updated: 2026-04-06 — traceability populated after roadmap creation*
