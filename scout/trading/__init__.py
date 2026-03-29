"""Paper trading package: slippage modeling, trade execution, portfolio management."""

from scout.trading.calibration import CalibrationTracker
from scout.trading.executor import InsufficientBalance, InsufficientBalanceError, PaperTradeExecutor
from scout.trading.portfolio import PortfolioManager
from scout.trading.slippage import apply_slippage, estimate_slippage

__all__ = [
    "estimate_slippage",
    "apply_slippage",
    "PaperTradeExecutor",
    "InsufficientBalanceError",
    "InsufficientBalance",
    "PortfolioManager",
    "CalibrationTracker",
]
