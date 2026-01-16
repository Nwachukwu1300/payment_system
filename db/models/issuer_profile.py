"""
Issuer Profile Model.

Stores learned behavior profiles for issuers based on historical authorization data.
These profiles enable data-driven routing and retry optimization.
"""

from datetime import datetime
from decimal import Decimal
from typing import Optional
from uuid import uuid4

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from db.base import Base


class IssuerProfile(Base):
    """
    Learned issuer behavior profile.

    Captures issuer-specific authorization patterns from historical data.
    Versioned snapshots allow tracking changes over time.
    """

    __tablename__ = "issuer_profile"

    # Primary Key
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)

    # Foreign Keys
    issuer_id = Column(
        UUID(as_uuid=True), ForeignKey("issuer.id"), nullable=False, index=True
    )

    # Metadata
    snapshot_timestamp = Column(
        DateTime, nullable=False, index=True, default=datetime.utcnow
    )
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    # Volume & Confidence
    sample_size = Column(
        Integer,
        nullable=False,
        comment="Number of authorization attempts in learning window",
    )
    days_of_data = Column(
        Integer, nullable=False, comment="Number of days of historical data used"
    )
    confidence_score = Column(
        Numeric(5, 2),
        comment="Confidence in profile accuracy (0-100, based on sample size and variance)",
    )

    # Approval Rate - Overall
    approval_rate_overall = Column(
        Numeric(5, 2), comment="Overall approval rate across all amounts"
    )

    # Approval Rate - By Amount Band
    approval_rate_0_50 = Column(
        Numeric(5, 2), comment="Approval rate for amounts $0-50"
    )
    approval_rate_50_200 = Column(
        Numeric(5, 2), comment="Approval rate for amounts $50-200"
    )
    approval_rate_200_1000 = Column(
        Numeric(5, 2), comment="Approval rate for amounts $200-1000"
    )
    approval_rate_1000_plus = Column(
        Numeric(5, 2), comment="Approval rate for amounts $1000+"
    )

    # Sample Sizes by Amount Band (for confidence assessment)
    sample_size_0_50 = Column(Integer, comment="Sample size for $0-50 band")
    sample_size_50_200 = Column(Integer, comment="Sample size for $50-200 band")
    sample_size_200_1000 = Column(Integer, comment="Sample size for $200-1000 band")
    sample_size_1000_plus = Column(Integer, comment="Sample size for $1000+ band")

    # Decline Distribution
    soft_decline_rate = Column(
        Numeric(5, 2), comment="Percentage of attempts resulting in soft decline"
    )
    hard_decline_rate = Column(
        Numeric(5, 2), comment="Percentage of attempts resulting in hard decline"
    )
    fraud_decline_rate = Column(
        Numeric(5, 2),
        comment="Percentage of attempts declined for fraud/security (codes 57, 59)",
    )
    nsf_decline_rate = Column(
        Numeric(5, 2),
        comment="Percentage of attempts declined for insufficient funds (code 51)",
    )
    limit_decline_rate = Column(
        Numeric(5, 2),
        comment="Percentage of attempts declined for exceeds limit (code 61)",
    )

    # Retry Behavior
    retry_success_rate = Column(
        Numeric(5, 2),
        comment="Percentage of retried soft declines that eventually succeed",
    )
    retry_penalty_rate = Column(
        Numeric(5, 2),
        comment="Percentage of retries that result in worse outcome (e.g., soft -> hard)",
    )
    avg_retries_per_transaction = Column(
        Numeric(4, 2), comment="Average number of retry attempts per transaction"
    )
    retried_transaction_count = Column(
        Integer, comment="Number of transactions that had retry attempts"
    )

    # Latency Profile
    avg_latency_ms = Column(Integer, comment="Average response latency in milliseconds")
    p50_latency_ms = Column(Integer, comment="Median (P50) latency in milliseconds")
    p95_latency_ms = Column(Integer, comment="P95 latency in milliseconds")
    p99_latency_ms = Column(Integer, comment="P99 latency in milliseconds")
    timeout_rate = Column(
        Numeric(5, 2),
        comment="Percentage of attempts resulting in timeout (code 68)",
    )
    unavailable_rate = Column(
        Numeric(5, 2),
        comment="Percentage of attempts where issuer unavailable (code 91)",
    )

    # Segmentation (Rule-Based Classification)
    behavior_segment = Column(
        String(50),
        comment="Issuer behavior segment: retry_tolerant, retry_hostile, high_fraud_sensitivity, latency_sensitive, low_volume, standard",
    )
    risk_profile = Column(
        String(50),
        comment="Risk classification: conservative (low approval), balanced, permissive (high approval)",
    )

    # 3DS Uplift (Placeholder for Future)
    three_ds_uplift = Column(
        Numeric(5, 2),
        comment="Approval rate uplift when 3DS is used (placeholder for future implementation)",
    )
    three_ds_sample_size = Column(
        Integer,
        comment="Number of 3DS transactions in sample (placeholder for future implementation)",
    )

    # Notes
    notes = Column(
        Text,
        comment="Free-form notes about profile anomalies, warnings, or special conditions",
    )

    # Relationships
    issuer = relationship("Issuer", back_populates="profiles")

    # Indexes for common queries
    __table_args__ = (
        Index("ix_issuer_profile_issuer_snapshot", "issuer_id", "snapshot_timestamp"),
        Index("ix_issuer_profile_behavior_segment", "behavior_segment"),
        Index("ix_issuer_profile_created_at", "created_at"),
    )

    def __repr__(self) -> str:
        return (
            f"<IssuerProfile(id={self.id}, issuer_id={self.issuer_id}, "
            f"snapshot={self.snapshot_timestamp}, segment={self.behavior_segment})>"
        )

    @property
    def is_low_volume(self) -> bool:
        """Check if profile is based on low sample size."""
        return self.sample_size < 100

    @property
    def is_high_confidence(self) -> bool:
        """Check if profile has high confidence score."""
        return self.confidence_score is not None and self.confidence_score >= 80

    @property
    def retry_tolerance(self) -> str:
        """
        Classify retry tolerance based on retry metrics.

        Returns:
            "tolerant", "hostile", or "neutral"
        """
        if self.retry_success_rate is None or self.retry_penalty_rate is None:
            return "unknown"

        if self.retry_success_rate > 15 and self.retry_penalty_rate < 10:
            return "tolerant"
        elif self.retry_success_rate < 5 and self.retry_penalty_rate > 20:
            return "hostile"
        else:
            return "neutral"

    def amount_band_confidence(self, band: str) -> Optional[int]:
        """
        Get sample size for specific amount band.

        Args:
            band: Amount band ("0-50", "50-200", "200-1000", "1000+")

        Returns:
            Sample size for that band, or None if unknown
        """
        band_map = {
            "0-50": self.sample_size_0_50,
            "50-200": self.sample_size_50_200,
            "200-1000": self.sample_size_200_1000,
            "1000+": self.sample_size_1000_plus,
        }
        return band_map.get(band)

    def approval_rate_for_amount(self, amount: Decimal) -> Optional[Decimal]:
        """
        Get approval rate for specific transaction amount.

        Args:
            amount: Transaction amount

        Returns:
            Approval rate for that amount band, or overall rate if band-specific unavailable
        """
        if amount < 50:
            return self.approval_rate_0_50 or self.approval_rate_overall
        elif amount < 200:
            return self.approval_rate_50_200 or self.approval_rate_overall
        elif amount < 1000:
            return self.approval_rate_200_1000 or self.approval_rate_overall
        else:
            return self.approval_rate_1000_plus or self.approval_rate_overall
