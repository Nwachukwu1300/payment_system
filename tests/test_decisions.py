"""
Tests for decision engine.

Verifies that:
- Different issuers trigger different decisions
- Baseline and issuer-aware strategies differ
- Decisions are deterministic
- All decisions are properly explained
"""

import pytest
from decimal import Decimal
from uuid import uuid4

from decisions.models import (
    DecisionContext,
    DecisionType,
    StrategyMode,
)
from decisions.strategy import BaselineStrategy, IssuerAwareStrategy


class TestBaselineStrategy:
    """Test baseline (global rules) strategy."""

    def test_retry_timeout_always_retries(self):
        """Baseline should always retry timeout responses."""
        strategy = BaselineStrategy()

        context = DecisionContext(
            transaction_id=uuid4(),
            amount=Decimal("100.00"),
            currency="USD",
            merchant_id=uuid4(),
            issuer_id=uuid4(),
            issuer_code="TEST_ISSUER",
            issuer_name="Test Issuer",
            attempt_number=1,
            previous_response_code="68",  # Timeout
            previous_decline_type="SOFT",
        )

        result = strategy.decide_retry(context)

        assert result.should_retry is True
        assert result.retry_delay_ms == 0
        assert result.strategy_mode == StrategyMode.BASELINE
        assert "timeout" in result.reason.reason_message.lower()
        assert result.reason.confidence == "high"

    def test_retry_unavailable_always_retries(self):
        """Baseline should always retry unavailable responses."""
        strategy = BaselineStrategy()

        context = DecisionContext(
            transaction_id=uuid4(),
            amount=Decimal("100.00"),
            currency="USD",
            merchant_id=uuid4(),
            issuer_id=uuid4(),
            issuer_code="TEST_ISSUER",
            issuer_name="Test Issuer",
            attempt_number=1,
            previous_response_code="91",  # Unavailable
            previous_decline_type="SOFT",
        )

        result = strategy.decide_retry(context)

        assert result.should_retry is True
        assert result.retry_delay_ms == 0
        assert "unavailable" in result.reason.reason_message.lower()

    def test_retry_soft_decline_retries(self):
        """Baseline should retry soft declines."""
        strategy = BaselineStrategy()

        context = DecisionContext(
            transaction_id=uuid4(),
            amount=Decimal("100.00"),
            currency="USD",
            merchant_id=uuid4(),
            issuer_id=uuid4(),
            issuer_code="TEST_ISSUER",
            issuer_name="Test Issuer",
            attempt_number=1,
            previous_response_code="51",  # NSF (soft)
            previous_decline_type="SOFT",
        )

        result = strategy.decide_retry(context)

        assert result.should_retry is True
        assert "soft" in result.reason.reason_message.lower()

    def test_retry_hard_decline_no_retry(self):
        """Baseline should not retry hard declines."""
        strategy = BaselineStrategy()

        context = DecisionContext(
            transaction_id=uuid4(),
            amount=Decimal("100.00"),
            currency="USD",
            merchant_id=uuid4(),
            issuer_id=uuid4(),
            issuer_code="TEST_ISSUER",
            issuer_name="Test Issuer",
            attempt_number=1,
            previous_response_code="57",  # Fraud (hard)
            previous_decline_type="HARD",
        )

        result = strategy.decide_retry(context)

        assert result.should_retry is False
        assert result.retry_delay_ms is None
        assert "hard" in result.reason.reason_message.lower()

    def test_routing_selects_first_acquirer(self):
        """Baseline should select first available acquirer."""
        strategy = BaselineStrategy()

        acquirer_ids = [uuid4(), uuid4(), uuid4()]

        context = DecisionContext(
            transaction_id=uuid4(),
            amount=Decimal("100.00"),
            currency="USD",
            merchant_id=uuid4(),
            issuer_id=uuid4(),
            issuer_code="TEST_ISSUER",
            issuer_name="Test Issuer",
            attempt_number=1,
            available_acquirers=acquirer_ids,
        )

        result = strategy.decide_routing(context)

        assert result.selected_acquirer_id == acquirer_ids[0]
        assert result.strategy_mode == StrategyMode.BASELINE
        assert "first" in result.reason.reason_message.lower()

    def test_3ds_not_used_in_baseline(self):
        """Baseline should not use 3DS."""
        strategy = BaselineStrategy()

        context = DecisionContext(
            transaction_id=uuid4(),
            amount=Decimal("2000.00"),
            currency="USD",
            merchant_id=uuid4(),
            issuer_id=uuid4(),
            issuer_code="TEST_ISSUER",
            issuer_name="Test Issuer",
            attempt_number=1,
        )

        result = strategy.decide_3ds(context)

        assert result.use_3ds is False
        assert result.strategy_mode == StrategyMode.BASELINE


class TestIssuerAwareStrategy:
    """Test issuer-aware (profile-based) strategy."""

    def test_retry_hostile_no_retry_soft_decline(self):
        """Retry hostile issuers should not retry soft declines."""
        strategy = IssuerAwareStrategy()

        context = DecisionContext(
            transaction_id=uuid4(),
            amount=Decimal("100.00"),
            currency="USD",
            merchant_id=uuid4(),
            issuer_id=uuid4(),
            issuer_code="HOSTILE_ISSUER",
            issuer_name="Hostile Issuer",
            attempt_number=1,
            previous_response_code="51",  # NSF (soft)
            previous_decline_type="SOFT",
            # Profile data
            issuer_profile_id=uuid4(),
            behavior_segment="retry_hostile",
            retry_success_rate=Decimal("3.0"),
            retry_penalty_rate=Decimal("25.0"),
        )

        result = strategy.decide_retry(context)

        assert result.should_retry is False  # Different from baseline!
        assert result.strategy_mode == StrategyMode.ISSUER_AWARE
        assert "hostile" in result.reason.reason_message.lower()
        assert result.reason.profile_metrics["behavior_segment"] == "retry_hostile"
        assert result.reason.profile_metrics["retry_success_rate"] == 3.0

    def test_retry_hostile_retries_timeout(self):
        """Retry hostile issuers should still retry timeout."""
        strategy = IssuerAwareStrategy()

        context = DecisionContext(
            transaction_id=uuid4(),
            amount=Decimal("100.00"),
            currency="USD",
            merchant_id=uuid4(),
            issuer_id=uuid4(),
            issuer_code="HOSTILE_ISSUER",
            issuer_name="Hostile Issuer",
            attempt_number=1,
            previous_response_code="68",  # Timeout
            previous_decline_type="SOFT",
            # Profile data
            issuer_profile_id=uuid4(),
            behavior_segment="retry_hostile",
            retry_success_rate=Decimal("3.0"),
            retry_penalty_rate=Decimal("25.0"),
        )

        result = strategy.decide_retry(context)

        assert result.should_retry is True
        assert result.retry_delay_ms == 0
        assert "timeout" in result.reason.reason_message.lower()

    def test_retry_tolerant_retries_aggressively(self):
        """Retry tolerant issuers should retry soft declines."""
        strategy = IssuerAwareStrategy()

        context = DecisionContext(
            transaction_id=uuid4(),
            amount=Decimal("100.00"),
            currency="USD",
            merchant_id=uuid4(),
            issuer_id=uuid4(),
            issuer_code="TOLERANT_ISSUER",
            issuer_name="Tolerant Issuer",
            attempt_number=1,
            previous_response_code="51",  # NSF (soft)
            previous_decline_type="SOFT",
            # Profile data
            issuer_profile_id=uuid4(),
            behavior_segment="retry_tolerant",
            retry_success_rate=Decimal("18.0"),
            retry_penalty_rate=Decimal("7.0"),
        )

        result = strategy.decide_retry(context)

        assert result.should_retry is True
        assert result.retry_delay_ms == 0
        assert "tolerant" in result.reason.reason_message.lower()
        assert result.reason.profile_metrics["retry_success_rate"] == 18.0

    def test_latency_sensitive_adds_delay(self):
        """Latency sensitive issuers should add retry delay."""
        strategy = IssuerAwareStrategy()

        context = DecisionContext(
            transaction_id=uuid4(),
            amount=Decimal("100.00"),
            currency="USD",
            merchant_id=uuid4(),
            issuer_id=uuid4(),
            issuer_code="SLOW_ISSUER",
            issuer_name="Slow Issuer",
            attempt_number=1,
            previous_response_code="68",  # Timeout
            previous_decline_type="SOFT",
            # Profile data
            issuer_profile_id=uuid4(),
            behavior_segment="latency_sensitive",
            timeout_rate=Decimal("8.0"),
            p95_latency_ms=650,
        )

        result = strategy.decide_retry(context)

        assert result.should_retry is True
        assert result.retry_delay_ms == 2000  # 2 second delay!
        assert "latency" in result.reason.reason_message.lower()
        assert "delay" in result.reason.reason_message.lower()
        assert result.reason.profile_metrics["timeout_rate"] == 8.0
        assert result.reason.profile_metrics["p95_latency_ms"] == 650

    def test_low_volume_falls_back_to_baseline(self):
        """Low volume issuers should use baseline logic."""
        strategy = IssuerAwareStrategy()

        context = DecisionContext(
            transaction_id=uuid4(),
            amount=Decimal("100.00"),
            currency="USD",
            merchant_id=uuid4(),
            issuer_id=uuid4(),
            issuer_code="LOW_VOL_ISSUER",
            issuer_name="Low Volume Issuer",
            attempt_number=1,
            previous_response_code="51",  # NSF (soft)
            previous_decline_type="SOFT",
            # Profile data
            issuer_profile_id=uuid4(),
            behavior_segment="low_volume",
        )

        result = strategy.decide_retry(context)

        assert result.should_retry is True  # Baseline would retry soft
        assert result.strategy_mode == StrategyMode.ISSUER_AWARE
        assert "low_volume" in result.reason.reason_message.lower()
        assert result.reason.confidence == "low"

    def test_3ds_for_high_fraud_sensitivity(self):
        """High fraud sensitivity issuers should use 3DS."""
        strategy = IssuerAwareStrategy()

        context = DecisionContext(
            transaction_id=uuid4(),
            amount=Decimal("100.00"),
            currency="USD",
            merchant_id=uuid4(),
            issuer_id=uuid4(),
            issuer_code="FRAUD_SENSITIVE",
            issuer_name="Fraud Sensitive Issuer",
            attempt_number=1,
            # Profile data
            issuer_profile_id=uuid4(),
            behavior_segment="high_fraud_sensitivity",
        )

        result = strategy.decide_3ds(context)

        assert result.use_3ds is True  # Different from baseline!
        assert "fraud" in result.reason.reason_message.lower()
        assert result.reason.confidence == "high"

    def test_3ds_for_high_value_low_approval(self):
        """High-value transactions with low approval should use 3DS."""
        strategy = IssuerAwareStrategy()

        context = DecisionContext(
            transaction_id=uuid4(),
            amount=Decimal("1500.00"),  # High value
            currency="USD",
            merchant_id=uuid4(),
            issuer_id=uuid4(),
            issuer_code="CONSERVATIVE",
            issuer_name="Conservative Issuer",
            attempt_number=1,
            # Profile data
            issuer_profile_id=uuid4(),
            behavior_segment="standard",
            approval_rate_for_amount=Decimal("65.0"),  # Low for this amount
        )

        result = strategy.decide_3ds(context)

        assert result.use_3ds is True
        assert "high-value" in result.reason.reason_message.lower()
        assert result.reason.profile_metrics["approval_rate_for_amount"] == 65.0


class TestDecisionDeterminism:
    """Test that decisions are deterministic."""

    def test_same_context_same_decision_baseline(self):
        """Same context should produce same decision in baseline."""
        strategy = BaselineStrategy()

        context = DecisionContext(
            transaction_id=uuid4(),
            amount=Decimal("100.00"),
            currency="USD",
            merchant_id=uuid4(),
            issuer_id=uuid4(),
            issuer_code="TEST",
            issuer_name="Test",
            attempt_number=1,
            previous_response_code="51",
            previous_decline_type="SOFT",
        )

        result1 = strategy.decide_retry(context)
        result2 = strategy.decide_retry(context)

        assert result1.should_retry == result2.should_retry
        assert result1.retry_delay_ms == result2.retry_delay_ms
        assert result1.reason.reason_code == result2.reason.reason_code

    def test_same_context_same_decision_issuer_aware(self):
        """Same context should produce same decision in issuer-aware."""
        strategy = IssuerAwareStrategy()

        context = DecisionContext(
            transaction_id=uuid4(),
            amount=Decimal("100.00"),
            currency="USD",
            merchant_id=uuid4(),
            issuer_id=uuid4(),
            issuer_code="TEST",
            issuer_name="Test",
            attempt_number=1,
            previous_response_code="51",
            previous_decline_type="SOFT",
            issuer_profile_id=uuid4(),
            behavior_segment="retry_hostile",
            retry_success_rate=Decimal("3.0"),
            retry_penalty_rate=Decimal("25.0"),
        )

        result1 = strategy.decide_retry(context)
        result2 = strategy.decide_retry(context)

        assert result1.should_retry == result2.should_retry
        assert result1.reason.reason_code == result2.reason.reason_code


class TestStrategiesDiffer:
    """Test that baseline and issuer-aware strategies produce different results."""

    def test_retry_hostile_differs_from_baseline(self):
        """Retry hostile issuer should differ from baseline for soft declines."""
        baseline = BaselineStrategy()
        issuer_aware = IssuerAwareStrategy()

        context_baseline = DecisionContext(
            transaction_id=uuid4(),
            amount=Decimal("100.00"),
            currency="USD",
            merchant_id=uuid4(),
            issuer_id=uuid4(),
            issuer_code="TEST",
            issuer_name="Test",
            attempt_number=1,
            previous_response_code="51",
            previous_decline_type="SOFT",
        )

        context_issuer_aware = DecisionContext(
            transaction_id=context_baseline.transaction_id,
            amount=context_baseline.amount,
            currency=context_baseline.currency,
            merchant_id=context_baseline.merchant_id,
            issuer_id=context_baseline.issuer_id,
            issuer_code=context_baseline.issuer_code,
            issuer_name=context_baseline.issuer_name,
            attempt_number=context_baseline.attempt_number,
            previous_response_code=context_baseline.previous_response_code,
            previous_decline_type=context_baseline.previous_decline_type,
            # Add profile
            issuer_profile_id=uuid4(),
            behavior_segment="retry_hostile",
            retry_success_rate=Decimal("3.0"),
            retry_penalty_rate=Decimal("25.0"),
        )

        baseline_result = baseline.decide_retry(context_baseline)
        issuer_aware_result = issuer_aware.decide_retry(context_issuer_aware)

        # Baseline retries soft declines, issuer-aware doesn't for hostile
        assert baseline_result.should_retry is True
        assert issuer_aware_result.should_retry is False
        assert baseline_result.reason.reason_code != issuer_aware_result.reason.reason_code

    def test_latency_sensitive_differs_from_baseline(self):
        """Latency sensitive issuer should add delay unlike baseline."""
        baseline = BaselineStrategy()
        issuer_aware = IssuerAwareStrategy()

        context_baseline = DecisionContext(
            transaction_id=uuid4(),
            amount=Decimal("100.00"),
            currency="USD",
            merchant_id=uuid4(),
            issuer_id=uuid4(),
            issuer_code="TEST",
            issuer_name="Test",
            attempt_number=1,
            previous_response_code="68",
            previous_decline_type="SOFT",
        )

        context_issuer_aware = DecisionContext(
            transaction_id=context_baseline.transaction_id,
            amount=context_baseline.amount,
            currency=context_baseline.currency,
            merchant_id=context_baseline.merchant_id,
            issuer_id=context_baseline.issuer_id,
            issuer_code=context_baseline.issuer_code,
            issuer_name=context_baseline.issuer_name,
            attempt_number=context_baseline.attempt_number,
            previous_response_code=context_baseline.previous_response_code,
            previous_decline_type=context_baseline.previous_decline_type,
            # Add profile
            issuer_profile_id=uuid4(),
            behavior_segment="latency_sensitive",
            timeout_rate=Decimal("8.0"),
            p95_latency_ms=650,
        )

        baseline_result = baseline.decide_retry(context_baseline)
        issuer_aware_result = issuer_aware.decide_retry(context_issuer_aware)

        # Baseline has no delay, issuer-aware adds delay
        assert baseline_result.retry_delay_ms == 0
        assert issuer_aware_result.retry_delay_ms == 2000
