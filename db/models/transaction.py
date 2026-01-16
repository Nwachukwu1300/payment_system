"""
Transaction model.

Represents a logical purchase intent that may have multiple authorization attempts.
"""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Numeric, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from db.base import Base


class Transaction(Base):
    """
    Transaction entity.

    Represents a single logical purchase intent from a customer.
    One transaction can have multiple authorization attempts (retries).

    This is the top-level entity in the payment flow.
    """

    __tablename__ = "transaction"

    # Primary key
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        comment="Unique transaction identifier",
    )

    # Foreign keys
    merchant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("merchant.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="Merchant receiving the payment",
    )

    # Transaction amount
    amount: Mapped[Decimal] = mapped_column(
        Numeric(precision=12, scale=2),
        nullable=False,
        comment="Transaction amount in smallest currency unit (e.g., cents)",
    )

    currency: Mapped[str] = mapped_column(
        String(3),
        nullable=False,
        index=True,
        comment="ISO 4217 currency code (e.g., USD, EUR, GBP)",
    )

    # Customer and card information
    # In production, PCI compliance requires special handling of card data
    customer_country: Mapped[str] = mapped_column(
        String(2),
        nullable=False,
        index=True,
        comment="ISO 3166-1 alpha-2 customer country code",
    )

    card_bin: Mapped[str] = mapped_column(
        String(6),
        nullable=False,
        index=True,
        comment="First 6 digits of card (Bank Identification Number)",
    )

    card_last4: Mapped[str] = mapped_column(
        String(4),
        nullable=False,
        comment="Last 4 digits of card (for reference only)",
    )

    # Merchant classification
    mcc: Mapped[str] = mapped_column(
        String(4),
        nullable=False,
        index=True,
        comment="Merchant Category Code for this transaction",
    )

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=datetime.utcnow,
        index=True,
        comment="When transaction was initiated",
    )

    # Relationships
    merchant: Mapped["Merchant"] = relationship(
        "Merchant", lazy="select", backref="transactions"
    )

    authorization_attempts: Mapped[list["AuthorizationAttempt"]] = relationship(
        "AuthorizationAttempt",
        lazy="select",
        back_populates="transaction",
        order_by="AuthorizationAttempt.attempt_number",
    )

    payment_events: Mapped[list["PaymentEvent"]] = relationship(
        "PaymentEvent",
        lazy="select",
        back_populates="transaction",
        order_by="PaymentEvent.created_at",
    )

    chargebacks: Mapped[list["Chargeback"]] = relationship(
        "Chargeback",
        lazy="select",
        back_populates="transaction",
        order_by="Chargeback.initiated_at",
    )

    def __repr__(self) -> str:
        return f"<Transaction(id={self.id}, amount={self.amount} {self.currency})>"
