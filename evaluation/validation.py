"""
Validation and sanity checks for evaluation metrics.

Ensures evaluation results are reasonable and not driven by data issues.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Optional

from evaluation.framework import EvaluationConfig, EvaluationMode
from evaluation.metrics import EvaluationMetrics
from src.core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class ValidationResult:
    """
    Result of validation check.

    Attributes:
        passed: Whether validation passed
        check_name: Name of validation check
        message: Explanation of result
        severity: "error", "warning", or "info"
    """

    passed: bool
    check_name: str
    message: str
    severity: str = "error"  # error, warning, info


class MetricsValidator:
    """
    Validates evaluation metrics for sanity and data quality.

    Checks for:
    - Negative or impossible rates
    - Lift driven by sample size issues
    - Unrealistic financial impacts
    - Insufficient sample sizes
    - Data quality issues
    """

    def __init__(
        self,
        metrics: EvaluationMetrics,
        config: EvaluationConfig,
        min_sample_size: int = 100,
        max_auth_rate: Decimal = Decimal("100.0"),
        max_reasonable_lift_pp: Decimal = Decimal("15.0"),
        max_reasonable_revenue_per_txn: Decimal = Decimal("50.00"),
    ):
        """
        Initialize validator.

        Args:
            metrics: Evaluation metrics to validate
            config: Evaluation configuration
            min_sample_size: Minimum sample size for statistical validity
            max_auth_rate: Maximum possible authorization rate (should be 100%)
            max_reasonable_lift_pp: Maximum reasonable lift in percentage points
            max_reasonable_revenue_per_txn: Maximum reasonable revenue per transaction
        """
        self.metrics = metrics
        self.config = config
        self.min_sample_size = min_sample_size
        self.max_auth_rate = max_auth_rate
        self.max_reasonable_lift_pp = max_reasonable_lift_pp
        self.max_reasonable_revenue_per_txn = max_reasonable_revenue_per_txn

    def validate_all(self) -> list[ValidationResult]:
        """
        Run all validation checks.

        Returns:
            List of validation results
        """
        results = []

        # Core metric validations
        results.append(self._check_no_negative_rates())
        results.append(self._check_rates_in_bounds())
        results.append(self._check_sample_sizes())
        results.append(self._check_lift_not_from_fewer_attempts())
        results.append(self._check_realistic_revenue())
        results.append(self._check_wasted_retry_logic())
        results.append(self._check_latency_reasonable())

        # Statistical validity
        results.append(self._check_statistical_power())

        # Data quality
        results.append(self._check_no_zero_denominators())
        results.append(self._check_attempt_ratio_reasonable())

        logger.info(
            f"Validation completed: {sum(1 for r in results if r.passed)}/{len(results)} checks passed"
        )

        return results

    def _check_no_negative_rates(self) -> ValidationResult:
        """Check that no rates are negative."""
        negative_rates = []

        if self.metrics.baseline_auth_rate < 0:
            negative_rates.append("baseline_auth_rate")
        if self.metrics.treatment_auth_rate < 0:
            negative_rates.append("treatment_auth_rate")
        if self.metrics.baseline_retry_rate < 0:
            negative_rates.append("baseline_retry_rate")
        if self.metrics.treatment_retry_rate < 0:
            negative_rates.append("treatment_retry_rate")
        if self.metrics.baseline_wasted_retry_rate < 0:
            negative_rates.append("baseline_wasted_retry_rate")
        if self.metrics.treatment_wasted_retry_rate < 0:
            negative_rates.append("treatment_wasted_retry_rate")

        if negative_rates:
            return ValidationResult(
                passed=False,
                check_name="no_negative_rates",
                message=f"Negative rates detected: {', '.join(negative_rates)}",
                severity="error",
            )

        return ValidationResult(
            passed=True,
            check_name="no_negative_rates",
            message="All rates are non-negative",
            severity="info",
        )

    def _check_rates_in_bounds(self) -> ValidationResult:
        """Check that rates are within valid bounds (0-100%)."""
        out_of_bounds = []

        if self.metrics.baseline_auth_rate > self.max_auth_rate:
            out_of_bounds.append(
                f"baseline_auth_rate={self.metrics.baseline_auth_rate}%"
            )
        if self.metrics.treatment_auth_rate > self.max_auth_rate:
            out_of_bounds.append(
                f"treatment_auth_rate={self.metrics.treatment_auth_rate}%"
            )
        if self.metrics.baseline_retry_rate > Decimal("100.0"):
            out_of_bounds.append(
                f"baseline_retry_rate={self.metrics.baseline_retry_rate}%"
            )
        if self.metrics.treatment_retry_rate > Decimal("100.0"):
            out_of_bounds.append(
                f"treatment_retry_rate={self.metrics.treatment_retry_rate}%"
            )

        if out_of_bounds:
            return ValidationResult(
                passed=False,
                check_name="rates_in_bounds",
                message=f"Rates exceed valid bounds (0-100%): {', '.join(out_of_bounds)}",
                severity="error",
            )

        return ValidationResult(
            passed=True,
            check_name="rates_in_bounds",
            message="All rates are within valid bounds (0-100%)",
            severity="info",
        )

    def _check_sample_sizes(self) -> ValidationResult:
        """Check that sample sizes are sufficient for statistical validity."""
        insufficient_samples = []

        if self.metrics.baseline_transactions < self.min_sample_size:
            insufficient_samples.append(
                f"baseline_transactions={self.metrics.baseline_transactions}"
            )
        if self.metrics.treatment_transactions < self.min_sample_size:
            insufficient_samples.append(
                f"treatment_transactions={self.metrics.treatment_transactions}"
            )

        if insufficient_samples:
            return ValidationResult(
                passed=False,
                check_name="sufficient_sample_size",
                message=f"Insufficient sample sizes (min={self.min_sample_size}): {', '.join(insufficient_samples)}",
                severity="warning",
            )

        return ValidationResult(
            passed=True,
            check_name="sufficient_sample_size",
            message=f"Sample sizes exceed minimum threshold ({self.min_sample_size})",
            severity="info",
        )

    def _check_lift_not_from_fewer_attempts(self) -> ValidationResult:
        """
        Check that lift is not primarily driven by fewer attempts.

        A common data quality issue: If treatment has far fewer attempts per
        transaction, it might look better simply because we're not trying as hard.
        """
        # Calculate attempts per transaction
        baseline_attempts_per_txn = (
            Decimal(self.metrics.baseline_attempts)
            / Decimal(self.metrics.baseline_transactions)
            if self.metrics.baseline_transactions > 0
            else Decimal("0")
        )

        treatment_attempts_per_txn = (
            Decimal(self.metrics.treatment_attempts)
            / Decimal(self.metrics.treatment_transactions)
            if self.metrics.treatment_transactions > 0
            else Decimal("0")
        )

        # If treatment has significantly fewer attempts per transaction,
        # and we're seeing a lift, that's suspicious
        attempt_reduction_pct = (
            (baseline_attempts_per_txn - treatment_attempts_per_txn)
            / baseline_attempts_per_txn
            * 100
            if baseline_attempts_per_txn > 0
            else Decimal("0")
        )

        # Warning threshold: >20% reduction in attempts with positive lift
        if (
            attempt_reduction_pct > Decimal("20.0")
            and self.metrics.auth_rate_lift_pp > Decimal("0")
        ):
            return ValidationResult(
                passed=False,
                check_name="lift_not_from_fewer_attempts",
                message=(
                    f"Treatment has {attempt_reduction_pct:.1f}% fewer attempts per transaction "
                    f"({baseline_attempts_per_txn:.2f} → {treatment_attempts_per_txn:.2f}). "
                    f"Lift may be driven by reduced retry volume rather than better decisions."
                ),
                severity="warning",
            )

        return ValidationResult(
            passed=True,
            check_name="lift_not_from_fewer_attempts",
            message=f"Attempt rates are comparable (baseline={baseline_attempts_per_txn:.2f}, treatment={treatment_attempts_per_txn:.2f})",
            severity="info",
        )

    def _check_realistic_revenue(self) -> ValidationResult:
        """
        Check that estimated revenue per transaction is realistic.

        Unrealistically high revenue suggests model assumptions are wrong.
        """
        if self.metrics.estimated_revenue_lift is None:
            return ValidationResult(
                passed=True,
                check_name="realistic_revenue",
                message="Revenue metrics not calculated",
                severity="info",
            )

        # Calculate revenue per additional approved transaction
        if self.metrics.net_approval_uplift_count > 0:
            revenue_per_approval = (
                self.metrics.estimated_revenue_lift
                / Decimal(self.metrics.net_approval_uplift_count)
            )

            if revenue_per_approval > self.max_reasonable_revenue_per_txn:
                return ValidationResult(
                    passed=False,
                    check_name="realistic_revenue",
                    message=(
                        f"Revenue per additional approval (${revenue_per_approval:.2f}) "
                        f"exceeds reasonable threshold (${self.max_reasonable_revenue_per_txn:.2f}). "
                        f"Check model assumptions (avg transaction value, interchange rate)."
                    ),
                    severity="warning",
                )

        # Check if total revenue lift is reasonable relative to sample size
        total_revenue_lift = self.metrics.estimated_revenue_lift or Decimal("0")
        revenue_per_treatment_txn = (
            total_revenue_lift / Decimal(self.metrics.treatment_transactions)
            if self.metrics.treatment_transactions > 0
            else Decimal("0")
        )

        if revenue_per_treatment_txn > Decimal("10.00"):
            return ValidationResult(
                passed=False,
                check_name="realistic_revenue",
                message=(
                    f"Revenue lift per treatment transaction (${revenue_per_treatment_txn:.2f}) "
                    f"is unrealistically high. Check model assumptions."
                ),
                severity="warning",
            )

        return ValidationResult(
            passed=True,
            check_name="realistic_revenue",
            message="Revenue estimates appear reasonable",
            severity="info",
        )

    def _check_wasted_retry_logic(self) -> ValidationResult:
        """
        Check that wasted retry calculations make sense.

        Wasted retries should be <= total retries.
        """
        # We can't check directly from metrics, but we can validate the rate
        if self.metrics.baseline_wasted_retry_rate > Decimal("100.0"):
            return ValidationResult(
                passed=False,
                check_name="wasted_retry_logic",
                message=f"Baseline wasted retry rate ({self.metrics.baseline_wasted_retry_rate}%) exceeds 100%",
                severity="error",
            )

        if self.metrics.treatment_wasted_retry_rate > Decimal("100.0"):
            return ValidationResult(
                passed=False,
                check_name="wasted_retry_logic",
                message=f"Treatment wasted retry rate ({self.metrics.treatment_wasted_retry_rate}%) exceeds 100%",
                severity="error",
            )

        return ValidationResult(
            passed=True,
            check_name="wasted_retry_logic",
            message="Wasted retry rates are valid",
            severity="info",
        )

    def _check_latency_reasonable(self) -> ValidationResult:
        """Check that latency values are reasonable (not negative, not absurdly high)."""
        if self.metrics.baseline_avg_latency_ms < 0:
            return ValidationResult(
                passed=False,
                check_name="latency_reasonable",
                message=f"Baseline latency is negative ({self.metrics.baseline_avg_latency_ms}ms)",
                severity="error",
            )

        if self.metrics.treatment_avg_latency_ms < 0:
            return ValidationResult(
                passed=False,
                check_name="latency_reasonable",
                message=f"Treatment latency is negative ({self.metrics.treatment_avg_latency_ms}ms)",
                severity="error",
            )

        # Check for absurdly high latency (>30 seconds)
        if (
            self.metrics.baseline_avg_latency_ms > 30000
            or self.metrics.treatment_avg_latency_ms > 30000
        ):
            return ValidationResult(
                passed=False,
                check_name="latency_reasonable",
                message=(
                    f"Latency values are unreasonably high "
                    f"(baseline={self.metrics.baseline_avg_latency_ms}ms, "
                    f"treatment={self.metrics.treatment_avg_latency_ms}ms)"
                ),
                severity="warning",
            )

        return ValidationResult(
            passed=True,
            check_name="latency_reasonable",
            message="Latency values are reasonable",
            severity="info",
        )

    def _check_statistical_power(self) -> ValidationResult:
        """
        Check if sample sizes provide adequate statistical power.

        Simple heuristic based on minimum detectable effect.
        """
        # For a 1pp lift to be detectable with 80% power at 95% confidence,
        # we need roughly 1500+ transactions per group
        recommended_sample_size = 1500

        if (
            self.metrics.baseline_transactions < recommended_sample_size
            or self.metrics.treatment_transactions < recommended_sample_size
        ):
            return ValidationResult(
                passed=False,
                check_name="statistical_power",
                message=(
                    f"Sample sizes (baseline={self.metrics.baseline_transactions}, "
                    f"treatment={self.metrics.treatment_transactions}) "
                    f"may be insufficient for detecting small effects. "
                    f"Recommended: {recommended_sample_size}+ per group."
                ),
                severity="warning",
            )

        return ValidationResult(
            passed=True,
            check_name="statistical_power",
            message=f"Sample sizes provide adequate statistical power",
            severity="info",
        )

    def _check_no_zero_denominators(self) -> ValidationResult:
        """Check that we're not dividing by zero anywhere."""
        if self.metrics.baseline_transactions == 0:
            return ValidationResult(
                passed=False,
                check_name="no_zero_denominators",
                message="Baseline has zero transactions",
                severity="error",
            )

        if self.metrics.treatment_transactions == 0:
            return ValidationResult(
                passed=False,
                check_name="no_zero_denominators",
                message="Treatment has zero transactions",
                severity="error",
            )

        return ValidationResult(
            passed=True,
            check_name="no_zero_denominators",
            message="No zero-division issues detected",
            severity="info",
        )

    def _check_attempt_ratio_reasonable(self) -> ValidationResult:
        """
        Check that attempts-to-transactions ratio is reasonable.

        Should be >= 1.0 (every transaction has at least one attempt).
        Should be < 5.0 (not retrying excessively).
        """
        baseline_ratio = (
            Decimal(self.metrics.baseline_attempts)
            / Decimal(self.metrics.baseline_transactions)
            if self.metrics.baseline_transactions > 0
            else Decimal("0")
        )

        treatment_ratio = (
            Decimal(self.metrics.treatment_attempts)
            / Decimal(self.metrics.treatment_transactions)
            if self.metrics.treatment_transactions > 0
            else Decimal("0")
        )

        issues = []

        if baseline_ratio < Decimal("1.0"):
            issues.append(
                f"baseline ratio {baseline_ratio:.2f} < 1.0 (fewer attempts than transactions)"
            )
        if treatment_ratio < Decimal("1.0"):
            issues.append(
                f"treatment ratio {treatment_ratio:.2f} < 1.0 (fewer attempts than transactions)"
            )
        if baseline_ratio > Decimal("5.0"):
            issues.append(
                f"baseline ratio {baseline_ratio:.2f} > 5.0 (excessive retrying)"
            )
        if treatment_ratio > Decimal("5.0"):
            issues.append(
                f"treatment ratio {treatment_ratio:.2f} > 5.0 (excessive retrying)"
            )

        if issues:
            return ValidationResult(
                passed=False,
                check_name="attempt_ratio_reasonable",
                message=f"Unusual attempt-to-transaction ratios: {'; '.join(issues)}",
                severity="warning",
            )

        return ValidationResult(
            passed=True,
            check_name="attempt_ratio_reasonable",
            message=f"Attempt ratios are reasonable (baseline={baseline_ratio:.2f}, treatment={treatment_ratio:.2f})",
            severity="info",
        )


def validate_metrics(
    metrics: EvaluationMetrics, config: EvaluationConfig
) -> tuple[bool, list[ValidationResult]]:
    """
    Validate evaluation metrics.

    Args:
        metrics: Evaluation metrics to validate
        config: Evaluation configuration

    Returns:
        Tuple of (all_passed, validation_results)
    """
    validator = MetricsValidator(metrics, config)
    results = validator.validate_all()

    # Check if any errors occurred
    errors = [r for r in results if not r.passed and r.severity == "error"]
    all_passed = len(errors) == 0

    return all_passed, results


def format_validation_results(results: list[ValidationResult]) -> str:
    """
    Format validation results for display.

    Args:
        results: List of validation results

    Returns:
        Formatted string
    """
    lines = []
    lines.append("=" * 80)
    lines.append("VALIDATION RESULTS")
    lines.append("=" * 80)
    lines.append("")

    # Group by severity
    errors = [r for r in results if not r.passed and r.severity == "error"]
    warnings = [r for r in results if not r.passed and r.severity == "warning"]
    passed = [r for r in results if r.passed]

    # Summary
    lines.append(f"Total Checks: {len(results)}")
    lines.append(f"✓ Passed: {len(passed)}")
    lines.append(f"⚠ Warnings: {len(warnings)}")
    lines.append(f"✗ Errors: {len(errors)}")
    lines.append("")

    # Errors
    if errors:
        lines.append("ERRORS:")
        lines.append("-" * 80)
        for result in errors:
            lines.append(f"✗ {result.check_name}")
            lines.append(f"  {result.message}")
            lines.append("")

    # Warnings
    if warnings:
        lines.append("WARNINGS:")
        lines.append("-" * 80)
        for result in warnings:
            lines.append(f"⚠ {result.check_name}")
            lines.append(f"  {result.message}")
            lines.append("")

    # Passed checks (condensed)
    if passed:
        lines.append("PASSED CHECKS:")
        lines.append("-" * 80)
        for result in passed:
            lines.append(f"✓ {result.check_name}: {result.message}")

    lines.append("")
    lines.append("=" * 80)

    return "\n".join(lines)
