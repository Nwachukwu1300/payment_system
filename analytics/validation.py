"""
Data validation and sanity checks.

Surfaces warnings if metrics look wrong or data quality issues exist.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import List

from sqlalchemy.ext.asyncio import AsyncSession

from analytics.metrics import MetricsCalculator


@dataclass
class ValidationWarning:
    """A data validation warning."""

    severity: str  # "error", "warning", "info"
    category: str  # e.g., "approval_rate", "retry_logic", "data_quality"
    message: str
    details: str


class DataValidator:
    """
    Validates payment metrics for sanity.

    Catches common data quality issues and suspicious patterns.
    """

    def __init__(self, db_session: AsyncSession):
        self.db_session = db_session
        self.metrics_calculator = MetricsCalculator(db_session)

    async def validate_all(self) -> List[ValidationWarning]:
        """
        Run all validation checks.

        Returns:
            List of validation warnings
        """
        warnings = []

        # Get metrics
        metrics = await self.metrics_calculator.get_authorization_metrics()

        # Run validation checks
        warnings.extend(self._validate_approval_rate(metrics))
        warnings.extend(self._validate_retry_logic(metrics))
        warnings.extend(self._validate_decline_distribution(metrics))
        warnings.extend(await self._validate_data_quality())

        return warnings

    def _validate_approval_rate(self, metrics) -> List[ValidationWarning]:
        """Validate approval rate is in reasonable range."""
        warnings = []

        # Approval rate should be between 50% and 95%
        if metrics.approval_rate < 50:
            warnings.append(
                ValidationWarning(
                    severity="error",
                    category="approval_rate",
                    message=f"Approval rate is abnormally low: {metrics.approval_rate}%",
                    details="Expected approval rate between 50-95%. "
                    "Check for issuer outages or systemic problems.",
                )
            )
        elif metrics.approval_rate < 65:
            warnings.append(
                ValidationWarning(
                    severity="warning",
                    category="approval_rate",
                    message=f"Approval rate is below normal: {metrics.approval_rate}%",
                    details="Expected approval rate above 65%. "
                    "Investigate issuer performance and decline reasons.",
                )
            )

        if metrics.approval_rate > 95:
            warnings.append(
                ValidationWarning(
                    severity="warning",
                    category="approval_rate",
                    message=f"Approval rate is unusually high: {metrics.approval_rate}%",
                    details="Approval rate above 95% is suspicious. "
                    "Verify issuer simulation is working correctly.",
                )
            )

        return warnings

    def _validate_retry_logic(self, metrics) -> List[ValidationWarning]:
        """Validate retry behavior is working correctly."""
        warnings = []

        # Soft declines should sometimes be retried
        if metrics.soft_declines > 0 and metrics.total_retries == 0:
            warnings.append(
                ValidationWarning(
                    severity="error",
                    category="retry_logic",
                    message="Soft declines detected but no retries attempted",
                    details=f"{metrics.soft_declines} soft declines with 0 retries. "
                    "Retry policy may not be enabled.",
                )
            )

        # Hard declines should almost never be retried
        if metrics.hard_declines > 0:
            hard_decline_retry_rate = metrics.total_retries / max(metrics.hard_declines, 1)
            if hard_decline_retry_rate > 0.5:
                warnings.append(
                    ValidationWarning(
                        severity="warning",
                        category="retry_logic",
                        message="High retry rate on hard declines",
                        details=f"{metrics.hard_declines} hard declines with {metrics.total_retries} retries. "
                        "Hard declines should not be retried.",
                    )
                )

        # Recovery rate should be positive if retries exist
        if metrics.total_retries > 10 and metrics.retry_recovery_rate < 1:
            warnings.append(
                ValidationWarning(
                    severity="warning",
                    category="retry_logic",
                    message=f"Retry recovery rate is very low: {metrics.retry_recovery_rate}%",
                    details="Retries are happening but almost none succeed. "
                    "Review retry eligibility rules.",
                )
            )

        # Wasted retry rate should not be too high
        if metrics.total_retries > 10 and metrics.wasted_retry_rate > 85:
            warnings.append(
                ValidationWarning(
                    severity="warning",
                    category="retry_logic",
                    message=f"Wasted retry rate is very high: {metrics.wasted_retry_rate}%",
                    details="Most retries are failing. Consider more selective retry logic.",
                )
            )

        return warnings

    def _validate_decline_distribution(self, metrics) -> List[ValidationWarning]:
        """Validate decline type distribution."""
        warnings = []

        total_declines = metrics.soft_declines + metrics.hard_declines

        if total_declines > 0:
            soft_decline_pct = Decimal(metrics.soft_declines) / Decimal(total_declines) * 100

            # Soft declines should be majority (60-80%)
            if soft_decline_pct < 40:
                warnings.append(
                    ValidationWarning(
                        severity="warning",
                        category="decline_distribution",
                        message=f"Low soft decline rate: {soft_decline_pct:.1f}%",
                        details="Soft declines should typically be 60-80% of declines. "
                        "High hard decline rate may indicate fraud issues.",
                    )
                )

            if soft_decline_pct > 90:
                warnings.append(
                    ValidationWarning(
                        severity="info",
                        category="decline_distribution",
                        message=f"Very high soft decline rate: {soft_decline_pct:.1f}%",
                        details="Almost all declines are soft. This is good for retry opportunities.",
                    )
                )

        return warnings

    async def _validate_data_quality(self) -> List[ValidationWarning]:
        """Validate basic data quality."""
        warnings = []

        # Check for missing data
        from sqlalchemy import text

        # Check for attempts without results
        query = text("""
            SELECT COUNT(*)
            FROM authorization_attempt a
            LEFT JOIN authorization_result r ON r.authorization_attempt_id = a.id
            WHERE r.id IS NULL
        """)
        result = await self.db_session.execute(query)
        missing_results = result.scalar()

        if missing_results > 0:
            warnings.append(
                ValidationWarning(
                    severity="error",
                    category="data_quality",
                    message=f"Found {missing_results} attempts without results",
                    details="Every authorization attempt should have a result. "
                    "This indicates a data integrity issue.",
                )
            )

        # Check for broken retry chains
        query = text("""
            SELECT COUNT(*)
            FROM authorization_attempt a
            WHERE a.is_retry = true
              AND a.previous_attempt_id IS NULL
        """)
        result = await self.db_session.execute(query)
        broken_chains = result.scalar()

        if broken_chains > 0:
            warnings.append(
                ValidationWarning(
                    severity="error",
                    category="data_quality",
                    message=f"Found {broken_chains} retries without previous_attempt_id",
                    details="Retry attempts must link to previous attempt. "
                    "This indicates a data integrity issue.",
                )
            )

        # Check for unrealistic latency
        query = text("""
            SELECT COUNT(*)
            FROM authorization_result
            WHERE latency_ms > 10000 OR latency_ms < 0
        """)
        result = await self.db_session.execute(query)
        unrealistic_latency = result.scalar()

        if unrealistic_latency > 0:
            warnings.append(
                ValidationWarning(
                    severity="warning",
                    category="data_quality",
                    message=f"Found {unrealistic_latency} results with unrealistic latency",
                    details="Latency should be 0-10000ms. Check issuer simulation logic.",
                )
            )

        return warnings


async def print_validation_report(db_session: AsyncSession):
    """
    Print a validation report to console.

    Useful for quick sanity checks.
    """
    validator = DataValidator(db_session)
    warnings = await validator.validate_all()

    if not warnings:
        print("✅ All validation checks passed")
        return

    print(f"\n⚠️  Found {len(warnings)} validation warnings:\n")

    for warning in warnings:
        icon = {
            "error": "❌",
            "warning": "⚠️ ",
            "info": "ℹ️ ",
        }.get(warning.severity, "•")

        print(f"{icon} [{warning.category}] {warning.message}")
        print(f"   {warning.details}\n")
