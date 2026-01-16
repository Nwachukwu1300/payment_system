"""
Tests for evaluation validation.

Verifies that:
- Validation catches negative rates
- Validation catches out-of-bounds values
- Validation detects insufficient sample sizes
- Validation identifies lift driven by fewer attempts
- Validation flags unrealistic revenue
"""

import pytest
from datetime import datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from evaluation.framework import EvaluationConfig, EvaluationMode
from evaluation.metrics import EvaluationMetrics
from evaluation.validation import MetricsValidator, validate_metrics


class TestNegativeRateValidation:
    """Test detection of negative rates."""

    def test_negative_auth_rate_detected(self):
        """Validator should catch negative authorization rate."""
        metrics = EvaluationMetrics(
            baseline_transactions=1000,
            baseline_attempts=1200,
            treatment_transactions=1000,
            treatment_attempts=1100,
            baseline_auth_rate=Decimal("-5.0"),  # Invalid!
            treatment_auth_rate=Decimal("75.0"),
            auth_rate_lift_pp=Decimal("0.0"),
            net_approval_uplift_count=0,
            net_approval_uplift_pct=Decimal("0.0"),
            baseline_retry_rate=Decimal("20.0"),
            treatment_retry_rate=Decimal("15.0"),
            retry_rate_change_pp=Decimal("-5.0"),
            baseline_wasted_retry_rate=Decimal("50.0"),
            treatment_wasted_retry_rate=Decimal("40.0"),
            wasted_retry_reduction_pp=Decimal("10.0"),
            baseline_avg_latency_ms=500,
            treatment_avg_latency_ms=480,
            latency_change_ms=-20,
        )

        config = EvaluationConfig(
            mode=EvaluationMode.TIME_BASED,
            baseline_start=datetime.now() - timedelta(days=14),
            baseline_end=datetime.now() - timedelta(days=7),
            treatment_start=datetime.now() - timedelta(days=7),
            treatment_end=datetime.now(),
        )

        validator = MetricsValidator(metrics, config)
        result = validator._check_no_negative_rates()

        assert result.passed is False
        assert "negative" in result.message.lower()
        assert "baseline_auth_rate" in result.message


class TestRateBoundsValidation:
    """Test detection of out-of-bounds rates."""

    def test_auth_rate_over_100_detected(self):
        """Validator should catch authorization rate > 100%."""
        metrics = EvaluationMetrics(
            baseline_transactions=1000,
            baseline_attempts=1200,
            treatment_transactions=1000,
            treatment_attempts=1100,
            baseline_auth_rate=Decimal("75.0"),
            treatment_auth_rate=Decimal("105.0"),  # Invalid!
            auth_rate_lift_pp=Decimal("30.0"),
            net_approval_uplift_count=300,
            net_approval_uplift_pct=Decimal("40.0"),
            baseline_retry_rate=Decimal("20.0"),
            treatment_retry_rate=Decimal("15.0"),
            retry_rate_change_pp=Decimal("-5.0"),
            baseline_wasted_retry_rate=Decimal("50.0"),
            treatment_wasted_retry_rate=Decimal("40.0"),
            wasted_retry_reduction_pp=Decimal("10.0"),
            baseline_avg_latency_ms=500,
            treatment_avg_latency_ms=480,
            latency_change_ms=-20,
        )

        config = EvaluationConfig(
            mode=EvaluationMode.TIME_BASED,
            baseline_start=datetime.now() - timedelta(days=14),
            baseline_end=datetime.now() - timedelta(days=7),
            treatment_start=datetime.now() - timedelta(days=7),
            treatment_end=datetime.now(),
        )

        validator = MetricsValidator(metrics, config)
        result = validator._check_rates_in_bounds()

        assert result.passed is False
        assert "treatment_auth_rate" in result.message


class TestSampleSizeValidation:
    """Test detection of insufficient sample sizes."""

    def test_small_sample_size_warning(self):
        """Validator should warn about small sample sizes."""
        metrics = EvaluationMetrics(
            baseline_transactions=50,  # Below default minimum of 100
            baseline_attempts=60,
            treatment_transactions=50,
            treatment_attempts=55,
            baseline_auth_rate=Decimal("75.0"),
            treatment_auth_rate=Decimal("80.0"),
            auth_rate_lift_pp=Decimal("5.0"),
            net_approval_uplift_count=5,
            net_approval_uplift_pct=Decimal("6.7"),
            baseline_retry_rate=Decimal("20.0"),
            treatment_retry_rate=Decimal("15.0"),
            retry_rate_change_pp=Decimal("-5.0"),
            baseline_wasted_retry_rate=Decimal("50.0"),
            treatment_wasted_retry_rate=Decimal("40.0"),
            wasted_retry_reduction_pp=Decimal("10.0"),
            baseline_avg_latency_ms=500,
            treatment_avg_latency_ms=480,
            latency_change_ms=-20,
        )

        config = EvaluationConfig(
            mode=EvaluationMode.TIME_BASED,
            baseline_start=datetime.now() - timedelta(days=14),
            baseline_end=datetime.now() - timedelta(days=7),
            treatment_start=datetime.now() - timedelta(days=7),
            treatment_end=datetime.now(),
        )

        validator = MetricsValidator(metrics, config)
        result = validator._check_sample_sizes()

        assert result.passed is False
        assert result.severity == "warning"
        assert "insufficient" in result.message.lower()

    def test_adequate_sample_size_passes(self):
        """Validator should pass with adequate sample sizes."""
        metrics = EvaluationMetrics(
            baseline_transactions=2000,
            baseline_attempts=2400,
            treatment_transactions=2000,
            treatment_attempts=2200,
            baseline_auth_rate=Decimal("75.0"),
            treatment_auth_rate=Decimal("80.0"),
            auth_rate_lift_pp=Decimal("5.0"),
            net_approval_uplift_count=100,
            net_approval_uplift_pct=Decimal("6.7"),
            baseline_retry_rate=Decimal("20.0"),
            treatment_retry_rate=Decimal("15.0"),
            retry_rate_change_pp=Decimal("-5.0"),
            baseline_wasted_retry_rate=Decimal("50.0"),
            treatment_wasted_retry_rate=Decimal("40.0"),
            wasted_retry_reduction_pp=Decimal("10.0"),
            baseline_avg_latency_ms=500,
            treatment_avg_latency_ms=480,
            latency_change_ms=-20,
        )

        config = EvaluationConfig(
            mode=EvaluationMode.TIME_BASED,
            baseline_start=datetime.now() - timedelta(days=14),
            baseline_end=datetime.now() - timedelta(days=7),
            treatment_start=datetime.now() - timedelta(days=7),
            treatment_end=datetime.now(),
        )

        validator = MetricsValidator(metrics, config)
        result = validator._check_sample_sizes()

        assert result.passed is True


class TestLiftFromFewerAttemptsValidation:
    """Test detection of lift driven by fewer attempts."""

    def test_lift_from_fewer_attempts_detected(self):
        """Validator should warn if lift is driven by fewer attempts."""
        metrics = EvaluationMetrics(
            baseline_transactions=1000,
            baseline_attempts=1500,  # 1.5 attempts per txn
            treatment_transactions=1000,
            treatment_attempts=1100,  # 1.1 attempts per txn (27% reduction)
            baseline_auth_rate=Decimal("75.0"),
            treatment_auth_rate=Decimal("78.0"),  # Positive lift
            auth_rate_lift_pp=Decimal("3.0"),
            net_approval_uplift_count=30,
            net_approval_uplift_pct=Decimal("4.0"),
            baseline_retry_rate=Decimal("50.0"),
            treatment_retry_rate=Decimal("10.0"),
            retry_rate_change_pp=Decimal("-40.0"),
            baseline_wasted_retry_rate=Decimal("50.0"),
            treatment_wasted_retry_rate=Decimal("40.0"),
            wasted_retry_reduction_pp=Decimal("10.0"),
            baseline_avg_latency_ms=500,
            treatment_avg_latency_ms=480,
            latency_change_ms=-20,
        )

        config = EvaluationConfig(
            mode=EvaluationMode.TIME_BASED,
            baseline_start=datetime.now() - timedelta(days=14),
            baseline_end=datetime.now() - timedelta(days=7),
            treatment_start=datetime.now() - timedelta(days=7),
            treatment_end=datetime.now(),
        )

        validator = MetricsValidator(metrics, config)
        result = validator._check_lift_not_from_fewer_attempts()

        assert result.passed is False
        assert result.severity == "warning"
        assert "fewer attempts" in result.message.lower()

    def test_similar_attempts_passes(self):
        """Validator should pass if attempt rates are similar."""
        metrics = EvaluationMetrics(
            baseline_transactions=1000,
            baseline_attempts=1200,  # 1.2 attempts per txn
            treatment_transactions=1000,
            treatment_attempts=1150,  # 1.15 attempts per txn (4% reduction)
            baseline_auth_rate=Decimal("75.0"),
            treatment_auth_rate=Decimal("78.0"),
            auth_rate_lift_pp=Decimal("3.0"),
            net_approval_uplift_count=30,
            net_approval_uplift_pct=Decimal("4.0"),
            baseline_retry_rate=Decimal("20.0"),
            treatment_retry_rate=Decimal("15.0"),
            retry_rate_change_pp=Decimal("-5.0"),
            baseline_wasted_retry_rate=Decimal("50.0"),
            treatment_wasted_retry_rate=Decimal("40.0"),
            wasted_retry_reduction_pp=Decimal("10.0"),
            baseline_avg_latency_ms=500,
            treatment_avg_latency_ms=480,
            latency_change_ms=-20,
        )

        config = EvaluationConfig(
            mode=EvaluationMode.TIME_BASED,
            baseline_start=datetime.now() - timedelta(days=14),
            baseline_end=datetime.now() - timedelta(days=7),
            treatment_start=datetime.now() - timedelta(days=7),
            treatment_end=datetime.now(),
        )

        validator = MetricsValidator(metrics, config)
        result = validator._check_lift_not_from_fewer_attempts()

        assert result.passed is True


class TestRevenueValidation:
    """Test detection of unrealistic revenue."""

    def test_unrealistic_revenue_per_approval_detected(self):
        """Validator should warn about unrealistic revenue per approval."""
        metrics = EvaluationMetrics(
            baseline_transactions=1000,
            baseline_attempts=1200,
            treatment_transactions=1000,
            treatment_attempts=1150,
            baseline_auth_rate=Decimal("75.0"),
            treatment_auth_rate=Decimal("78.0"),
            auth_rate_lift_pp=Decimal("3.0"),
            net_approval_uplift_count=30,
            net_approval_uplift_pct=Decimal("4.0"),
            baseline_retry_rate=Decimal("20.0"),
            treatment_retry_rate=Decimal("15.0"),
            retry_rate_change_pp=Decimal("-5.0"),
            baseline_wasted_retry_rate=Decimal("50.0"),
            treatment_wasted_retry_rate=Decimal("40.0"),
            wasted_retry_reduction_pp=Decimal("10.0"),
            baseline_avg_latency_ms=500,
            treatment_avg_latency_ms=480,
            latency_change_ms=-20,
            # Unrealistic revenue: $100 per approval (default threshold is $50)
            estimated_revenue_lift=Decimal("3000.00"),  # $100 per approval
            estimated_cost_savings=Decimal("50.00"),
            estimated_net_benefit=Decimal("3050.00"),
        )

        config = EvaluationConfig(
            mode=EvaluationMode.TIME_BASED,
            baseline_start=datetime.now() - timedelta(days=14),
            baseline_end=datetime.now() - timedelta(days=7),
            treatment_start=datetime.now() - timedelta(days=7),
            treatment_end=datetime.now(),
        )

        validator = MetricsValidator(metrics, config)
        result = validator._check_realistic_revenue()

        assert result.passed is False
        assert result.severity == "warning"
        assert "revenue" in result.message.lower()

    def test_realistic_revenue_passes(self):
        """Validator should pass with realistic revenue."""
        metrics = EvaluationMetrics(
            baseline_transactions=1000,
            baseline_attempts=1200,
            treatment_transactions=1000,
            treatment_attempts=1150,
            baseline_auth_rate=Decimal("75.0"),
            treatment_auth_rate=Decimal("78.0"),
            auth_rate_lift_pp=Decimal("3.0"),
            net_approval_uplift_count=30,
            net_approval_uplift_pct=Decimal("4.0"),
            baseline_retry_rate=Decimal("20.0"),
            treatment_retry_rate=Decimal("15.0"),
            retry_rate_change_pp=Decimal("-5.0"),
            baseline_wasted_retry_rate=Decimal("50.0"),
            treatment_wasted_retry_rate=Decimal("40.0"),
            wasted_retry_reduction_pp=Decimal("10.0"),
            baseline_avg_latency_ms=500,
            treatment_avg_latency_ms=480,
            latency_change_ms=-20,
            # Realistic revenue: ~$3.75 per approval
            estimated_revenue_lift=Decimal("112.50"),
            estimated_cost_savings=Decimal("50.00"),
            estimated_net_benefit=Decimal("162.50"),
        )

        config = EvaluationConfig(
            mode=EvaluationMode.TIME_BASED,
            baseline_start=datetime.now() - timedelta(days=14),
            baseline_end=datetime.now() - timedelta(days=7),
            treatment_start=datetime.now() - timedelta(days=7),
            treatment_end=datetime.now(),
        )

        validator = MetricsValidator(metrics, config)
        result = validator._check_realistic_revenue()

        assert result.passed is True


class TestLatencyValidation:
    """Test latency validation."""

    def test_negative_latency_detected(self):
        """Validator should catch negative latency."""
        metrics = EvaluationMetrics(
            baseline_transactions=1000,
            baseline_attempts=1200,
            treatment_transactions=1000,
            treatment_attempts=1150,
            baseline_auth_rate=Decimal("75.0"),
            treatment_auth_rate=Decimal("78.0"),
            auth_rate_lift_pp=Decimal("3.0"),
            net_approval_uplift_count=30,
            net_approval_uplift_pct=Decimal("4.0"),
            baseline_retry_rate=Decimal("20.0"),
            treatment_retry_rate=Decimal("15.0"),
            retry_rate_change_pp=Decimal("-5.0"),
            baseline_wasted_retry_rate=Decimal("50.0"),
            treatment_wasted_retry_rate=Decimal("40.0"),
            wasted_retry_reduction_pp=Decimal("10.0"),
            baseline_avg_latency_ms=-100,  # Invalid!
            treatment_avg_latency_ms=480,
            latency_change_ms=580,
        )

        config = EvaluationConfig(
            mode=EvaluationMode.TIME_BASED,
            baseline_start=datetime.now() - timedelta(days=14),
            baseline_end=datetime.now() - timedelta(days=7),
            treatment_start=datetime.now() - timedelta(days=7),
            treatment_end=datetime.now(),
        )

        validator = MetricsValidator(metrics, config)
        result = validator._check_latency_reasonable()

        assert result.passed is False
        assert "negative" in result.message.lower()


class TestValidateMetricsFunction:
    """Test the validate_metrics convenience function."""

    def test_validate_metrics_returns_all_results(self):
        """validate_metrics should run all checks and return results."""
        metrics = EvaluationMetrics(
            baseline_transactions=2000,
            baseline_attempts=2400,
            treatment_transactions=2000,
            treatment_attempts=2200,
            baseline_auth_rate=Decimal("75.0"),
            treatment_auth_rate=Decimal("80.0"),
            auth_rate_lift_pp=Decimal("5.0"),
            net_approval_uplift_count=100,
            net_approval_uplift_pct=Decimal("6.7"),
            baseline_retry_rate=Decimal("20.0"),
            treatment_retry_rate=Decimal("15.0"),
            retry_rate_change_pp=Decimal("-5.0"),
            baseline_wasted_retry_rate=Decimal("50.0"),
            treatment_wasted_retry_rate=Decimal("40.0"),
            wasted_retry_reduction_pp=Decimal("10.0"),
            baseline_avg_latency_ms=500,
            treatment_avg_latency_ms=480,
            latency_change_ms=-20,
            estimated_revenue_lift=Decimal("375.00"),
            estimated_cost_savings=Decimal("50.00"),
            estimated_net_benefit=Decimal("425.00"),
        )

        config = EvaluationConfig(
            mode=EvaluationMode.TIME_BASED,
            baseline_start=datetime.now() - timedelta(days=14),
            baseline_end=datetime.now() - timedelta(days=7),
            treatment_start=datetime.now() - timedelta(days=7),
            treatment_end=datetime.now(),
        )

        all_passed, results = validate_metrics(metrics, config)

        assert all_passed is True
        assert len(results) > 0
        assert all(isinstance(r.passed, bool) for r in results)

    def test_validate_metrics_catches_errors(self):
        """validate_metrics should catch errors and return False."""
        metrics = EvaluationMetrics(
            baseline_transactions=0,  # Error: zero transactions
            baseline_attempts=0,
            treatment_transactions=1000,
            treatment_attempts=1150,
            baseline_auth_rate=Decimal("75.0"),
            treatment_auth_rate=Decimal("80.0"),
            auth_rate_lift_pp=Decimal("5.0"),
            net_approval_uplift_count=50,
            net_approval_uplift_pct=Decimal("6.7"),
            baseline_retry_rate=Decimal("20.0"),
            treatment_retry_rate=Decimal("15.0"),
            retry_rate_change_pp=Decimal("-5.0"),
            baseline_wasted_retry_rate=Decimal("50.0"),
            treatment_wasted_retry_rate=Decimal("40.0"),
            wasted_retry_reduction_pp=Decimal("10.0"),
            baseline_avg_latency_ms=500,
            treatment_avg_latency_ms=480,
            latency_change_ms=-20,
        )

        config = EvaluationConfig(
            mode=EvaluationMode.TIME_BASED,
            baseline_start=datetime.now() - timedelta(days=14),
            baseline_end=datetime.now() - timedelta(days=7),
            treatment_start=datetime.now() - timedelta(days=7),
            treatment_end=datetime.now(),
        )

        all_passed, results = validate_metrics(metrics, config)

        assert all_passed is False
        errors = [r for r in results if not r.passed and r.severity == "error"]
        assert len(errors) > 0
