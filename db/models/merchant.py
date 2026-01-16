"""
Merchant model.

Represents merchants that accept card payments.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class Merchant(Base):
    """
    Merchant entity.

    Represents a business that accepts card payments through the platform.
    In a real system, this would include many more fields (business details,
    risk scoring, fee structures, etc.).
    """

    __tablename__ = "merchant"

    # Primary key
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        comment="Unique merchant identifier",
    )

    # Merchant identification
    merchant_code: Mapped[str] = mapped_column(
        String(50),
        unique=True,
        nullable=False,
        index=True,
        comment="External merchant code/ID",
    )

    name: Mapped[str] = mapped_column(
        String(255), nullable=False, comment="Merchant business name"
    )

    # Location and classification
    country: Mapped[str] = mapped_column(
        String(2),
        nullable=False,
        index=True,
        comment="ISO 3166-1 alpha-2 country code",
    )

    mcc: Mapped[str] = mapped_column(
        String(4),
        nullable=False,
        index=True,
        comment="Merchant Category Code (e.g., 5411 for grocery stores)",
    )

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=datetime.utcnow,
        comment="When merchant was onboarded",
    )

    def __repr__(self) -> str:
        return f"<Merchant(code={self.merchant_code}, name={self.name})>"
