"""
Tests for retry policy and routing logic (Stage 4).
"""

import uuid
from decimal import Decimal
from unittest.mock import Mock

import pytest
from sqlalchemy import select

from db.models import (
    AuthorizationAttempt,
    AuthorizationResult,
    EventType,
    PaymentEvent,
    ResponseCode,
    RetryReason,
)
from src.authorization.issuer_config import BALANCED_PROFILE, create_issuer_profile
from src.authorization.issuer_engine import IssuerDecisionEngine
from src.authorization.models import AuthorizationRequest
from src.authorization.pipeline import AuthorizationPipeline
from src.authorization.retry import RetryPolicy
from src.authorization.routing import (
    AcquirerCharacteristics,
    AcquirerRouter,
    create_default_acquirer_profiles,
)
from src.simulation.seed_data import seed_reference_data


@pytest.mark.asyncio
async def test_retry_policy_timeout_always_retries(db_session):
    """Test that timeouts are always retried up to max attempts."""
    # Create retry policy
    policy = RetryPolicy()

    # Timeout should be retried
    should_retry, retry_reason = policy.should_retry(ResponseCode.TIMEOUT, attempt_number=1)
    assert should_retry is True
    assert retry_reason == RetryReason.TIMEOUT

    # Should retry on second attempt too
    should_retry, retry_reason = policy.should_retry(ResponseCode.TIMEOUT, attempt_number=2)
    assert should_retry is True
    assert retry_reason == RetryReason.TIMEOUT

    # Should NOT retry after max attempts (3)
    should_retry, retry_reason = policy.should_retry(ResponseCode.TIMEOUT, attempt_number=3)
    assert should_retry is False


@pytest.mark.asyncio
async def test_retry_policy_nsf_never_retries(db_session):
    """Test that insufficient funds is never retried."""
    policy = RetryPolicy()

    # NSF should never be retried
    should_retry, retry_reason = policy.should_retry(
        ResponseCode.INSUFFICIENT_FUNDS, attempt_number=1
    )
    assert should_retry is False
    assert retry_reason is None


@pytest.mark.asyncio
async def test_retry_policy_fraud_never_retries(db_session):
    """Test that fraud declines are never retried."""
    policy = RetryPolicy()

    # Fraud should never be retried
    should_retry, retry_reason = policy.should_retry(
        ResponseCode.FRAUD_SUSPECTED, attempt_number=1
    )
    assert should_retry is False


@pytest.mark.asyncio
async def test_retry_policy_contact_issuer_retries_once(db_session):
    """Test that CONTACT_ISSUER is retried once."""
    policy = RetryPolicy()

    # Should retry on first attempt
    should_retry, retry_reason = policy.should_retry(
        ResponseCode.CONTACT_ISSUER, attempt_number=1
    )
    assert should_retry is True
    assert retry_reason == RetryReason.SOFT_DECLINE

    # Should NOT retry on second attempt
    should_retry, retry_reason = policy.should_retry(
        ResponseCode.CONTACT_ISSUER, attempt_number=2
    )
    assert should_retry is False


@pytest.mark.asyncio
async def test_retry_delay_exponential_backoff(db_session):
    """Test that retry delays follow exponential backoff."""
    policy = RetryPolicy()

    # First retry: 100ms
    delay1 = policy.get_retry_delay(attempt_number=1)
    assert delay1 == 100

    # Second retry: 500ms
    delay2 = policy.get_retry_delay(attempt_number=2)
    assert delay2 == 500

    # Third retry: 1000ms
    delay3 = policy.get_retry_delay(attempt_number=3)
    assert delay3 == 1000


@pytest.mark.asyncio
async def test_acquirer_router_primary_then_fallback(db_session):
    """Test that router selects primary for first attempt, fallback for retries."""
    # Seed reference data
    references = await seed_reference_data(db_session)
    acquirers = references["acquirers"]

    # Create acquirer profiles
    acquirer_list = [(acq.id, acq.acquirer_code, acq.country) for acq in acquirers]
    profiles = create_default_acquirer_profiles(acquirer_list)
    router = AcquirerRouter(profiles)

    # First attempt should use primary
    acquirer_id_1, strategy_1 = router.select_acquirer(
        attempt_number=1, country="US", is_retry=False
    )
    assert strategy_1 == "primary"
    assert acquirer_id_1 == profiles[0].acquirer_id

    # Second attempt (retry) should use fallback
    acquirer_id_2, strategy_2 = router.select_acquirer(
        attempt_number=2, country="US", is_retry=True
    )
    assert strategy_2 == "fallback_attempt_2"
    if len(profiles) > 1:
        assert acquirer_id_2 == profiles[1].acquirer_id
    else:
        # No fallback, uses primary
        assert acquirer_id_2 == profiles[0].acquirer_id


@pytest.mark.asyncio
async def test_authorization_creates_retry_chain(db_session):
    """Test that retries create proper retry chain with previous_attempt_id."""
    # Seed reference data
    references = await seed_reference_data(db_session)
    merchant = references["merchants"][0]
    issuers = references["issuers"]

    # Create issuer engine that always times out (to force retries)
    # We'll create a custom engine that returns timeout
    issuer_profiles = {}
    for issuer in issuers:
        issuer_profiles[issuer.id] = create_issuer_profile(
            issuer_id=issuer.id,
            issuer_code=issuer.issuer_code,
            approval_rate=0.0,  # Never approve
            profile_template={
                **BALANCED_PROFILE,
                "timeout_probability": 1.0,  # Always timeout
            },
        )

    issuer_engine = IssuerDecisionEngine(issuer_profiles)

    # Create pipeline with retry policy
    retry_policy = RetryPolicy()
    pipeline = AuthorizationPipeline(issuer_engine, db_session, retry_policy)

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

    # Process authorization (should retry up to max attempts)
    response = await pipeline.authorize(request)

    # Verify response is still declined (timeout never resolves)
    assert response.approved is False

    # Query all attempts
    result = await db_session.execute(
        select(AuthorizationAttempt)
        .where(AuthorizationAttempt.transaction_id == request.transaction_id)
        .order_by(AuthorizationAttempt.attempt_number)
    )
    attempts = result.scalars().all()

    # Should have max attempts (3)
    assert len(attempts) == 3

    # Verify retry chain
    assert attempts[0].attempt_number == 1
    assert attempts[0].is_retry is False
    assert attempts[0].previous_attempt_id is None

    assert attempts[1].attempt_number == 2
    assert attempts[1].is_retry is True
    assert attempts[1].previous_attempt_id == attempts[0].id
    assert attempts[1].retry_reason == RetryReason.TIMEOUT

    assert attempts[2].attempt_number == 3
    assert attempts[2].is_retry is True
    assert attempts[2].previous_attempt_id == attempts[1].id
    assert attempts[2].retry_reason == RetryReason.TIMEOUT


@pytest.mark.asyncio
async def test_authorization_stops_on_approval(db_session):
    """Test that retry loop stops immediately on approval."""
    # Seed reference data
    references = await seed_reference_data(db_session)
    merchant = references["merchants"][0]
    issuers = references["issuers"]

    # Create issuer engine that approves everything
    issuer_profiles = {}
    for issuer in issuers:
        issuer_profiles[issuer.id] = create_issuer_profile(
            issuer_id=issuer.id,
            issuer_code=issuer.issuer_code,
            approval_rate=1.0,  # Always approve
            profile_template=BALANCED_PROFILE,
        )

    issuer_engine = IssuerDecisionEngine(issuer_profiles)

    # Create pipeline with retry policy
    retry_policy = RetryPolicy()
    pipeline = AuthorizationPipeline(issuer_engine, db_session, retry_policy)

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

    # Verify response is approved
    assert response.approved is True

    # Query all attempts
    result = await db_session.execute(
        select(AuthorizationAttempt).where(
            AuthorizationAttempt.transaction_id == request.transaction_id
        )
    )
    attempts = result.scalars().all()

    # Should have only 1 attempt (no retries needed)
    assert len(attempts) == 1
    assert attempts[0].attempt_number == 1
    assert attempts[0].is_retry is False


@pytest.mark.asyncio
async def test_authorization_stops_on_hard_decline(db_session):
    """Test that retry loop stops immediately on hard decline (NSF)."""
    # Seed reference data
    references = await seed_reference_data(db_session)
    merchant = references["merchants"][0]
    issuers = references["issuers"]

    # Create issuer engine that always returns NSF
    issuer_profiles = {}
    for issuer in issuers:
        issuer_profiles[issuer.id] = create_issuer_profile(
            issuer_id=issuer.id,
            issuer_code=issuer.issuer_code,
            approval_rate=0.0,  # Never approve
            profile_template={
                **BALANCED_PROFILE,
                "insufficient_funds_rate": 1.0,  # Always NSF
                "fraud_decline_rate": 0.0,
                "exceeds_limit_rate": 0.0,
                "generic_decline_rate": 0.0,
            },
        )

    issuer_engine = IssuerDecisionEngine(issuer_profiles)

    # Create pipeline with retry policy
    retry_policy = RetryPolicy()
    pipeline = AuthorizationPipeline(issuer_engine, db_session, retry_policy)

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

    # Verify response is declined
    assert response.approved is False
    assert response.response_code == "51"  # NSF

    # Query all attempts
    result = await db_session.execute(
        select(AuthorizationAttempt).where(
            AuthorizationAttempt.transaction_id == request.transaction_id
        )
    )
    attempts = result.scalars().all()

    # Should have only 1 attempt (NSF is not retried)
    assert len(attempts) == 1
    assert attempts[0].attempt_number == 1
    assert attempts[0].is_retry is False


@pytest.mark.asyncio
async def test_authorization_emits_retry_scheduled_event(db_session):
    """Test that RETRY_SCHEDULED events are emitted."""
    # Seed reference data
    references = await seed_reference_data(db_session)
    merchant = references["merchants"][0]
    issuers = references["issuers"]

    # Create issuer engine that always times out
    issuer_profiles = {}
    for issuer in issuers:
        issuer_profiles[issuer.id] = create_issuer_profile(
            issuer_id=issuer.id,
            issuer_code=issuer.issuer_code,
            approval_rate=0.0,
            profile_template={
                **BALANCED_PROFILE,
                "timeout_probability": 1.0,
            },
        )

    issuer_engine = IssuerDecisionEngine(issuer_profiles)

    # Create pipeline with retry policy
    retry_policy = RetryPolicy()
    pipeline = AuthorizationPipeline(issuer_engine, db_session, retry_policy)

    # Create authorization request
    request = AuthorizationRequest(
        merchant_id=merchant.id,
        card_bin="411111",
        card_last4="1111",
        amount=Decimal("75.00"),
        currency="USD",
        customer_country="US",
        mcc="5999",
    )

    # Process authorization
    response = await pipeline.authorize(request)

    # Query all events
    result = await db_session.execute(
        select(PaymentEvent)
        .where(PaymentEvent.transaction_id == request.transaction_id)
        .order_by(PaymentEvent.created_at)
    )
    events = result.scalars().all()

    # Should have RETRY_SCHEDULED events
    retry_events = [e for e in events if e.event_type == EventType.RETRY_SCHEDULED]
    assert len(retry_events) >= 2  # At least 2 retries scheduled


@pytest.mark.asyncio
async def test_routing_strategy_recorded_in_attempt(db_session):
    """Test that routing_strategy is properly recorded in authorization_attempt."""
    # Seed reference data
    references = await seed_reference_data(db_session)
    merchant = references["merchants"][0]
    issuers = references["issuers"]
    acquirers = references["acquirers"]

    # Create issuer engine
    issuer_profiles = {}
    for issuer in issuers:
        issuer_profiles[issuer.id] = create_issuer_profile(
            issuer_id=issuer.id,
            issuer_code=issuer.issuer_code,
            approval_rate=0.0,  # Decline to trigger retry
            profile_template={
                **BALANCED_PROFILE,
                "timeout_probability": 1.0,  # Force timeout
            },
        )

    issuer_engine = IssuerDecisionEngine(issuer_profiles)

    # Create acquirer router
    acquirer_list = [(acq.id, acq.acquirer_code, acq.country) for acq in acquirers]
    profiles = create_default_acquirer_profiles(acquirer_list)
    router = AcquirerRouter(profiles)

    # Create pipeline with retry and routing
    retry_policy = RetryPolicy()
    pipeline = AuthorizationPipeline(issuer_engine, db_session, retry_policy, router)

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

    # Query all attempts
    result = await db_session.execute(
        select(AuthorizationAttempt)
        .where(AuthorizationAttempt.transaction_id == request.transaction_id)
        .order_by(AuthorizationAttempt.attempt_number)
    )
    attempts = result.scalars().all()

    # Verify routing strategies
    assert attempts[0].routing_strategy == "primary"
    if len(attempts) > 1:
        assert "fallback" in attempts[1].routing_strategy or "retry" in attempts[1].routing_strategy


@pytest.mark.asyncio
async def test_retry_policy_max_attempts_enforced(db_session):
    """Test that max attempts is strictly enforced."""
    policy = RetryPolicy(max_attempts=2)  # Override to 2 for test

    # Should retry on attempt 1
    should_retry, _ = policy.should_retry(ResponseCode.TIMEOUT, attempt_number=1)
    assert should_retry is True

    # Should NOT retry after max attempts
    should_retry, _ = policy.should_retry(ResponseCode.TIMEOUT, attempt_number=2)
    assert should_retry is False


@pytest.mark.asyncio
async def test_acquirer_characteristics_creation(db_session):
    """Test that acquirer characteristics are created correctly."""
    # Seed reference data
    references = await seed_reference_data(db_session)
    acquirers = references["acquirers"]

    # Create profiles
    acquirer_list = [(acq.id, acq.acquirer_code, acq.country) for acq in acquirers]
    profiles = create_default_acquirer_profiles(acquirer_list)

    # Verify profiles were created
    assert len(profiles) == len(acquirers)

    # First should be primary
    assert profiles[0].is_primary is True

    # Others should be fallback
    for profile in profiles[1:]:
        assert profile.is_primary is False

    # All should have success rates
    for profile in profiles:
        assert "US" in profile.success_rate_by_country
        assert 0 < profile.success_rate_by_country["US"] < 1.0
