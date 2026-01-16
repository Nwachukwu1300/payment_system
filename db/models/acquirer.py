"""
Acquirer model.

Represents acquiring banks/processors that facilitate merchant payments.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class Acquirer(Base):
    """
    Acquirer entity.

    Represents an acquiring bank or payment processor that works with
    merchants to process card transactions.

    The acquirer receives authorization requests from merchants and
    routes them to the appropriate card network.
    """

    __tablename__ = "acquirer"

    # Primary key
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        comment="Unique acquirer identifier",
    )

    # Acquirer identification
    acquirer_code: Mapped[str] = mapped_column(
        String(50),
        unique=True,
        nullable=False,
        index=True,
        comment="External acquirer code/ID",
    )

    name: Mapped[str] = mapped_column(
        String(255), nullable=False, comment="Acquirer institution name"
    )

    # Location
    country: Mapped[str] = mapped_column(
        String(2),
        nullable=False,
        index=True,
        comment="ISO 3166-1 alpha-2 country code",
    )

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=datetime.utcnow,
        comment="When acquirer was added to system",
    )

    def __repr__(self) -> str:
        return f"<Acquirer(code={self.acquirer_code}, name={self.name})>"
