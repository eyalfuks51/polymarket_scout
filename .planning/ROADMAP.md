# Roadmap: Polymarket Smart Scout

## Milestones

- ✅ **v1.0 MVP** — Phases 1-9 (shipped 2026-03-30)
- 🚧 **v1.1 Self-Improving Intelligence & Production Hardening** — Phases 10-13 (in progress)

## Phases

<details>
<summary>✅ v1.0 MVP (Phases 1-9) — SHIPPED 2026-03-30</summary>

- [x] Phase 1: Foundation (3/3 plans) — completed 2026-03-28
- [x] Phase 2: Analysis Pipeline (3/3 plans) — completed 2026-03-28
- [x] Phase 3: Paper Trading Engine (3/3 plans) — completed 2026-03-29
- [x] Phase 4: CLI and Scheduler (2/2 plans) — completed 2026-03-29
- [x] Phase 5: Telegram Notifications (1/1 plan) — completed 2026-03-29
- [x] Phase 6: FastAPI Backend (2/2 plans) — completed 2026-03-29
- [x] Phase 7: React Dashboard (3/3 plans) — completed 2026-03-29
- [x] Phase 8: Fix CalibrationChart Scale (1/1 plan) — completed 2026-03-29
- [x] Phase 9: Fix 409 Scan Conflict UX (1/1 plan) — completed 2026-03-29

See: `.planning/milestones/v1.0-ROADMAP.md` for full details.

</details>

### 🚧 v1.1 Self-Improving Intelligence & Production Hardening (In Progress)

**Milestone Goal:** Transform Polymarket Scout from "a tool that scans and suggests" into "a system that improves over time and generates real edge" — hardening production behavior, accelerating scan speed, restoring whale signal, and adding autonomous daily position re-evaluation.

- [x] **Phase 10: Production Fixes** — Guard clauses preventing bad trades, plus prompt de-anchoring (completed 2026-03-30)
- [x] **Phase 11: Parallel Analysis** — Concurrency refactor reducing scan time from 60 to ~20 minutes (completed 2026-03-30)
- [x] **Phase 12: Whale Tracker Restoration** — Diagnose and fix whale signal contributing zero to composite score (completed 2026-03-30)
- [x] **Phase 13: Position Re-Evaluation Agent** — Daily agent that re-evaluates open positions against fresh news (completed 2026-03-30)

## Phase Details

### Phase 10: Production Fixes
**Goal**: The portfolio executes clean, honest trades — no duplicates, no phantom zero-dollar positions, and AI estimates are independent of market prices
**Depends on**: Phase 9 (v1.0 complete)
**Requirements**: PERF-02, PERF-03, QUAL-01
**Success Criteria** (what must be TRUE):
  1. Running a scan on a market where an open position already exists produces no new trade record for that condition_id
  2. Kelly sizing returning $0 or below minimum threshold produces no trade record and logs a skip message
  3. A live scan produces AI probability estimates that do not mirror current market prices (prompts contain no references to betting odds, sportsbook lines, or prediction market prices)
**Plans**: 1 plan
Plans:
- [ ] 10-01-PLAN.md — Trade guards (duplicate position + zero-size) and prompt de-anchoring

### Phase 11: Parallel Analysis
**Goal**: Tier 1 scan processes up to 3 markets concurrently, reducing total scan time from ~60 minutes to ~20 minutes without corrupting the database or leaving zombie processes
**Depends on**: Phase 10
**Requirements**: PERF-01
**Success Criteria** (what must be TRUE):
  1. A full scan with 50 Tier 1 candidates completes in under 25 minutes (was 60+ minutes)
  2. After a scan completes, no orphaned Claude subprocess entries appear in Task Manager
  3. All markets analyzed in a parallel scan produce valid recommendation rows with no duplicate or missing entries
  4. `SCOUT_MAX_PARALLEL` env variable controls concurrency (default 3, settable to 1 for debug)
**Plans**: 1 plan
Plans:
- [ ] 11-01-PLAN.md — Semaphore-gated concurrent Tier 1 analysis with subprocess lifecycle management

### Phase 12: Whale Tracker Restoration
**Goal**: The whale panel on the dashboard displays real large-trade activity, restoring the signal that has been contributing zero to composite scores
**Depends on**: Phase 10
**Requirements**: QUAL-02
**Success Criteria** (what must be TRUE):
  1. The whale panel on the dashboard shows at least one whale trade entry after a scan that covers active high-volume markets
  2. Whale signal contributes a non-zero value to at least one composite score during a scan run
  3. The root cause (threshold misconfiguration vs API change vs parsing bug) is documented in a code comment at the fix site
**Plans**: 1 plan
Plans:
- [ ] 12-01-PLAN.md — Fix timestamp unit mismatch, field name mapping, and lower whale threshold

### Phase 13: Position Re-Evaluation Agent
**Goal**: Open positions are automatically re-assessed each day against current news, with Telegram alerts when probability estimates shift materially and all results persisted to the database
**Depends on**: Phase 11, Phase 12
**Requirements**: INTL-01, INTL-02, INTL-03
**Success Criteria** (what must be TRUE):
  1. Running the re-evaluation agent against an open position produces a database record in `position_reevals` with timestamp, new probability estimate, and reasoning summary
  2. When a re-evaluated position shows a probability shift greater than 10% from the original estimate, a Telegram alert is sent with the position name, old probability, new probability, and the news evidence driving the change
  3. When no significant news is found for a position, the agent records a "no material change" entry in the database with timestamp (no Telegram alert sent)
  4. The agent runs as an independent process (not embedded in the main daily pipeline), so a failure in re-evaluation does not prevent the daily scan from executing
**Plans**: 2 plans
Plans:
- [ ] 13-01-PLAN.md — DB model, prompt template, and PositionReEvaluator core logic
- [ ] 13-02-PLAN.md — Telegram alerting and `scout reeval` CLI command

## Progress

| Phase | Milestone | Plans Complete | Status | Completed |
|-------|-----------|----------------|--------|-----------|
| 1. Foundation | v1.0 | 3/3 | Complete | 2026-03-28 |
| 2. Analysis Pipeline | v1.0 | 3/3 | Complete | 2026-03-28 |
| 3. Paper Trading Engine | v1.0 | 3/3 | Complete | 2026-03-29 |
| 4. CLI and Scheduler | v1.0 | 2/2 | Complete | 2026-03-29 |
| 5. Telegram Notifications | v1.0 | 1/1 | Complete | 2026-03-29 |
| 6. FastAPI Backend | v1.0 | 2/2 | Complete | 2026-03-29 |
| 7. React Dashboard | v1.0 | 3/3 | Complete | 2026-03-29 |
| 8. Fix CalibrationChart Scale | v1.0 | 1/1 | Complete | 2026-03-29 |
| 9. Fix 409 Scan Conflict UX | v1.0 | 1/1 | Complete | 2026-03-29 |
| 10. Production Fixes | 1/1 | Complete    | 2026-03-30 | - |
| 11. Parallel Analysis | 1/1 | Complete    | 2026-03-30 | - |
| 12. Whale Tracker Restoration | 1/1 | Complete    | 2026-03-30 | - |
| 13. Position Re-Evaluation Agent | 2/2 | Complete    | 2026-03-30 | - |
