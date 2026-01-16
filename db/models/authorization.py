"""
Authorization models.

Contains AuthorizationAttempt and AuthorizationResult models.
These are the core of the payment authorization flow.
"""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from db.base import Base
from db.models.enums import DeclineType, ResponseCode, RetryReason, ThreeDSStatus


class AuthorizationAttempt(Base):
    """
    Authorization attempt entity.

    Represents each attempt to authorize a transaction, including retries.
    One transaction can have multiple attempts (1st attempt, retry 1, retry 2, etc.).

    This is where retry logic and routing strategies are modeled.
    """

    __tablename__ = "authorization_attempt"

    # Primary key
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        comment="Unique attempt identifier",
    )

    # Foreign keys
    transaction_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("transaction.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Parent transaction",
    )

    acquirer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("acquirer.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="Acquirer routing this attempt",
    )

    network_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("card_network.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="Card network routing this attempt",
    )

    issuer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("issuer.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="Issuer making authorization decision",
    )

    # Attempt sequencing
    attempt_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        comment="Sequence number (1 = first attempt, 2 = first retry, etc.)",
    )

    # Transaction details (denormalized for analytics)
    amount: Mapped[Decimal] = mapped_column(
        Numeric(precision=12, scale=2),
        nullable=False,
        comment="Amount for this attempt",
    )

    currency: Mapped[str] = mapped_column(
        String(3), nullable=False, comment="Currency code"
    )

    country: Mapped[str] = mapped_column(
        String(2),
        nullable=False,
        index=True,
        comment="Country code (customer or merchant)",
    )

    mcc: Mapped[str] = mapped_column(
        String(4),
        nullable=False,
        index=True,
        comment="Merchant Category Code",
    )

    # Retry tracking
    is_retry: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        index=True,
        comment="True if this is a retry (attempt_number > 1)",
    )

    retry_reason: Mapped[RetryReason | None] = mapped_column(
        Enum(RetryReason, name="retry_reason_enum", create_type=True),
        nullable=True,
        index=True,
        comment="Reason for retry (null if not a retry)",
    )

    previous_attempt_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("authorization_attempt.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="Previous attempt in the retry chain (null if first attempt)",
    )

    # 3D Secure (3DS) tracking
    is_3ds_applied: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        index=True,
        comment="True if 3D Secure authentication was applied",
    )

    three_ds_version: Mapped[str | None] = mapped_column(
        String(10),
        nullable=True,
        comment="3DS version if applied (e.g., '2.0', '1.0')",
    )

    three_ds_status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="not_applied",
        index=True,
        comment="3DS authentication status (not_applied, frictionless, challenged, failed, abandoned)",
    )

    three_ds_authenticated: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        comment="True if customer successfully authenticated via 3DS",
    )

    liability_shift_applied: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        index=True,
        comment="True if 3DS succeeded and fraud liability shifted to issuer",
    )

    three_ds_latency_ms: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        comment="Additional latency from 3DS authentication flow (milliseconds)",
    )

    # Routing and optimization metadata
    # This will be used by ML models to learn optimal routing
    routing_strategy: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
        comment="Strategy used to route this attempt (for ML analysis)",
    )

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=datetime.utcnow,
        index=True,
        comment="When attempt was initiated",
    )

    # Relationships
    transaction: Mapped["Transaction"] = relationship(
        "Transaction", back_populates="authorization_attempts"
    )

    acquirer: Mapped["Acquirer"] = relationship("Acquirer", lazy="select")

    network: Mapped["CardNetwork"] = relationship("CardNetwork", lazy="select")

    issuer: Mapped["Issuer"] = relationship("Issuer", lazy="select")

    # Self-referential relationship for retry chain
    previous_attempt: Mapped["AuthorizationAttempt | None"] = relationship(
        "AuthorizationAttempt",
        remote_side=[id],
        foreign_keys=[previous_attempt_id],
        lazy="select",
    )

    # One-to-one with result
    result: Mapped["AuthorizationResult | None"] = relationship(
        "AuthorizationResult",
        back_populates="authorization_attempt",
        lazy="select",
        uselist=False,
    )

    payment_events: Mapped[list["PaymentEvent"]] = relationship(
        "PaymentEvent",
        lazy="select",
        back_populates="authorization_attempt",
        order_by="PaymentEvent.created_at",
    )

    chargebacks: Mapped[list["Chargeback"]] = relationship(
        "Chargeback",
        lazy="select",
        back_populates="authorization_attempt",
        order_by="Chargeback.initiated_at",
    )

    def __repr__(self) -> str:
        return (
            f"<AuthorizationAttempt(id={self.id}, "
            f"transaction_id={self.transaction_id}, "
            f"attempt_number={self.attempt_number}, "
            f"is_retry={self.is_retry})>"
        )


class AuthorizationResult(Base):
    """
    Authorization result entity.

    Represents the outcome of an authorization attempt.
    Separated from AuthorizationAttempt to handle cases where an attempt
    times out or errors before getting a result.

    This is a one-to-one relationship with AuthorizationAttempt.
    """

    __tablename__ = "authorization_result"

    # Primary key
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        comment="Unique result identifier",
    )

    # Foreign key (one-to-one with authorization_attempt)
    authorization_attempt_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("authorization_attempt.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
        comment="Authorization attempt this result belongs to",
    )

    # Result data
    approved: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        index=True,
        comment="True if approved, False if declined",
    )

    response_code: Mapped[ResponseCode] = mapped_column(
        Enum(ResponseCode, name="response_code_enum", create_type=True),
        nullable=False,
        index=True,
        comment="ISO 8583 response code from issuer",
    )

    decline_type: Mapped[DeclineType] = mapped_column(
        Enum(DeclineType, name="decline_type_enum", create_type=True),
        nullable=False,
        index=True,
        comment="Classification: approval, soft_decline, hard_decline",
    )

    decline_reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="Human-readable decline reason (if provided by issuer)",
    )

    # Performance metrics
    latency_ms: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        comment="Time from attempt start to result in milliseconds",
    )

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=datetime.utcnow,
        index=True,
        comment="When result was received",
    )

    # Relationships
    authorization_attempt: Mapped["AuthorizationAttempt"] = relationship(
        "AuthorizationAttempt", back_populates="result"
    )

    def __repr__(self) -> str:
        return (
            f"<AuthorizationResult(id={self.id}, "
            f"approved={self.approved}, "
            f"response_code={self.response_code}, "
            f"decline_type={self.decline_type})>"
        )
