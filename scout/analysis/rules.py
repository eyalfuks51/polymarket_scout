"""Rules engine with fractional Kelly position sizing."""

from __future__ import annotations

from dataclasses import dataclass, field

from scout.config import RulesConfig


@dataclass
class RulesResult:
    """Result of evaluating trading rules for a market opportunity."""

    passed: bool
    failures: list[str] = field(default_factory=list)
    position_size_usd: float = 0.0


class RulesEngine:
    """Evaluates all trading rules and computes Kelly-sized positions.

    Checks all rules from RulesConfig and collects every failure rather
    than short-circuiting on the first one.
    """

    def __init__(self, config: RulesConfig, balance: float) -> None:
        """Initialize the rules engine.

        Args:
            config: RulesConfig instance with trading parameters.
            balance: Current portfolio balance in USD.
        """
        self.config = config
        self.balance = balance

    def evaluate(
        self,
        edge: float,
        confidence: str,
        market_price: float,
        liquidity: float,
        hours_to_expiry: float,
        open_positions: int,
        ai_probability: int,
    ) -> RulesResult:
        """Evaluate all rules and return a structured PASS/FAIL result.

        Args:
            edge: Calculated edge (ai_prob - market_price - fee).
            confidence: AI confidence level ("HIGH", "MEDIUM", "LOW").
            market_price: Current market price (0.0-1.0).
            liquidity: Market liquidity in USD.
            hours_to_expiry: Hours until market expiry.
            open_positions: Current number of open positions.
            ai_probability: AI probability estimate (0-100 integer).

        Returns:
            RulesResult with passed flag, list of failures, and position size.
        """
        failures: list[str] = []

        # AI-04: LOW confidence always fails
        if confidence == "LOW":
            failures.append("confidence is LOW (must be MEDIUM or HIGH)")

        # Edge rule
        if edge < self.config.min_edge:
            failures.append(
                f"edge {edge:.4f} below minimum {self.config.min_edge}"
            )

        # Liquidity rule
        if liquidity < self.config.min_liquidity:
            failures.append(
                f"liquidity {liquidity:.0f} below minimum {self.config.min_liquidity:.0f}"
            )

        # Time to expiry rule
        if hours_to_expiry < self.config.min_hours_to_expiry:
            failures.append(
                f"hours_to_expiry {hours_to_expiry:.1f} below minimum "
                f"{self.config.min_hours_to_expiry}"
            )

        # Open positions rule
        if open_positions >= self.config.max_open_positions:
            failures.append(
                f"open_positions {open_positions} at or above maximum "
                f"{self.config.max_open_positions}"
            )

        # Market price bounds
        if market_price > self.config.max_price:
            failures.append(
                f"market_price {market_price} above maximum {self.config.max_price}"
            )
        if market_price < self.config.min_price:
            failures.append(
                f"market_price {market_price} below minimum {self.config.min_price}"
            )

        if failures:
            return RulesResult(passed=False, failures=failures, position_size_usd=0.0)

        # All rules passed — compute Kelly position size
        p = ai_probability / 100.0
        q = market_price
        size = self._kelly_size(p=p, q=q)
        return RulesResult(passed=True, failures=[], position_size_usd=size)

    def kelly_feasible(self, ai_probability_pct: int, market_price: float) -> bool:
        """Check if a probability/price combination could produce a viable trade.

        Returns True if the Kelly formula would produce a size >= min_trade_size.
        Used as a cheap pre-check before expensive Tier 2 analysis.
        """
        p = ai_probability_pct / 100.0
        return self._kelly_size(p=p, q=market_price) >= self.config.min_trade_size

    def _kelly_size(self, p: float, q: float) -> float:
        """Compute fractional Kelly position size in USD.

        Uses the binary Kelly formula: f* = (p - q) / (1 - q)
        Applies 0.25x fractional factor, caps at max_trade_size and
        max_position_pct * balance, returns 0.0 if below min_trade_size.

        Args:
            p: AI-estimated win probability (0.0-1.0).
            q: Market price / implied probability (0.0-1.0).

        Returns:
            Position size in USD, or 0.0 if no edge or below min size.
        """
        # Guard: no edge or degenerate prices
        if p <= q or q >= 1.0:
            return 0.0

        denominator = 1.0 - q
        full_kelly = (p - q) / denominator

        # Fractional Kelly (0.25x)
        fractional = 0.25 * full_kelly

        # Size in USD
        size = fractional * self.balance

        # Cap at minimum of max_trade_size and max_position_pct * balance
        cap = min(self.config.max_trade_size, self.config.max_position_pct * self.balance)
        size = min(size, cap)

        # RULES-04: bankroll protection — discard if below min_trade_size
        if size < self.config.min_trade_size:
            return 0.0

        return size
