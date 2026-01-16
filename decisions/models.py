"""
Decision engine data models.

Defines the structure for decision contexts, results, and reasoning.
"""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Optional
from uuid import UUID


class StrategyMode(str, Enum):
    """Decision strategy mode."""

    BASELINE = "baseline"  # Global rules only
    ISSUER_AWARE = "issuer_aware"  # Use issuer profiles


class DecisionType(str, Enum):
    """Type of decision being made."""

    RETRY = "retry"
    ROUTING = "routing"
    THREE_DS = "3ds"


@dataclass
class DecisionContext:
    """
    Context for making a decision.

    Contains all information needed to make an intelligent decision.
    """

    # Transaction details
    transaction_id: UUID
    amount: Decimal
    currency: str
    merchant_id: UUID

    # Issuer details
    issuer_id: UUID
    issuer_code: str
    issuer_name: str

    # Authorization attempt details
    attempt_number: int
    previous_response_code: Optional[str] = None
    previous_decline_type: Optional[str] = None
    previous_latency_ms: Optional[int] = None

    # Issuer profile (if available)
    issuer_profile_id: Optional[UUID] = None
    behavior_segment: Optional[str] = None
    retry_success_rate: Optional[Decimal] = None
    retry_penalty_rate: Optional[Decimal] = None
    approval_rate_overall: Optional[Decimal] = None
    approval_rate_for_amount: Optional[Decimal] = None
    timeout_rate: Optional[Decimal] = None
    unavailable_rate: Optional[Decimal] = None
    p95_latency_ms: Optional[int] = None

    # Routing context
    available_acquirers: list[UUID] = field(default_factory=list)
    current_acquirer_id: Optional[UUID] = None

    # Timestamp
    decision_timestamp: datetime = field(default_factory=datetime.utcnow)


@dataclass
class DecisionReason:
    """
    Explanation for a decision.

    Captures WHY a decision was made.
    """

    # Core reason
    reason_code: str
    reason_message: str

    # Profile metrics used (if any)
    profile_metrics: dict[str, any] = field(default_factory=dict)

    # Rule applied
    rule_name: Optional[str] = None
    rule_description: Optional[str] = None

    # Confidence
    confidence: Optional[str] = None  # "high", "medium", "low"


@dataclass
class DecisionResult:
    """
    Result of a decision.

    Contains the decision and full explanation.
    """

    # Decision type
    decision_type: DecisionType

    # Strategy used
    strategy_mode: StrategyMode

    # Decision outcome
    should_retry: Optional[bool] = None  # For retry decisions
    retry_delay_ms: Optional[int] = None  # For retry decisions
    selected_acquirer_id: Optional[UUID] = None  # For routing decisions
    use_3ds: Optional[bool] = None  # For 3DS decisions

    # Explanation
    reason: Optional[DecisionReason] = None

    # Metadata
    decision_timestamp: datetime = field(default_factory=datetime.utcnow)
    processing_time_ms: Optional[int] = None

    def to_dict(self) -> dict:
        """Convert to dictionary for logging."""
        return {
            "decision_type": self.decision_type.value,
            "strategy_mode": self.strategy_mode.value,
            "should_retry": self.should_retry,
            "retry_delay_ms": self.retry_delay_ms,
            "selected_acquirer_id": str(self.selected_acquirer_id)
            if self.selected_acquirer_id
            else None,
            "use_3ds": self.use_3ds,
            "reason_code": self.reason.reason_code if self.reason else None,
            "reason_message": self.reason.reason_message if self.reason else None,
            "profile_metrics": self.reason.profile_metrics if self.reason else {},
            "rule_name": self.reason.rule_name if self.reason else None,
            "confidence": self.reason.confidence if self.reason else None,
            "decision_timestamp": self.decision_timestamp.isoformat(),
            "processing_time_ms": self.processing_time_ms,
        }
