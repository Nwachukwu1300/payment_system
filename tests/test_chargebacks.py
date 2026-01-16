"""
Tests for chargeback functionality.

Tests the chargeback simulator, generator, and fraud label derivation.
"""

import pytest
from datetime import datetime, timedelta
from decimal import Decimal

from db.models.enums import ChargebackReasonCode, ChargebackStatus, ThreeDSStatus
from src.chargebacks import (
    ChargebackSimulator,
    ChargebackOutcome,
    simulate_chargeback,
    apply_chargeback_timeline,
)


class TestChargebackSimulator:
    """Test the chargeback simulator."""

    def test_simulate_chargeback_basic(self):
        """Test basic chargeback simulation."""
        simulator = ChargebackSimulator()
        outcome = simulator.simulate(
            transaction_amount=Decimal("100.00"),
            was_3ds_authenticated=False,
            liability_shift_applied=False,
        )

        # Verify outcome structure
        assert isinstance(outcome, ChargebackOutcome)
        assert isinstance(outcome.reason_code, ChargebackReasonCode)
        assert isinstance(outcome.is_fraud, bool)
        assert outcome.chargeback_amount == Decimal("100.00")
        assert outcome.chargeback_fee == Decimal("25.00")
        assert isinstance(outcome.timeline.days_to_initiation, int)
        assert outcome.timeline.days_to_initiation >= 14
        assert outcome.timeline.days_to_initiation <= 84

    def test_fraud_vs_non_fraud_distribution(self):
        """Test that fraud and non-fraud chargebacks are generated."""
        simulator = ChargebackSimulator(fraud_chargeback_rate=0.30)

        # Generate many chargebacks
        outcomes = [
            simulator.simulate(Decimal("100.00"), False, False)
            for _ in range(100)
        ]

        fraud_count = sum(1 for o in outcomes if o.is_fraud)
        non_fraud_count = len(outcomes) - fraud_count

        # With 100 samples, expect roughly 30% fraud
        # Allow for variance (15-45%)
        assert fraud_count > 15
        assert fraud_count < 45
        assert non_fraud_count > 55
        assert non_fraud_count < 85

    def test_fraud_reason_codes(self):
        """Test that fraud chargebacks use fraud reason codes."""
        simulator = ChargebackSimulator(fraud_chargeback_rate=1.0)  # Always fraud

        outcomes = [
            simulator.simulate(Decimal("100.00"), False, False)
            for _ in range(20)
        ]

        fraud_codes = {
            ChargebackReasonCode.FRAUD_CARD_NOT_PRESENT,
            ChargebackReasonCode.FRAUD_CARD_STOLEN,
            ChargebackReasonCode.FRAUD_ACCOUNT_TAKEOVER,
        }

        for outcome in outcomes:
            assert outcome.is_fraud is True
            assert outcome.reason_code in fraud_codes

    def test_non_fraud_reason_codes(self):
        """Test that non-fraud chargebacks use non-fraud reason codes."""
        simulator = ChargebackSimulator(fraud_chargeback_rate=0.0)  # Never fraud

        outcomes = [
            simulator.simulate(Decimal("100.00"), False, False)
            for _ in range(20)
        ]

        non_fraud_codes = {
            ChargebackReasonCode.NOT_AS_DESCRIBED,
            ChargebackReasonCode.NOT_RECEIVED,
            ChargebackReasonCode.DUPLICATE_PROCESSING,
            ChargebackReasonCode.CREDIT_NOT_PROCESSED,
            ChargebackReasonCode.CANCELLED_RECURRING,
            ChargebackReasonCode.PROCESSING_ERROR,
        }

        for outcome in outcomes:
            assert outcome.is_fraud is False
            assert outcome.reason_code in non_fraud_codes

    def test_merchant_contestation(self):
        """Test merchant contestation behavior."""
        simulator = ChargebackSimulator(merchant_contestation_rate=0.40)

        outcomes = [
            simulator.simulate(Decimal("100.00"), False, False)
            for _ in range(100)
        ]

        contested = sum(1 for o in outcomes if o.merchant_will_contest)

        # Expect roughly 40% contestation (allow 25-55%)
        assert contested > 25
        assert contested < 55

    def test_merchant_win_loss(self):
        """Test merchant win/loss outcomes when contested."""
        simulator = ChargebackSimulator(
            merchant_contestation_rate=1.0,  # Always contest
            merchant_win_rate=0.30,  # Win 30%
        )

        outcomes = [
            simulator.simulate(Decimal("100.00"), False, False)
            for _ in range(100)
        ]

        wins = sum(1 for o in outcomes if o.merchant_wins is True)
        losses = sum(1 for o in outcomes if o.merchant_wins is False)

        # All should be contested
        assert all(o.merchant_will_contest for o in outcomes)

        # Expect roughly 30% wins (allow 20-40%)
        assert wins > 20
        assert wins < 40
        assert losses > 60
        assert losses < 80

    def test_financial_impact_no_3ds(self):
        """Test financial impact calculation without 3DS."""
        simulator = ChargebackSimulator(
            merchant_contestation_rate=0.0,  # Never contest
        )

        outcome = simulator.simulate(
            transaction_amount=Decimal("100.00"),
            was_3ds_authenticated=False,
            liability_shift_applied=False,
        )

        # Merchant loses chargeback amount + fee
        assert outcome.final_amount_lost == Decimal("125.00")  # 100 + 25

    def test_financial_impact_with_3ds_liability_shift(self):
        """Test financial impact with 3DS liability shift."""
        simulator = ChargebackSimulator()

        outcome = simulator.simulate(
            transaction_amount=Decimal("100.00"),
            was_3ds_authenticated=True,
            liability_shift_applied=True,
        )

        # Merchant only pays fee (liability shifted to issuer)
        assert outcome.final_amount_lost == Decimal("25.00")

    def test_financial_impact_merchant_wins(self):
        """Test financial impact when merchant wins."""
        simulator = ChargebackSimulator(
            merchant_contestation_rate=1.0,
            merchant_win_rate=1.0,  # Always win
        )

        outcome = simulator.simulate(
            transaction_amount=Decimal("100.00"),
            was_3ds_authenticated=False,
            liability_shift_applied=False,
        )

        # Merchant wins but still pays fee
        assert outcome.merchant_wins is True
        assert outcome.final_amount_lost == Decimal("25.00")

    def test_timeline_realistic_delays(self):
        """Test that timeline delays are realistic."""
        simulator = ChargebackSimulator()

        outcomes = [
            simulator.simulate(Decimal("100.00"), False, False)
            for _ in range(50)
        ]

        for outcome in outcomes:
            timeline = outcome.timeline

            # Initiation: 14-84 days (2-12 weeks)
            assert timeline.days_to_initiation >= 14
            assert timeline.days_to_initiation <= 84

            # Review: 7-28 days (1-4 weeks)
            assert timeline.days_in_review >= 7
            assert timeline.days_in_review <= 28

            # Resolution: 7-28 days (1-4 weeks)
            assert timeline.days_to_resolution >= 7
            assert timeline.days_to_resolution <= 28

            # If representment, check its range
            if timeline.days_in_representment:
                assert timeline.days_in_representment >= 14
                assert timeline.days_in_representment <= 42

    def test_contestation_adds_representment_time(self):
        """Test that contested chargebacks include representment timeline."""
        simulator = ChargebackSimulator(merchant_contestation_rate=1.0)

        outcome = simulator.simulate(Decimal("100.00"), False, False)

        # Should have representment timeline
        assert outcome.merchant_will_contest is True
        assert outcome.timeline.days_in_representment is not None
        assert outcome.timeline.days_in_representment >= 14
        assert outcome.timeline.days_in_representment <= 42

    def test_no_contestation_no_representment_time(self):
        """Test that uncontested chargebacks have no representment timeline."""
        simulator = ChargebackSimulator(merchant_contestation_rate=0.0)

        outcome = simulator.simulate(Decimal("100.00"), False, False)

        # Should NOT have representment timeline
        assert outcome.merchant_will_contest is False
        assert outcome.timeline.days_in_representment is None
        assert outcome.merchant_wins is None  # Not applicable

    def test_convenience_function(self):
        """Test the simulate_chargeback convenience function."""
        outcome = simulate_chargeback(
            transaction_amount=Decimal("150.00"),
            was_3ds_authenticated=False,
            liability_shift_applied=False,
        )

        assert isinstance(outcome, ChargebackOutcome)
        assert outcome.chargeback_amount == Decimal("150.00")

    def test_apply_chargeback_timeline(self):
        """Test applying timeline to actual timestamps."""
        simulator = ChargebackSimulator()
        outcome = simulator.simulate(Decimal("100.00"), False, False)

        base_datetime = datetime(2025, 1, 1, 12, 0, 0)
        timestamps = apply_chargeback_timeline(base_datetime, outcome.timeline)

        # Check all required timestamps exist
        assert "initiated_at" in timestamps
        assert "review_started_at" in timestamps
        assert "resolved_at" in timestamps

        # Check timestamps are in order
        assert timestamps["initiated_at"] > base_datetime
        assert timestamps["review_started_at"] >= timestamps["initiated_at"]
        assert timestamps["resolved_at"] > timestamps["review_started_at"]

        # Check representment timestamp if contested
        if outcome.merchant_will_contest:
            assert "representment_submitted_at" in timestamps
            assert timestamps["representment_submitted_at"] is not None
            assert timestamps["representment_submitted_at"] >= timestamps["review_started_at"]
        else:
            assert timestamps["representment_submitted_at"] is None

    def test_chargeback_cost_estimation(self):
        """Test chargeback cost estimation function."""
        simulator = ChargebackSimulator()

        cost_estimate = simulator.estimate_chargeback_cost(
            monthly_volume=Decimal("10000"),  # 10k transactions
            chargeback_rate=Decimal("0.01"),  # 1% chargeback rate
            fraud_rate=Decimal("0.30"),  # 30% of chargebacks are fraud
            avg_transaction_value=Decimal("150.00"),
        )

        # Verify structure
        assert "monthly_chargebacks" in cost_estimate
        assert "fraud_chargebacks" in cost_estimate
        assert "non_fraud_chargebacks" in cost_estimate
        assert "total_monthly_cost" in cost_estimate
        assert "chargeback_amount_loss" in cost_estimate
        assert "chargeback_fee_cost" in cost_estimate

        # Verify calculations
        # 10k txns * 1% = 100 chargebacks
        assert cost_estimate["monthly_chargebacks"] == 100.0
        assert cost_estimate["fraud_chargebacks"] == 30.0  # 30% of 100
        assert cost_estimate["non_fraud_chargebacks"] == 70.0

        # Cost should be significant
        assert cost_estimate["total_monthly_cost"] > 0

    def test_is_fraud_reason_code_static_method(self):
        """Test the is_fraud_reason_code static method."""
        from db.models.chargeback import Chargeback

        # Fraud codes
        assert Chargeback.is_fraud_reason_code(ChargebackReasonCode.FRAUD_CARD_NOT_PRESENT) is True
        assert Chargeback.is_fraud_reason_code(ChargebackReasonCode.FRAUD_CARD_STOLEN) is True
        assert Chargeback.is_fraud_reason_code(ChargebackReasonCode.FRAUD_ACCOUNT_TAKEOVER) is True

        # Non-fraud codes
        assert Chargeback.is_fraud_reason_code(ChargebackReasonCode.NOT_AS_DESCRIBED) is False
        assert Chargeback.is_fraud_reason_code(ChargebackReasonCode.NOT_RECEIVED) is False
        assert Chargeback.is_fraud_reason_code(ChargebackReasonCode.DUPLICATE_PROCESSING) is False


class TestChargebackTimeline:
    """Test chargeback timeline functionality."""

    def test_total_days_to_resolution_no_representment(self):
        """Test total days calculation without representment."""
        from src.chargebacks.chargeback_simulator import ChargebackTimeline

        timeline = ChargebackTimeline(
            days_to_initiation=30,
            days_in_review=14,
            days_to_resolution=10,
        )

        # 30 + 14 + 10 = 54
        assert timeline.total_days_to_resolution == 54

    def test_total_days_to_resolution_with_representment(self):
        """Test total days calculation with representment."""
        from src.chargebacks.chargeback_simulator import ChargebackTimeline

        timeline = ChargebackTimeline(
            days_to_initiation=30,
            days_in_review=14,
            days_in_representment=28,
            days_to_resolution=10,
        )

        # 30 + 14 + 28 + 10 = 82
        assert timeline.total_days_to_resolution == 82


class TestChargebackModel:
    """Test chargeback model properties and methods."""

    def test_derive_fraud_label_fraud_chargeback(self):
        """Test fraud label derivation for fraud chargebacks."""
        from db.models.chargeback import Chargeback

        chargeback = Chargeback(
            is_fraud=True,
            reason_code=ChargebackReasonCode.FRAUD_CARD_NOT_PRESENT.value,
        )

        assert chargeback.derive_fraud_label() is True

    def test_derive_fraud_label_non_fraud_chargeback(self):
        """Test fraud label derivation for non-fraud chargebacks."""
        from db.models.chargeback import Chargeback

        chargeback = Chargeback(
            is_fraud=False,
            reason_code=ChargebackReasonCode.NOT_AS_DESCRIBED.value,
        )

        assert chargeback.derive_fraud_label() is False


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
