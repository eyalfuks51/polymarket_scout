"""Paper trading package: slippage modeling and trade execution."""

from scout.trading.executor import InsufficientBalance, InsufficientBalanceError, PaperTradeExecutor
from scout.trading.slippage import apply_slippage, estimate_slippage

__all__ = [
    "estimate_slippage",
    "apply_slippage",
    "PaperTradeExecutor",
    "InsufficientBalanceError",
    "InsufficientBalance",
]
