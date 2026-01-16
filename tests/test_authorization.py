"""
Tests for authorization pipeline.
"""

import uuid
from decimal import Decimal

import pytest
from sqlalchemy import select

from db.models import (
    AuthorizationAttempt,
    AuthorizationResult,
    EventType,
    PaymentEvent,
    Transaction,
)
from src.authorization.issuer_engine import IssuerDecisionEngine
from src.authorization.models import AuthorizationRequest
from src.authorization.pipeline import AuthorizationPipeline
from src.simulation.seed_data import seed_reference_data


@pytest.mark.asyncio
async def test_authorization_creates_transaction(db_session):
    """Test that authorization creates a transaction record."""
    # Seed reference data
    references = await seed_reference_data(db_session)
    merchant = references["merchants"][0]
    issuer = references["issuers"][0]

    # Create issuer engine
    issuer_engine = IssuerDecisionEngine({issuer.id: 1.0})  # Always approve

    # Create pipeline
    pipeline = AuthorizationPipeline(issuer_engine, db_session)

    # Create authorization request
    request = AuthorizationRequest(
        merchant_id=merchant.id,
        card_bin="411111",
        card_last4="1111",
        amount=Decimal("99.99"),
        currency="USD",
        customer_country="US",
        mcc="5999",
    )

    # Process authorization
    response = await pipeline.authorize(request)

    # Verify transaction was created
    result = await db_session.execute(
        select(Transaction).where(Transaction.id == request.transaction_id)
    )
    transaction = result.scalar_one()

    assert transaction is not None
    assert transaction.id == request.transaction_id
    assert transaction.merchant_id == merchant.id
    assert transaction.amount == Decimal("99.99")
    assert transaction.currency == "USD"


@pytest.mark.asyncio
async def test_authorization_creates_attempt_and_result(db_session):
    """Test that authorization creates attempt and result records."""
    # Seed reference data
    references = await seed_reference_data(db_session)
    merchant = references["merchants"][0]
    issuer = references["issuers"][0]

    # Create issuer engine
    issuer_engine = IssuerDecisionEngine({issuer.id: 1.0})

    # Create pipeline
    pipeline = AuthorizationPipeline(issuer_engine, db_session)

    # Create authorization request
    request = AuthorizationRequest(
        merchant_id=merchant.id,
        card_bin="411111",
        card_last4="1111",
        amount=Decimal("50.00"),
        currency="USD",
        customer_country="US",
        mcc="5999",
    )

    # Process authorization
    response = await pipeline.authorize(request)

    # Verify attempt was created
    result = await db_session.execute(
        select(AuthorizationAttempt).where(
            AuthorizationAttempt.transaction_id == request.transaction_id
        )
    )
    attempt = result.scalar_one()

    assert attempt is not None
    assert attempt.transaction_id == request.transaction_id
    assert attempt.attempt_number == 1
    assert attempt.is_retry is False
    assert attempt.amount == Decimal("50.00")

    # Verify result was created
    result = await db_session.execute(
        select(AuthorizationResult).where(
            AuthorizationResult.authorization_attempt_id == attempt.id
        )
    )
    auth_result = result.scalar_one()

    assert auth_result is not None
    assert auth_result.authorization_attempt_id == attempt.id
    assert auth_result.approved is True  # We set approval rate to 100%
    assert auth_result.response_code == "00"
    assert auth_result.decline_type == "approval"


@pytest.mark.asyncio
async def test_authorization_emits_events(db_session):
    """Test that authorization emits events in correct order."""
    # Seed reference data
    references = await seed_reference_data(db_session)
    merchant = references["merchants"][0]
    issuer = references["issuers"][0]

    # Create issuer engine
    issuer_engine = IssuerDecisionEngine({issuer.id: 0.0})  # Always decline

    # Create pipeline
    pipeline = AuthorizationPipeline(issuer_engine, db_session)

    # Create authorization request
    request = AuthorizationRequest(
        merchant_id=merchant.id,
        card_bin="411111",
        card_last4="1111",
        amount=Decimal("25.00"),
        currency="USD",
        customer_country="US",
        mcc="5999",
    )

    # Process authorization
    response = await pipeline.authorize(request)

    # Verify events were created
    result = await db_session.execute(
        select(PaymentEvent)
        .where(PaymentEvent.transaction_id == request.transaction_id)
        .order_by(PaymentEvent.created_at)
    )
    events = result.scalars().all()

    # Should have events: created, started, result_received, completed
    assert len(events) >= 4

    event_types = [event.event_type for event in events]
    assert EventType.TRANSACTION_CREATED in event_types
    assert EventType.ATTEMPT_STARTED in event_types
    assert EventType.RESULT_RECEIVED in event_types
    assert EventType.ATTEMPT_COMPLETED in event_types

    # Verify event order
    assert events[0].event_type == EventType.TRANSACTION_CREATED
    assert events[1].event_type == EventType.ATTEMPT_STARTED


@pytest.mark.asyncio
async def test_authorization_approval_flow(db_session):
    """Test successful authorization flow."""
    # Seed reference data
    references = await seed_reference_data(db_session)
    merchant = references["merchants"][0]
    issuer = references["issuers"][0]

    # Create issuer engine with 100% approval
    issuer_engine = IssuerDecisionEngine({issuer.id: 1.0})

    # Create pipeline
    pipeline = AuthorizationPipeline(issuer_engine, db_session)

    # Create authorization request
    request = AuthorizationRequest(
        merchant_id=merchant.id,
        card_bin="411111",
        card_last4="1111",
        amount=Decimal("100.00"),
        currency="USD",
        customer_country="US",
        mcc="5999",
    )

    # Process authorization
    response = await pipeline.authorize(request)

    # Verify response
    assert response.approved is True
    assert response.response_code == "00"
    assert response.decline_type == "approval"
    assert response.transaction_id == request.transaction_id
    assert response.trace_id == request.trace_id


@pytest.mark.asyncio
async def test_authorization_decline_flow(db_session):
    """Test decline authorization flow."""
    # Seed reference data
    references = await seed_reference_data(db_session)
    merchant = references["merchants"][0]
    issuer = references["issuers"][0]

    # Create issuer engine with 0% approval (always decline)
    issuer_engine = IssuerDecisionEngine({issuer.id: 0.0})

    # Create pipeline
    pipeline = AuthorizationPipeline(issuer_engine, db_session)

    # Create authorization request
    request = AuthorizationRequest(
        merchant_id=merchant.id,
        card_bin="411111",
        card_last4="1111",
        amount=Decimal("100.00"),
        currency="USD",
        customer_country="US",
        mcc="5999",
    )

    # Process authorization
    response = await pipeline.authorize(request)

    # Verify response
    assert response.approved is False
    assert response.response_code != "00"
    assert response.decline_type in ["soft_decline", "hard_decline"]
    assert response.decline_reason is not None


@pytest.mark.asyncio
async def test_issuer_decision_engine_approval_rate(db_session):
    """Test that issuer decision engine respects approval rates."""
    issuer_id = uuid.uuid4()

    # Test with 100% approval rate
    engine = IssuerDecisionEngine({issuer_id: 1.0})

    # Create dummy network request
    from src.authorization.models import (
        AcquirerRequest,
        AuthorizationRequest,
        GatewayRequest,
        NetworkRequest,
        NetworkCode,
    )

    request = NetworkRequest(
        acquirer=AcquirerRequest(
            gateway=GatewayRequest(
                request=AuthorizationRequest(
                    merchant_id=uuid.uuid4(),
                    card_bin="411111",
                    card_last4="1111",
                    amount=Decimal("50.00"),
                    currency="USD",
                    customer_country="US",
                    mcc="5999",
                ),
                gateway_reference="GW-TEST",
            ),
            acquirer_id=uuid.uuid4(),
            acquirer_reference="ACQ-TEST",
        ),
        network_id=uuid.uuid4(),
        network_code=NetworkCode.VISA,
        issuer_id=issuer_id,
        network_reference="NET-TEST",
    )

    # Make 10 decisions - all should be approved
    approvals = 0
    for _ in range(10):
        decision = engine.authorize(request)
        if decision.approved:
            approvals += 1

    assert approvals == 10  # 100% approval rate

    # Test with 0% approval rate
    engine = IssuerDecisionEngine({issuer_id: 0.0})

    declines = 0
    for _ in range(10):
        decision = engine.authorize(request)
        if not decision.approved:
            declines += 1

    assert declines == 10  # 0% approval rate (all declined)
