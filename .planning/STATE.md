---
gsd_state_version: 1.0
milestone: v2.1
milestone_name: Domain Specialization Engine
status: planning
stopped_at: Completed 27-02-PLAN.md
last_updated: "2026-04-06T21:22:18.648Z"
last_activity: 2026-04-06 — v2.1 roadmap created
progress:
  total_phases: 14
  completed_phases: 14
  total_plans: 20
  completed_plans: 20
  percent: 0
---

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-04-06)

**Core value:** Generate alpha on Polymarket via calibrated fair value estimates from adversarial debate, with strict structural filters and disciplined sizing.
**Current focus:** v2.1 — Domain Specialization Engine (Phases 22-25)

## Current Position

Phase: 22 — Domain Registry (not started)
Plan: —
Status: Roadmap complete, ready for Phase 22 planning
Last activity: 2026-04-06 — v2.1 roadmap created

Progress: [░░░░░░░░░░] 0% (0/4 phases)

## Performance Metrics

**Velocity:**
- Total plans completed: 0 (v2.1)
- Average duration: — min
- Total execution time: 0 hours

**By Phase:**

| Phase | Plans | Total | Avg/Plan |
|-------|-------|-------|----------|
| - | - | - | - |

*Updated after each plan completion*

**v2.0 historical (for reference):**
| Phase 14 P01 | 6 | 2 tasks | 4 files |
| Phase 15-historical-base-rates P01 | 22 | 2 tasks | 2 files |
| Phase 16-fair-value-engine P01 | 15 | 2 tasks | 2 files |
| Phase 17-context-aggregation P01 | 4 | 2 tasks | 3 files |
| Phase 18-adversarial-debate P01 | 4 | 1 tasks | 2 files |
| Phase 18-adversarial-debate P02 | 5 | 2 tasks | 2 files |
| Phase 19-pipeline-integration P01 | 22 | 2 tasks | 3 files |
| Phase 19-pipeline-integration P02 | 10 | 2 tasks | 4 files |
| Phase 20-paper-trading-logger P01 | 5 | 2 tasks | 5 files |
| Phase 20 P02 | 8 | 1 tasks | 3 files |
| Phase 21-bridge-wiring-fixes P01 | 4 | 2 tasks | 2 files |
| Phase 22-domain-registry P01 | 12 | 2 tasks | 2 files |
| Phase 23-domain-profiles P01 | 3 | 2 tasks | 2 files |
| Phase 24-pipeline-wiring P01 | 30 | 2 tasks | 4 files |
| Phase 24-pipeline-wiring P02 | 8 | 2 tasks | 2 files |
| Phase 25-category-calibration P01 | 25 | 2 tasks | 4 files |
| Phase 25-category-calibration P02 | 15 | 2 tasks | 4 files |
| Phase 26-trade-quality-guards P01 | 3 | 2 tasks | 3 files |
| Phase 27-phase-27-domain-aware-prompts P01 | 15 | 2 tasks | 2 files |
| Phase 27-phase-27-domain-aware-prompts P02 | 8 | 1 tasks | 1 files |

## Accumulated Context

### Decisions

- v2.0 restart: LLM context aggregator role (not probability oracle) is enforced at system prompt level
- Fair value formula: base_rate + clamp(llm_adjustment, -0.10, +0.10), then clamp to [0.05, 0.95]
- Model split: Sonnet for context aggregation, Opus for all three debate agents
- Phase 17 (context) can be built in parallel with 15-16 but integrates at Phase 16
- [Phase 14]: @dataclass for v2.0 internal types; Pydantic reserved for API models
- [Phase 14]: market_price is CLOB midpoint (not Gamma price) for fresh execution pricing
- [Phase 14]: Ambiguity warning (DATA-04) is non-blocking — fires on absent/short description, never causes filter rejection
- [Phase 15]: Use /events endpoint (not /markets) for resolved market collection — /markets closed=true omits category and winnerOutcome fields
- [Phase 15]: Tag-based politics filtering (tags contain 'Politics'/'global politics') — category field absent in newer Gamma events
- [Phase 15]: lastTradePrice as pre-settlement price proxy; skip if exactly 0.0 (pre-CLOB era markets)
- [Phase 16-fair-value-engine]: FairValueResult uses @dataclass per project convention (Pydantic reserved for API models)
- [Phase 16-fair-value-engine]: llm_adjustment=None treated as 0.0 — Phase 17 context not yet built, clean integration point
- [Phase 16-fair-value-engine]: edge_sufficient uses abs(edge) >= 0.03 — both positive and negative edges qualify at 3pp threshold
- [Phase 17-context-aggregation]: SYSTEM_PROMPT enforces context aggregator role at system prompt level — NOT probability oracle pattern
- [Phase 17-context-aggregation]: asyncio.to_thread wraps sync Anthropic SDK for async interface in generate_context_report()
- [Phase 15-historical-base-rates-v2]: CLOB /prices-history endpoint is publicly accessible (no auth) — use httpx directly for horizon price fetching, not polymarket-apis SDK
- [Phase 15-historical-base-rates-v2]: horizon=None default in get_base_rate/compute_base_rate_table/compute_fair_value preserves full backwards compatibility with last_traded_price
- [Phase 18-adversarial-debate]: Bear/Bull system prompts avoid 'fair_value'/'market_price' literals — use 'pricing levels' phrasing for no-anchoring constraint
- [Phase 18-adversarial-debate]: [Phase 18-adversarial-debate]: _extract_json imported from scout.context_engine, not copied — single source of truth
- [Phase 18-adversarial-debate]: Recommendation computed deterministically in Python — NOT by LLM — for auditability and determinism
- [Phase 18-adversarial-debate]: Calibrator bounded to ±10pp; extraordinary_flag surfaced but never auto-overrides clamp
- [Phase 18-adversarial-debate]: Graceful degradation: single agent failure forces LOW confidence and uses zero-cost AgentUsage
- [Phase 19-pipeline-integration]: AnalysisReport.total_cost_usd=0.0 when no LLM calls (filter fail or phase1_only); scan_markets includes ALL reports (filtered+passing) for full visibility; legacy v1.0 scan preserved as scan-v1 CLI alias
- [Phase 19-pipeline-integration]: send_v2_signal reads edge from fv_result (not debate_result) for accurate pp display
- [Phase 19-pipeline-integration]: TelegramNotifier created once per scan_markets call, closed after all debates complete
- [Phase 19-pipeline-integration]: Telegram failures are non-fatal in both scan and analyze paths — caught, logged at WARNING
- [Phase 20-paper-trading-logger]: PaperTradeLogRow.condition_id has no FK to markets table — paper trades may reference markets not in local DB
- [Phase 20-paper-trading-logger]: Paper trade logging in scan_markets is non-fatal (try/except, log warning) — same pattern as Telegram alerts
- [Phase 20-paper-trading-logger]: BANKROLL=1000.0, MAX_POSITION_PCT=0.05 as module-level constants; quarter_kelly = bankroll * 0.25 * abs(edge), capped at 5%
- [Phase 20]: resolve_trades patches scout.clients.gamma.GammaClient in tests (function-level import requires source module patch)
- [Phase 20]: resolve_trades commits per-trade (not batch) — individual failures don't roll back others; winning_outcome normalized via .upper()
- [Phase 21-bridge-wiring-fixes]: Paper trade logging in _analyze_async uses same non-fatal pattern as pipeline.py scan_markets
- [Phase quick-2]: COALESCE(price_at_1d, last_traded_price) as default calibration price -- prefers 1d pre-settlement price, falls back when unavailable
- [Phase quick-2]: CLOB API does not retain historical price data for older resolved markets -- backfill returns 0; fix targets future collections
- [Phase quick-4]: scan_markets uses /events endpoint (not /markets) for category data -- /markets never returns tags in embedded events
- [Phase quick-4]: Category value is the tag slug (not label) -- slugs are lowercase/hyphenated, match FilterConfig.allowed_categories directly
- [Phase quick-5]: max_days_to_resolution changed from 90 to 365 -- politics markets resolve 6-18 months out; 90-day cap was systematically blocking the entire target universe
- [Phase quick-5]: scan_markets passes category from gm (events endpoint) to market after fetch_market_data re-fetch -- /markets endpoint never returns tag data, losing category already extracted from /events
- [Phase quick-6]: min_liquidity lowered from $50K to $10K -- $50K floor was too aggressive, systematically excluding viable politics markets with $10K-$50K liquidity
- [v2.1-design]: DomainProfile is a @dataclass (not Pydantic) per project convention; registry is a dict keyed by slug
- [v2.1-design]: All new params in context_engine/debate are Optional with None default — full backwards compatibility
- [v2.1-design]: Politics slug list in registry.py reuses the same 106-slug whitelist from filters.py to stay in sync
- [Phase 26-trade-quality-guards]: spread=None markets FAIL spread filter — fail-closed: no CLOB data means execution cannot be confirmed (reverses quick-10 fail-open behavior)
- [quick-10]: MAX_OPEN_POSITIONS cap counts resolved_at IS NULL rows only — resolved trades don't consume capacity
- [quick-10]: log_buy_signal returns None (not raises) when cap reached — consistent with non-fatal caller pattern
- [Phase 22-domain-registry]: DomainProfile is @dataclass (not Pydantic) per project convention; 9 fields locked in DOM-01
- [Phase 22-domain-registry]: _REGISTRY built from _POLITICS_PROFILE.category_slugs which IS POLITICS_CATEGORIES -- single source of truth, stays in sync automatically
- [Phase 22-domain-registry]: Phase 23 fills concrete guidance strings; Phase 22 delivers only typed contract and registry plumbing
- [Phase 23-domain-profiles]: _POLITICS_PROFILE guidance strings are self-contained and concise for prompt injection; context_focus_areas uses 7 items (one extra beyond SPEC-01 min for completeness)
- [Phase 24-pipeline-wiring]: TYPE_CHECKING guard used for DomainProfile import in context_engine/debate — avoids circular import risk at zero runtime cost
- [Phase 24-pipeline-wiring]: Falsy-check injection pattern (if domain_profile and domain_profile.field) handles both None and _DEFAULT_PROFILE empty-string cases identically
- [Phase 24-pipeline-wiring]: analyze_market auto-resolves DomainProfile from market.category — callers never touch registry directly
- [Phase 24-pipeline-wiring]: scan_markets batch path not updated in phase 24 — scoped to analyze_market only per WIRE-03 spec
- [Phase 25-category-calibration]: _MIN_CATEGORY_BUCKET_SAMPLE=20 constant: higher bar for category-filtered buckets; global fallback uses source='global_fallback' tag for traceable confidence note
- [Phase 25-category-calibration]: global_buckets optional param on _show_horizon_table renders Fallback column only when category mode is active — no-category path is zero-change
- [Phase 25-category-calibration]: Unknown category slug: print yellow warning + display global fallback table + return early — no crash, no empty output per CALS-04 spec
- [Phase 26-trade-quality-guards]: spread=None markets FAIL spread filter — fail-closed: no CLOB data means execution cannot be confirmed (reverses quick-10 fail-open behavior)
- [Phase 27-01]: [Phase 27-01]: _POLITICS_PROFILE guidance strings enriched with stage-specific base rates: most bills die in committee; cloture passage >80%; polling RMSE ~3pp within 2 weeks
- [Phase 27-01]: [Phase 27-01]: show_domain secondary lookup checks registered_profile.name in name (e.g. 'politics' in 'electoral-politics') to handle Polymarket category slug variants not in POLITICS_CATEGORIES
- [Phase 27-01]: [Phase 27-01]: No module-level imports added to bridge.py — all domain_registry imports are lazy inside show_domain command body
- [Phase 27-02]: analyzed_count > 0 guard: breakdown only prints when at least one market was fully analyzed; phase1_only scans produce no breakdown
- [Phase 27-02]: domain_label fallback: unknown(slug or no category) when DomainProfile.name == default — informative label, no crash

### Roadmap Evolution

- Phase 26 added: Trade Quality Guards
- Phase 27 added: Domain-Aware Prompts

### Pending Todos

None yet.

### Blockers/Concerns

- Slippage model parameters still unvalidated against real order book depth (v1.0 tech debt, deferred)
- Pre-existing test failure: tests/test_rules.py::TestEdgeRule::test_edge_below_min_fails (pre-existing, not blocking)

### Quick Tasks Completed

| # | Description | Date | Commit | Directory |
|---|-------------|------|--------|-----------|
| 1 | Phase 15 additional requirements: multi-horizon price history, check polymarket-apis/poly_data packages, dual-mode script | 2026-03-31 | 7bfd7f4 | [1-phase-15-additional-requirements-multi-h](./quick/1-phase-15-additional-requirements-multi-h/) |
| 2 | Fix base rates calibration: add price_at_1d with COALESCE default to bypass settlement prices | 2026-04-01 | 82e96b6 | [2-fix-base-rates-calibration-investigate-c](./quick/2-fix-base-rates-calibration-investigate-c/) |
| 3 | Fix scan pagination (max_pages=50) and add per-category filter rejection breakdown log | 2026-04-01 | 628cf0f | [3-investigate-scan-pagination-and-add-filt](./quick/3-investigate-scan-pagination-and-add-filt/) |
| 4 | Fix category extraction: use /events endpoint for scan, slug-based whitelist, 567/1814 politics markets now pass | 2026-04-01 | 1feb07b | [4-fix-category-extraction-from-gamma-api-c](./quick/4-fix-category-extraction-from-gamma-api-c/) |
| 5 | Relax time_horizon max to 365 days; fix category passthrough in scan (preserve events category after fetch_market_data re-fetch) | 2026-04-02 | b68d7ce | [5-relax-time-horizon-filter-7-365-days-and](./quick/5-relax-time-horizon-filter-7-365-days-and/) |
| 6 | Lower min_liquidity from $50K to $10K to expand viable politics market universe | 2026-04-02 | 0c397ec | [6-lower-min-liquidity-from-50k-to-10k-and-](./quick/6-lower-min-liquidity-from-50k-to-10k-and-/) |
| 7 | Fix scan pipeline: expand POLITICS_CATEGORIES to 106 slugs, early category exit, dedup, skip closed markets | 2026-04-03 | 03075e0 | [7-fix-scan-pipeline-expand-category-whitel](./quick/7-fix-scan-pipeline-expand-category-whitel/) |
| 8 | Fix Windows UTF-8 / Rich console UnicodeEncodeError: force UTF-8 stdout, safe_text sanitizer, try/except fallback | 2026-04-03 | 700feb8 | [8-fix-windows-utf-8-rich-console-unicode-c](./quick/8-fix-windows-utf-8-rich-console-unicode-c/) |
| 9 | Refactor v2.0 pipeline (context_engine, debate) from Anthropic SDK to Claude CLI subprocess; remove anthropic dependency | 2026-04-04 | e93df6b | [9-refactor-v2-0-pipeline-from-anthropic-sd](./quick/9-refactor-v2-0-pipeline-from-anthropic-sd/) |
| 10 | Add spread filter (CLOB /spread endpoint, rejects >8%) and MAX_OPEN_POSITIONS=20 cap to paper trader | 2026-04-06 | 03c071a | [10-spread-filter-and-max-open-positions-cap](./quick/10-spread-filter-and-max-open-positions-cap/) |

## Session Continuity

Last session: 2026-04-06T21:22:18.644Z
Stopped at: Completed 27-02-PLAN.md
Resume file: None
Next action: `/gsd:plan-phase 22`
