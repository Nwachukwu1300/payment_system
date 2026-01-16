"""
Issuer model.

Represents issuing banks that authorize or decline transactions.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from db.base import Base


class Issuer(Base):
    """
    Issuer entity.

    Represents an issuing bank or financial institution that issues cards
    and makes authorization decisions.

    The issuer is the most critical entity for the ML learning engine,
    as we want to learn each issuer's behavior patterns.
    """

    __tablename__ = "issuer"

    # Primary key
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        comment="Unique issuer identifier",
    )

    # Issuer identification
    issuer_code: Mapped[str] = mapped_column(
        String(50),
        unique=True,
        nullable=False,
        index=True,
        comment="External issuer code/ID",
    )

    name: Mapped[str] = mapped_column(
        String(255), nullable=False, comment="Issuer institution name"
    )

    # Location
    country: Mapped[str] = mapped_column(
        String(2),
        nullable=False,
        index=True,
        comment="ISO 3166-1 alpha-2 country code of issuer headquarters",
    )

    # Card BIN (Bank Identification Number) ranges
    # In production, this would be in a separate table with proper range queries
    # For simulation, JSONB is sufficient
    bin_ranges: Mapped[dict] = mapped_column(
        JSONB,
        nullable=True,
        comment="JSON array of BIN ranges this issuer owns (e.g., ['400000-400999'])",
    )

    # Notes for simulation configuration
    notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="Internal notes about issuer behavior for simulation",
    )

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=datetime.utcnow,
        comment="When issuer was added to system",
    )

    # Relationships
    profiles = relationship("IssuerProfile", back_populates="issuer", lazy="select")

    def __repr__(self) -> str:
        return f"<Issuer(code={self.issuer_code}, name={self.name}, country={self.country})>"
