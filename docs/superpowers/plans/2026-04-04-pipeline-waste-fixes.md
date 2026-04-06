# Pipeline Waste Fixes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Eliminate wasted AI spend by filtering expired markets, deactivating resolved markets, persisting category data, and short-circuiting Tier 2 when Kelly sizing would produce $0.

**Architecture:** Four independent fixes touching the candidate query, market lifecycle, Gamma fetch path, and the Tier 1 -> Tier 2 gate. Each fix is self-contained with its own tests and commit.

**Tech Stack:** Python 3.12, SQLAlchemy, pytest, pytest-asyncio

---

## File Structure

| File | Role | Tasks |
|------|------|-------|
| `scout/cli/bridge.py` | Candidate query + market deactivation | 1, 2 |
| `scout/analysis/pipeline.py` | Tier 2 gate with Kelly pre-check | 4 |
| `scout/analysis/rules.py` | Extract Kelly feasibility check | 4 |
| `scout/cli/daily.py` | Switch to events endpoint for category | 3 |
| `tests/test_bridge.py` | Tests for fixes 1 and 2 | 1, 2 |
| `tests/test_pipeline.py` | Test for Tier 2 skip | 4 |
| `tests/test_daily.py` | Test for events endpoint switch | 3 |

---

### Task 1: Filter Expired Markets from Candidates

**Files:**
- Modify: `scout/cli/bridge.py:76-89` (add `end_date > now` filter)
- Modify: `tests/test_bridge.py` (add expired-market test)

- [ ] **Step 1: Write the failing test**

In `tests/test_bridge.py`, add a test to the `TestGetCandidatesFromDb` class that seeds an expired market and confirms it's excluded:

```python
def test_excludes_expired_markets(self, session):
    """Markets with end_date in the past should not appear as candidates."""
    # Seed an expired market
    expired = MarketRow(
        condition_id="cond-expired",
        question="Already over?",
        description="This ended yesterday.",
        category="politics",
        slug="already-over",
        volume_24h=20_000.0,
        liquidity=10_000.0,
        end_date=_utcnow() - datetime.timedelta(hours=2),
        active=True,  # still marked active, but end_date has passed
    )
    session.add(expired)
    session.flush()
    snapshot = MarketSnapshotRow(
        condition_id="cond-expired",
        yes_price=0.95,
        no_price=0.05,
        volume_24h=20_000.0,
        liquidity=10_000.0,
        scanned_at=_utcnow(),
    )
    session.add(snapshot)
    session.commit()

    result = get_candidates_from_db(session)
    assert not any(c["condition_id"] == "cond-expired" for c in result)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/Scripts/python.exe -m pytest tests/test_bridge.py::TestGetCandidatesFromDb::test_excludes_expired_markets -v`
Expected: FAIL (expired market currently included)

- [ ] **Step 3: Add end_date filter to get_candidates_from_db**

In `scout/cli/bridge.py`, add one filter line after line 87:

```python
# Current (line 87):
.filter(MarketRow.active.is_(True))

# Change to:
.filter(MarketRow.active.is_(True))
.filter(MarketRow.end_date > now)
```

Note: `now` is already computed on line 62 as `datetime.datetime.now(datetime.UTC)`. The `end_date` column stores naive datetimes (line 86 of daily.py strips tzinfo), so we also need a naive `now` for the comparison. Change line 62 to:

```python
now = datetime.datetime.now(datetime.UTC)
now_naive = now.replace(tzinfo=None)
```

Then use `now_naive` in the filter:

```python
.filter(MarketRow.end_date > now_naive)
```

Keep `now` (tz-aware) for the `hours_to_expiry` calculation below on lines 95-99.

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/Scripts/python.exe -m pytest tests/test_bridge.py -v`
Expected: ALL PASS including the new test

- [ ] **Step 5: Commit**

```bash
git add scout/cli/bridge.py tests/test_bridge.py
git commit -m "fix: filter expired markets from candidate query

Markets past end_date were still analyzed, wasting AI spend.
Add end_date > now filter to get_candidates_from_db()."
```

---

### Task 2: Deactivate Expired Markets in Stage 3

**Files:**
- Modify: `scout/cli/bridge.py` (add `deactivate_expired_markets` function)
- Modify: `scout/cli/daily.py` (call it at start of Stage 3)
- Modify: `tests/test_bridge.py` (add deactivation test)

- [ ] **Step 1: Write the failing test**

In `tests/test_bridge.py`, add a new test class:

```python
class TestDeactivateExpiredMarkets:
    def test_deactivates_past_end_date(self, session):
        """Markets with end_date in the past should be set active=False."""
        expired = MarketRow(
            condition_id="cond-expired",
            question="Already over?",
            description="This ended yesterday.",
            category="politics",
            slug="already-over",
            volume_24h=20_000.0,
            liquidity=10_000.0,
            end_date=_utcnow() - datetime.timedelta(hours=2),
            active=True,
        )
        session.add(expired)
        session.commit()

        from scout.cli.bridge import deactivate_expired_markets

        count = deactivate_expired_markets(session)
        assert count == 1

        session.refresh(expired)
        assert expired.active is False

    def test_leaves_future_markets_active(self, session):
        """Markets with end_date in the future should remain active."""
        future = MarketRow(
            condition_id="cond-future",
            question="Still going?",
            description="Ends next week.",
            category="politics",
            slug="still-going",
            volume_24h=20_000.0,
            liquidity=10_000.0,
            end_date=_utcnow() + datetime.timedelta(days=7),
            active=True,
        )
        session.add(future)
        session.commit()

        from scout.cli.bridge import deactivate_expired_markets

        count = deactivate_expired_markets(session)
        assert count == 0

        session.refresh(future)
        assert future.active is True
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/Scripts/python.exe -m pytest tests/test_bridge.py::TestDeactivateExpiredMarkets -v`
Expected: FAIL (ImportError, function doesn't exist)

- [ ] **Step 3: Implement deactivate_expired_markets**

In `scout/cli/bridge.py`, add after `get_candidates_from_db`:

```python
def deactivate_expired_markets(session: Session) -> int:
    """Set active=False for markets whose end_date has passed.

    Returns:
        Count of markets deactivated.
    """
    now_naive = datetime.datetime.now(datetime.UTC).replace(tzinfo=None)
    expired = (
        session.query(MarketRow)
        .filter(MarketRow.active.is_(True), MarketRow.end_date <= now_naive)
        .all()
    )
    for market in expired:
        market.active = False
    if expired:
        session.commit()
        logger.info("Deactivated %d expired markets", len(expired))
    return len(expired)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/Scripts/python.exe -m pytest tests/test_bridge.py::TestDeactivateExpiredMarkets -v`
Expected: PASS

- [ ] **Step 5: Wire into daily Stage 3**

In `scout/cli/daily.py`, at the top of the Stage 3 block (find the `# --- Stage 3` comment or the portfolio management section), add:

```python
from scout.cli.bridge import deactivate_expired_markets

deactivated = deactivate_expired_markets(session)
stats["deactivated"] = deactivated
```

This goes right before `portfolio_manager = PortfolioManager(...)` so expired markets are cleaned up before portfolio operations.

- [ ] **Step 6: Run full test suite**

Run: `.venv/Scripts/python.exe -m pytest tests/test_bridge.py tests/test_daily.py -v`
Expected: ALL PASS

- [ ] **Step 7: Commit**

```bash
git add scout/cli/bridge.py scout/cli/daily.py tests/test_bridge.py
git commit -m "fix: deactivate markets past end_date in Stage 3

Adds deactivate_expired_markets() called at start of Stage 3.
Prevents re-analyzing dead markets across future runs."
```

---

### Task 3: Persist Category via Events Endpoint

**Files:**
- Modify: `scout/cli/daily.py:204` (switch `fetch_active_markets` to `fetch_active_markets_via_events`)
- Modify: `tests/test_daily.py` (verify events endpoint is called)

The daily scan currently calls `gamma_client.fetch_active_markets()` which hits the `/markets` endpoint. This endpoint does NOT return tag/category data. The `/events` endpoint (`fetch_active_markets_via_events`) does. The v2 pipeline already uses it (see `scout/pipeline.py:225`).

- [ ] **Step 1: Write the failing test**

In `tests/test_daily.py` (create if needed, or add to existing), add a test that verifies the daily scan calls the events endpoint:

```python
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from scout.clients.gamma import GammaClient


class TestDailyScanUsesEventsEndpoint:
    @pytest.mark.asyncio
    async def test_stage1_calls_fetch_active_markets_via_events(self):
        """Stage 1 should use the /events endpoint to get category data."""
        from scout.cli.daily import _run_stage1

        mock_gamma = MagicMock(spec=GammaClient)
        mock_gamma.fetch_active_markets_via_events = AsyncMock(return_value=[])
        mock_gamma.close = AsyncMock()

        mock_session = MagicMock()

        await _run_stage1(mock_session, mock_gamma, MagicMock())

        mock_gamma.fetch_active_markets_via_events.assert_called_once()
```

Note: If `_run_stage1` is not currently a standalone function (Stage 1 is inline in `daily_scan`), this test needs to verify at a higher level. Check the actual daily.py structure first and adjust — the key assertion is that `fetch_active_markets_via_events` is called, not `fetch_active_markets`.

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/Scripts/python.exe -m pytest tests/test_daily.py::TestDailyScanUsesEventsEndpoint -v`
Expected: FAIL (either the function doesn't exist, or it calls the wrong method)

- [ ] **Step 3: Switch to events endpoint**

In `scout/cli/daily.py`, line 204, change:

```python
# Before:
all_markets = await gamma_client.fetch_active_markets()

# After:
all_markets = await gamma_client.fetch_active_markets_via_events()
```

That's it. The `_persist_markets` function (line 82) already saves `market.category`, and the events endpoint already populates `category` from tags. The filter_markets call on line 205 works identically on both return types (both return `list[Market]`).

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/Scripts/python.exe -m pytest tests/test_daily.py -v`
Expected: PASS

- [ ] **Step 5: Verify category now populates in DB**

Quick manual sanity check after a local run — the real verification is that `markets.category` is no longer NULL for freshly scanned markets. The test covers the code path; end-to-end validation happens on next scheduled run.

- [ ] **Step 6: Commit**

```bash
git add scout/cli/daily.py tests/test_daily.py
git commit -m "fix: switch daily scan to /events endpoint for category data

The /markets endpoint returns no tag/category info, leaving
markets.category NULL. The /events endpoint provides it."
```

---

### Task 4: Skip Tier 2 When Kelly Would Produce $0

**Files:**
- Modify: `scout/analysis/rules.py` (extract `kelly_feasible` class method)
- Modify: `scout/analysis/pipeline.py:181-190` (pre-check before Tier 2)
- Modify: `tests/test_pipeline.py` (test the skip)

The problem: Tier 1 says prob=22%, Tier 2 says prob=16%, averaged to 19%. Kelly at 19% with balance=$155 produces $2.46 — below the $5 min_trade_size. We paid for an Opus call that could never produce a trade.

The fix: before calling Tier 2, check if the **Tier 1 probability alone** could produce a Kelly size >= min_trade_size. If not, Tier 2 (which averages with Tier 1 and can only bring the probability closer to market) can't help either.

- [ ] **Step 1: Write failing test for kelly_feasible**

In `tests/test_pipeline.py`, add:

```python
class TestKellyFeasibility:
    def test_feasible_when_edge_large(self):
        """Large edge should be feasible."""
        from scout.analysis.rules import RulesEngine, RulesConfig

        config = RulesConfig()
        engine = RulesEngine(config=config, balance=155.0)
        assert engine.kelly_feasible(ai_probability_pct=65, market_price=0.40) is True

    def test_infeasible_when_edge_tiny(self):
        """Tiny edge that produces sub-$5 Kelly should be infeasible."""
        from scout.analysis.rules import RulesEngine, RulesConfig

        config = RulesConfig()
        engine = RulesEngine(config=config, balance=155.0)
        # prob=22%, price=0.135 -> Kelly = 0.25 * (0.22-0.135)/(1-0.135) * 155 = $2.46
        assert engine.kelly_feasible(ai_probability_pct=22, market_price=0.135) is False

    def test_infeasible_when_no_edge(self):
        """No edge (p <= q) should be infeasible."""
        from scout.analysis.rules import RulesEngine, RulesConfig

        config = RulesConfig()
        engine = RulesEngine(config=config, balance=155.0)
        assert engine.kelly_feasible(ai_probability_pct=30, market_price=0.40) is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/Scripts/python.exe -m pytest tests/test_pipeline.py::TestKellyFeasibility -v`
Expected: FAIL (AttributeError, `kelly_feasible` doesn't exist)

- [ ] **Step 3: Implement kelly_feasible on RulesEngine**

In `scout/analysis/rules.py`, add method to `RulesEngine`:

```python
def kelly_feasible(self, ai_probability_pct: int, market_price: float) -> bool:
    """Check if a probability/price combination could produce a viable trade.

    Returns True if the Kelly formula would produce a size >= min_trade_size.
    Used as a cheap pre-check before expensive Tier 2 analysis.
    """
    p = ai_probability_pct / 100.0
    return self._kelly_size(p=p, q=market_price) >= self.config.min_trade_size
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/Scripts/python.exe -m pytest tests/test_pipeline.py::TestKellyFeasibility -v`
Expected: PASS

- [ ] **Step 5: Write failing test for Tier 2 skip**

In `tests/test_pipeline.py`, add:

```python
class TestTier2KellyGate:
    @pytest.mark.asyncio
    async def test_skips_tier2_when_kelly_infeasible(self):
        """Tier 2 should not be called if Tier 1 prob can't produce a viable Kelly size."""
        config = _make_rules_config()
        # Tiny balance so Kelly is always below min_trade_size
        pipeline = AnalysisPipeline(config=config, balance=10.0, session=MagicMock())

        # Tier 1 returns prob=22 on a 0.135 market — Kelly infeasible at $10 balance
        tier1_analysis = _make_analysis(probability=22, confidence="MEDIUM")
        candidate = _make_candidate(yes_price=0.135)

        pipeline._claude_runner.run_tier1 = AsyncMock(return_value=tier1_analysis)
        pipeline._claude_runner.run_tier2 = AsyncMock()
        pipeline._whale_tracker.get_signal = AsyncMock(return_value=None)

        recs, _ = await pipeline.run([candidate])

        pipeline._claude_runner.run_tier2.assert_not_called()
```

- [ ] **Step 6: Run test to verify it fails**

Run: `.venv/Scripts/python.exe -m pytest tests/test_pipeline.py::TestTier2KellyGate -v`
Expected: FAIL (Tier 2 is still called)

- [ ] **Step 7: Add Kelly pre-check before Tier 2 in pipeline**

In `scout/analysis/pipeline.py`, in the Tier 2 loop (around line 181), add a check before the `run_tier2` call:

```python
for item in tier1_results:
    condition_id = item.get("condition_id", "?")

    if tier2_count >= self._max_tier2_per_run:
        logger.info(
            "Tier 2 limit reached (%d); skipping %s and remaining candidates",
            self._max_tier2_per_run,
            condition_id,
        )
        break

    # Pre-check: would Tier 1 probability alone produce a viable Kelly size?
    if not self._rules_engine.kelly_feasible(
        ai_probability_pct=item["tier1_analysis"].probability,
        market_price=item["yes_price"],
    ):
        logger.info(
            "Skipped %s: Tier 1 prob %d%% at price %.3f infeasible for Kelly sizing",
            condition_id,
            item["tier1_analysis"].probability,
            item["yes_price"],
        )
        continue

    tier2_analysis = await self._claude_runner.run_tier2(item)
    tier2_count += 1
    # ... rest unchanged
```

- [ ] **Step 8: Run test to verify it passes**

Run: `.venv/Scripts/python.exe -m pytest tests/test_pipeline.py::TestTier2KellyGate -v`
Expected: PASS

- [ ] **Step 9: Run full test suite**

Run: `.venv/Scripts/python.exe -m pytest tests/ -v`
Expected: ALL PASS

- [ ] **Step 10: Commit**

```bash
git add scout/analysis/rules.py scout/analysis/pipeline.py tests/test_pipeline.py
git commit -m "fix: skip Tier 2 when Kelly sizing would produce zero trade

Adds kelly_feasible() pre-check before expensive Opus calls.
Saves ~$0.30+ per infeasible candidate (e.g. Scheffler $0 trade)."
```

---

## Verification

After all 4 tasks, run:

```bash
.venv/Scripts/python.exe -m pytest tests/ -v
```

All tests should pass. On the next scheduled daily run, expect:
- Fewer candidates (expired markets excluded)
- No re-analysis of BitBoy, Poland WC, Italy WC
- Category populated for newly scanned markets
- Tier 2 calls only for candidates that can produce viable trades
- Lower total AI cost per run
