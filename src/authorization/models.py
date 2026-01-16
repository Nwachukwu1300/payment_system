"""
Data models for the authorization pipeline.

These are Pydantic models representing the data flowing through
the authorization pipeline, NOT database models.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, Field

from db.models.enums import DeclineType, NetworkCode, ResponseCode


class AuthorizationRequest(BaseModel):
    """
    Request to authorize a payment.

    This comes from the merchant and initiates the authorization flow.
    """

    # Transaction identification
    transaction_id: uuid.UUID = Field(
        default_factory=uuid.uuid4, description="Unique transaction ID"
    )
    trace_id: uuid.UUID = Field(
        default_factory=uuid.uuid4, description="Trace ID for this auth attempt"
    )

    # Merchant information
    merchant_id: uuid.UUID = Field(description="Merchant requesting authorization")

    # Card information
    card_bin: str = Field(description="First 6 digits of card", min_length=6, max_length=6)
    card_last4: str = Field(description="Last 4 digits of card", min_length=4, max_length=4)

    # Transaction details
    amount: Decimal = Field(description="Transaction amount", gt=0)
    currency: str = Field(description="ISO 4217 currency code", min_length=3, max_length=3)

    # Customer information
    customer_country: str = Field(
        description="ISO 3166-1 alpha-2 country code", min_length=2, max_length=2
    )

    # Merchant classification
    mcc: str = Field(description="Merchant Category Code", min_length=4, max_length=4)

    # Metadata
    timestamp: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        json_encoders = {Decimal: str}


class GatewayRequest(BaseModel):
    """Request after gateway processing."""

    request: AuthorizationRequest
    gateway_reference: str = Field(description="Gateway reference ID")
    validated_at: datetime = Field(default_factory=datetime.utcnow)


class AcquirerRequest(BaseModel):
    """Request after acquirer routing."""

    gateway: GatewayRequest
    acquirer_id: uuid.UUID = Field(description="Acquirer handling this transaction")
    acquirer_reference: str = Field(description="Acquirer reference ID")
    routing_strategy: str = Field(
        default="default", description="Routing strategy used (e.g., primary, fallback)"
    )
    routed_at: datetime = Field(default_factory=datetime.utcnow)


class NetworkRequest(BaseModel):
    """Request after network routing."""

    acquirer: AcquirerRequest
    network_id: uuid.UUID = Field(description="Card network routing this")
    network_code: NetworkCode = Field(description="Network code (VISA, MASTERCARD, etc.)")
    issuer_id: uuid.UUID = Field(description="Issuer to authorize")
    network_reference: str = Field(description="Network reference ID")
    routed_to_issuer_at: datetime = Field(default_factory=datetime.utcnow)
    # 3DS authentication fields
    is_3ds_applied: bool = Field(default=False, description="Whether 3DS was applied")
    three_ds_authenticated: bool = Field(default=False, description="Whether 3DS authentication succeeded")
    three_ds_status: str = Field(default="not_applied", description="3DS status")


class IssuerDecision(BaseModel):
    """
    Decision from the issuer.

    This is the core authorization decision.
    """

    issuer_id: uuid.UUID = Field(description="Issuer that made the decision")
    approved: bool = Field(description="Whether transaction was approved")
    response_code: ResponseCode = Field(description="ISO 8583 response code")
    decline_type: DeclineType = Field(description="Classification of outcome")
    decline_reason: Optional[str] = Field(
        default=None, description="Human-readable decline reason"
    )
    issuer_reference: str = Field(description="Issuer reference ID")
    decided_at: datetime = Field(default_factory=datetime.utcnow)
    latency_ms: int = Field(description="Processing latency in milliseconds", ge=0)


class AuthorizationResponse(BaseModel):
    """
    Complete authorization response.

    This flows back through the stack to the merchant.
    """

    # Request that initiated this
    trace_id: uuid.UUID = Field(description="Trace ID matching the request")
    transaction_id: uuid.UUID = Field(description="Transaction ID")

    # Decision
    approved: bool = Field(description="Final approval status")
    response_code: ResponseCode = Field(description="Response code")
    decline_type: DeclineType = Field(description="Decline classification")
    decline_reason: Optional[str] = Field(default=None)

    # References through the stack
    gateway_reference: str
    acquirer_reference: str
    network_reference: str
    issuer_reference: str

    # IDs of entities that processed this
    acquirer_id: uuid.UUID
    network_id: uuid.UUID
    issuer_id: uuid.UUID

    # Timing
    total_latency_ms: int = Field(description="Total latency", ge=0)
    completed_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        json_encoders = {uuid.UUID: str}
