"""
Chargeback data model.

Represents chargebacks in the payment system lifecycle.
Chargebacks occur weeks after the original transaction and provide
delayed fraud signals for analytics.
"""

from datetime import datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from db.base import Base
from db.models.enums import ChargebackReasonCode, ChargebackStatus


class Chargeback(Base):
    """
    Chargeback record.

    Represents a chargeback dispute initiated by the cardholder.
    Chargebacks can be fraud-related or non-fraud disputes.

    Lifecycle:
    1. INITIATED: Cardholder disputes transaction
    2. UNDER_REVIEW: Merchant has opportunity to respond
    3. REPRESENTMENT: Merchant contests with evidence (optional)
    4. RESOLVED: Final outcome (merchant win/loss)

    Timing:
    - Chargebacks appear 2-12 weeks after original transaction
    - Review period: 1-4 weeks
    - Representment (if merchant contests): 2-6 weeks
    - Resolution: Additional 1-4 weeks

    This creates realistic delay in fraud label availability.
    """

    __tablename__ = "chargeback"

    # Primary key
    id: Mapped[UUID] = mapped_column(
        primary_key=True,
        default=uuid4,
        comment="Unique chargeback identifier",
    )

    # Foreign keys
    transaction_id: Mapped[UUID] = mapped_column(
        ForeignKey("transaction.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Original transaction that was charged back",
    )

    authorization_attempt_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("authorization_attempt.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="Authorization attempt that approved the transaction (if any)",
    )

    # Chargeback details
    reason_code: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
        comment="Chargeback reason code (fraud vs non-fraud categorization)",
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default=ChargebackStatus.INITIATED.value,
        index=True,
        comment="Current lifecycle status",
    )

    is_fraud: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        index=True,
        comment="True if reason code indicates fraud (derived from reason_code)",
    )

    # Financial impact
    chargeback_amount: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
        comment="Amount disputed by cardholder",
    )

    chargeback_fee: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
        default=Decimal("25.00"),
        comment="Fee charged to merchant for chargeback",
    )

    # Lifecycle timestamps
    initiated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        index=True,
        comment="When chargeback was initiated by cardholder",
    )

    review_started_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="When merchant review period started",
    )

    representment_submitted_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="When merchant submitted representment (if contested)",
    )

    resolved_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
        comment="When chargeback was resolved",
    )

    # Outcome
    merchant_won: Mapped[Optional[bool]] = mapped_column(
        Boolean,
        nullable=True,
        comment="True if merchant won representment, False if lost, None if unresolved",
    )

    final_amount_lost: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(10, 2),
        nullable=True,
        comment="Final amount merchant lost (chargeback_amount + fee if lost, fee only if won, None if unresolved)",
    )

    # Additional context
    cardholder_description: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Cardholder's description of dispute reason",
    )

    merchant_response: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Merchant's response or representment evidence",
    )

    network_case_id: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        comment="Card network's case identifier",
    )

    # Metadata
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        comment="When this record was created",
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
        comment="When this record was last updated",
    )

    # Relationships
    transaction: Mapped["Transaction"] = relationship(
        "Transaction",
        back_populates="chargebacks",
        lazy="selectin",
    )

    authorization_attempt: Mapped[Optional["AuthorizationAttempt"]] = relationship(
        "AuthorizationAttempt",
        back_populates="chargebacks",
        lazy="selectin",
    )

    def __repr__(self) -> str:
        return (
            f"<Chargeback(id={self.id}, "
            f"transaction_id={self.transaction_id}, "
            f"reason={self.reason_code}, "
            f"status={self.status}, "
            f"is_fraud={self.is_fraud})>"
        )

    @property
    def days_since_transaction(self) -> Optional[int]:
        """
        Calculate days between transaction and chargeback initiation.

        This represents the delay in fraud signal availability.

        Returns:
            Number of days, or None if transaction relationship not loaded
        """
        if not self.transaction:
            return None

        delta = self.initiated_at - self.transaction.created_at
        return delta.days

    @property
    def days_to_resolution(self) -> Optional[int]:
        """
        Calculate days from initiation to resolution.

        Returns:
            Number of days, or None if not yet resolved
        """
        if not self.resolved_at:
            return None

        delta = self.resolved_at - self.initiated_at
        return delta.days

    @property
    def was_representment_attempted(self) -> bool:
        """
        Check if merchant attempted representment.

        Returns:
            True if merchant submitted representment evidence
        """
        return self.representment_submitted_at is not None

    @property
    def is_resolved(self) -> bool:
        """
        Check if chargeback is resolved.

        Returns:
            True if status indicates resolution
        """
        return self.status in (
            ChargebackStatus.RESOLVED_MERCHANT_WIN.value,
            ChargebackStatus.RESOLVED_MERCHANT_LOSS.value,
            ChargebackStatus.EXPIRED.value,
        )

    def derive_fraud_label(self) -> bool:
        """
        Derive fraud label for the original transaction.

        Only fraud chargebacks create fraud labels.
        Non-fraud disputes (product issues, etc.) do not indicate fraud.

        Returns:
            True if this chargeback indicates the transaction was fraudulent
        """
        return self.is_fraud

    @classmethod
    def is_fraud_reason_code(cls, reason_code: ChargebackReasonCode) -> bool:
        """
        Determine if a reason code indicates fraud.

        Args:
            reason_code: Chargeback reason code

        Returns:
            True if reason code indicates fraud
        """
        fraud_codes = {
            ChargebackReasonCode.FRAUD_CARD_NOT_PRESENT,
            ChargebackReasonCode.FRAUD_CARD_STOLEN,
            ChargebackReasonCode.FRAUD_ACCOUNT_TAKEOVER,
        }
        return reason_code in fraud_codes
