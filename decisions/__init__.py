"""
Decision engine for issuer-aware authorization decisions.

This module implements intelligent decision-making using learned issuer profiles.
All decisions are explainable and logged.
"""

from decisions.strategy import (
    DecisionStrategy,
    BaselineStrategy,
    IssuerAwareStrategy,
    get_active_strategy,
    set_active_strategy,
)
from decisions.models import (
    DecisionContext,
    DecisionResult,
    DecisionReason,
    StrategyMode,
)

__all__ = [
    "DecisionStrategy",
    "BaselineStrategy",
    "IssuerAwareStrategy",
    "get_active_strategy",
    "set_active_strategy",
    "DecisionContext",
    "DecisionResult",
    "DecisionReason",
    "StrategyMode",
]
