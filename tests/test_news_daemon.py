"""Unit tests for HourlyCostBudget and BudgetExhausted in scout.news_daemon.

Tests must not import APScheduler or start any scheduler.
"""

from unittest.mock import patch, MagicMock
import pytest

from scout.news_daemon import HourlyCostBudget, BudgetExhausted


class TestHourlyCostBudget:
    """Tests for HourlyCostBudget hourly Sonnet call tracker."""

    def test_charges_up_to_cap_without_raising(self):
        """Test 1: Charging exactly up to cap raises no exception."""
        budget = HourlyCostBudget(cap=5)
        for _ in range(5):
            budget.charge(1)  # Should not raise

    def test_exceeding_cap_raises_budget_exhausted(self):
        """Test 2: Charging one more than cap raises BudgetExhausted on the 6th call."""
        budget = HourlyCostBudget(cap=5)
        for _ in range(5):
            budget.charge(1)
        with pytest.raises(BudgetExhausted):
            budget.charge(1)  # 6th call should raise

    def test_budget_resets_when_hour_changes(self):
        """Test 3: Budget resets when the clock hour changes."""
        mock_dt = MagicMock()
        mock_dt.now.return_value.hour = 10  # Start at hour 10

        with patch("scout.news_daemon.datetime", mock_dt):
            budget = HourlyCostBudget(cap=5)
            # Exhaust the cap in hour 10
            for _ in range(5):
                budget.charge(1)

            # Simulate hour change to 11
            mock_dt.now.return_value.hour = 11
            # Should succeed again after reset
            budget.charge(1)  # Should not raise

    def test_charge_n_counts_n_calls_not_one(self):
        """Test 4: charge(n) counts n calls, not 1."""
        budget = HourlyCostBudget(cap=5)
        budget.charge(3)  # 3 used
        with pytest.raises(BudgetExhausted):
            budget.charge(3)  # 6 total — exceeds cap of 5

    def test_budget_exhausted_message_contains_cap(self):
        """Test 5: BudgetExhausted carries a message containing the cap value."""
        cap = 5
        budget = HourlyCostBudget(cap=cap)
        for _ in range(5):
            budget.charge(1)
        with pytest.raises(BudgetExhausted, match=str(cap)):
            budget.charge(1)
