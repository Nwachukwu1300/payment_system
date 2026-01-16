"""
Payment event model.

Immutable event log for all state changes in the payment lifecycle.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from db.base import Base
from db.models.enums import EventType


class PaymentEvent(Base):
    """
    Payment event entity.

    Immutable event log that tracks all state changes in the payment lifecycle.
    This enables full auditability, debugging, and analytics.

    Events are append-only and never updated or deleted.

    Design follows event sourcing principles where the full history
    of a transaction can be reconstructed from its events.
    """

    __tablename__ = "payment_event"

    # Primary key
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        comment="Unique event identifier",
    )

    # Foreign keys
    transaction_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("transaction.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Transaction this event belongs to",
    )

    authorization_attempt_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("authorization_attempt.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
        comment="Authorization attempt this event relates to (null for transaction-level events)",
    )

    # Event classification
    event_type: Mapped[EventType] = mapped_column(
        Enum(EventType, name="event_type_enum", create_type=True),
        nullable=False,
        index=True,
        comment="Type of event that occurred",
    )

    # Event payload
    # Using JSONB for flexibility - each event type can have different metadata
    event_data: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        comment="Event-specific data and metadata (flexible schema)",
    )

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=datetime.utcnow,
        index=True,
        comment="When event occurred (events are immutable)",
    )

    # Relationships
    transaction: Mapped["Transaction"] = relationship(
        "Transaction", back_populates="payment_events"
    )

    authorization_attempt: Mapped["AuthorizationAttempt | None"] = relationship(
        "AuthorizationAttempt", back_populates="payment_events"
    )

    def __repr__(self) -> str:
        return (
            f"<PaymentEvent(id={self.id}, "
            f"type={self.event_type}, "
            f"transaction_id={self.transaction_id})>"
        )
