"""
Card network model.

Represents card networks (Visa, Mastercard, etc.) that route transactions.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base
from db.models.enums import NetworkCode


class CardNetwork(Base):
    """
    Card network entity.

    Represents a card network that routes authorization requests
    between acquirers and issuers.

    Examples: Visa, Mastercard, American Express, Discover
    """

    __tablename__ = "card_network"

    # Primary key
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        comment="Unique network identifier",
    )

    # Network identification
    network_code: Mapped[NetworkCode] = mapped_column(
        Enum(NetworkCode, name="network_code_enum", create_type=True),
        unique=True,
        nullable=False,
        index=True,
        comment="Standardized network code",
    )

    name: Mapped[str] = mapped_column(
        String(100), nullable=False, comment="Network display name"
    )

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=datetime.utcnow,
        comment="When network was added to system",
    )

    def __repr__(self) -> str:
        return f"<CardNetwork(code={self.network_code}, name={self.name})>"
