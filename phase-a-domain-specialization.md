# Phase A: Domain Specialization Engine

## Goal
Replace the generic one-size-fits-all prompt with category-specific analysis models. Each category gets its own system prompt with domain knowledge, its own Brier score tracking, and independent auto-tune.

## Why This First
The vision doc says it clearly: "ה-edge האמיתי לא יבוא מלסרוק 500 שווקים עם prompt גנרי. הוא יבוא מהתמחות בקטגוריה אחת." Domain specialization is the highest-leverage improvement on the existing v2.0 foundation.

## Current State
- `context_engine.py` has ONE generic system prompt for all categories
- `debate.py` Bear/Bull/Calibrator agents use generic prompts — no domain awareness
- `filters.py` already extracts category from events tags (106 politics slugs)
- `calibration_logs` table already has category via JOIN to markets — Brier per category is queryable
- `base_rates.py` already computes calibration by price bucket — but not by category

## Architecture

### What Changes

```
scout/
├── domain/                          ← NEW: domain knowledge registry
│   ├── __init__.py                  
│   ├── registry.py                  ← DomainProfile lookup by category slug
│   ├── profiles/
│   │   ├── politics.py              ← POLITICS domain profile
│   │   ├── sports.py                ← SPORTS domain profile  
│   │   └── default.py               ← Fallback generic profile
│   └── types.py                     ← DomainProfile dataclass
├── context_engine.py                ← MODIFY: inject domain profile into system prompt
├── debate.py                        ← MODIFY: inject domain profile into Bear/Bull/Calibrator prompts
├── base_rates.py                    ← MODIFY: add per-category base rate computation
├── fair_value.py                    ← MODIFY: use category-specific base rate
└── trading/
    └── calibration.py               ← MODIFY: per-category Brier score breakdown in reports
```

### What Stays the Same
- Pipeline flow (fetch → filter → context → fair_value → debate) — unchanged
- MarketData, FilterResult, FairValueResult structures — unchanged  
- Paper trading, CLI commands, API endpoints — unchanged
- DB schema — no migrations needed (category already in markets table)

---

## Plan: 4 Steps

### Step 1: Domain Profile Types + Registry

Create `scout/domain/types.py` and `scout/domain/registry.py`.

**DomainProfile dataclass:**
```python
@dataclass
class DomainProfile:
    name: str                          # "politics", "sports", "default"
    display_name: str                  # "US Politics & Elections"
    
    # Context engine
    context_system_prompt: str         # Category-specific context aggregator prompt
    context_focus_areas: list[str]     # What to research (polls, injuries, etc.)
    
    # Debate agents  
    bear_domain_guidance: str          # Domain-specific bear case directions
    bull_domain_guidance: str          # Domain-specific bull case directions
    calibrator_domain_guidance: str    # What calibrator should weight
    
    # Calibration
    category_slugs: list[str]         # Which POLITICS_CATEGORIES slugs map here
    base_rate_adjustment: float       # Category-level bias correction (default 0.0)
```

**Registry:**
```python
def get_domain_profile(category_slug: str) -> DomainProfile:
    """Look up domain profile by category slug. Falls back to default."""
```

Maps the 106+ category slugs to domain profiles. Uses the consolidated POLITICS_CATEGORIES from the tech debt fix.

**Tests:** Profile lookup, fallback to default, all politics slugs resolve.

### Step 2: Politics Domain Profile

Create `scout/domain/profiles/politics.py` — the first and most important specialized profile.

**Context prompt additions:**
- Research polling data, fundraising numbers, endorsement patterns
- Check procedural timeline (committee votes, floor votes, signing deadlines)
- Identify historical precedents for similar legislation/elections
- Note institutional factors (party control, filibuster rules, judicial review)

**Bear guidance additions:**
- Historical base rates of similar proposals failing
- Procedural friction and legislative kill points
- Opposition fundraising and mobilization signals
- Timeline risks vs resolution date

**Bull guidance additions:**
- Sponsor coalition strength and whip counts
- Procedural momentum (committee passage, floor scheduling)
- Historical success rate of similar measures at this stage
- External pressure (public opinion, media, executive support)

**Calibrator guidance additions:**
- Weight procedural stage heavily (pre-committee vs post-floor-vote)
- Distinguish between elections (poll-driven) and legislation (process-driven)
- Account for partisan composition of relevant body

Also create `scout/domain/profiles/default.py` — the current generic behavior wrapped as a DomainProfile.

**Tests:** Profile content validation, prompt generation.

### Step 3: Wire Domain Profiles into Pipeline

Modify `context_engine.py` and `debate.py` to accept and use DomainProfile.

**context_engine.py changes:**
- `generate_context_report(market_data, domain_profile=None)` — new optional param
- If domain_profile provided, append `context_focus_areas` to system prompt
- If None, use default profile (backwards compatible)

**debate.py changes:**
- `run_debate(market_data, context_report, fair_value_result, domain_profile=None)`
- Inject `bear_domain_guidance` into Bear agent system prompt
- Inject `bull_domain_guidance` into Bull agent system prompt  
- Inject `calibrator_domain_guidance` into Calibrator system prompt
- If None, use default profile (backwards compatible)

**pipeline.py changes:**
- After `fetch_market_data`, look up `get_domain_profile(market.category)`
- Pass domain_profile through to `generate_context_report()` and `run_debate()`

**Tests:** Pipeline with politics profile vs default, verify prompts contain domain-specific content.

### Step 4: Per-Category Brier Tracking + Base Rates

Modify `base_rates.py` and `calibration.py` to support category-level breakdown.

**base_rates.py changes:**
- `compute_base_rate_table(category=None)` — optional category filter
- When category provided, only use resolved markets from that category for calibration
- Falls back to all-category table if insufficient samples (<20 per bucket)

**fair_value.py changes:**
- `compute_fair_value(market_data, llm_adjustment, category=None)` — try category-specific base rate first, fall back to global

**calibration.py / CLI changes:**
- `scout base-rates show` gets `--category` flag
- `scout base-rates show --category politics` shows politics-only calibration table
- Display sample size per bucket so you can see where data is thin

**Tests:** Category-filtered base rates, fallback logic, CLI flag.

---

## Execution Notes

- **Backwards compatible throughout** — every new param defaults to None/default, existing behavior preserved
- **No DB migrations** — category already exists in markets table
- **Sports profile is Step 5** (not in this plan) — build it after politics proves the pattern works
- **Start with politics** because that's where your data is and where the 106-slug whitelist already exists
- **POLITICS_CATEGORIES consolidation** (just completed in tech debt fix) is a prerequisite — this plan assumes a shared constant exists

## Verification Criteria

1. `scout analyze <politics-market-url>` uses politics-specific prompts (visible in debug log)
2. `scout analyze <non-politics-url>` falls back to default profile (no regression)
3. `scout scan` automatically picks the right profile per market category
4. `scout base-rates show --category politics` shows politics-only calibration
5. All existing tests still pass (backwards compatibility)
6. New tests cover: profile registry, prompt injection, category base rates, fallback logic
