"""
Profile validation.

Validates learned issuer profiles for quality, stability, and reasonableness.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Optional

from db.models.issuer_profile import IssuerProfile
from src.core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class ProfileValidationWarning:
    """Warning about profile quality or stability."""

    severity: str  # "error", "warning", "info"
    category: str  # "sample_size", "stability", "metric_bounds", etc.
    message: str
    details: Optional[str] = None


class ProfileValidator:
    """
    Validates issuer profiles.

    Checks for:
    - Sufficient sample size
    - Profile stability (compared to previous)
    - Metric bounds (reasonable values)
    - Internal consistency
    """

    def validate_profile(
        self,
        profile: IssuerProfile,
        previous_profile: Optional[IssuerProfile] = None,
    ) -> list[ProfileValidationWarning]:
        """
        Validate a profile.

        Args:
            profile: Profile to validate
            previous_profile: Previous profile for stability checks (optional)

        Returns:
            List of validation warnings
        """
        warnings = []

        # Sample size validation
        warnings.extend(self._validate_sample_size(profile))

        # Metric bounds validation
        warnings.extend(self._validate_metric_bounds(profile))

        # Internal consistency validation
        warnings.extend(self._validate_consistency(profile))

        # Stability validation (if previous profile available)
        if previous_profile:
            warnings.extend(
                self._validate_stability(profile, previous_profile)
            )

        return warnings

    def _validate_sample_size(
        self, profile: IssuerProfile
    ) -> list[ProfileValidationWarning]:
        """Validate sample size is sufficient."""
        warnings = []

        # Overall sample size
        if profile.sample_size < 10:
            warnings.append(
                ProfileValidationWarning(
                    severity="error",
                    category="sample_size",
                    message=f"Extremely low sample size: {profile.sample_size}",
                    details="Profiles with <10 samples are unreliable. Collect more data before using.",
                )
            )
        elif profile.sample_size < 100:
            warnings.append(
                ProfileValidationWarning(
                    severity="warning",
                    category="sample_size",
                    message=f"Low sample size: {profile.sample_size}",
                    details="Profiles with <100 samples may be unstable. Use with caution.",
                )
            )

        # Amount band sample sizes
        low_bands = []
        if profile.sample_size_0_50 < 10:
            low_bands.append("$0-50")
        if profile.sample_size_50_200 < 10:
            low_bands.append("$50-200")
        if profile.sample_size_200_1000 < 10:
            low_bands.append("$200-1000")
        if profile.sample_size_1000_plus < 10:
            low_bands.append("$1000+")

        if low_bands:
            warnings.append(
                ProfileValidationWarning(
                    severity="info",
                    category="sample_size",
                    message=f"Low sample size in amount bands: {', '.join(low_bands)}",
                    details="Amount-specific approval rates may be unreliable for these bands.",
                )
            )

        return warnings

    def _validate_metric_bounds(
        self, profile: IssuerProfile
    ) -> list[ProfileValidationWarning]:
        """Validate metrics are within reasonable bounds."""
        warnings = []

        # Approval rate bounds (0-100%)
        if profile.approval_rate_overall is not None:
            if (
                profile.approval_rate_overall < 0
                or profile.approval_rate_overall > 100
            ):
                warnings.append(
                    ProfileValidationWarning(
                        severity="error",
                        category="metric_bounds",
                        message=f"Invalid approval rate: {profile.approval_rate_overall}%",
                        details="Approval rate must be between 0-100%",
                    )
                )
            elif profile.approval_rate_overall < 30:
                warnings.append(
                    ProfileValidationWarning(
                        severity="warning",
                        category="metric_bounds",
                        message=f"Extremely low approval rate: {profile.approval_rate_overall}%",
                        details="Approval rates <30% are unusual. Verify issuer configuration.",
                    )
                )
            elif profile.approval_rate_overall > 98:
                warnings.append(
                    ProfileValidationWarning(
                        severity="warning",
                        category="metric_bounds",
                        message=f"Extremely high approval rate: {profile.approval_rate_overall}%",
                        details="Approval rates >98% are unusual. May indicate lack of fraud controls.",
                    )
                )

        # Retry success rate bounds
        if profile.retry_success_rate is not None:
            if profile.retry_success_rate < 0 or profile.retry_success_rate > 100:
                warnings.append(
                    ProfileValidationWarning(
                        severity="error",
                        category="metric_bounds",
                        message=f"Invalid retry success rate: {profile.retry_success_rate}%",
                        details="Retry success rate must be between 0-100%",
                    )
                )
            elif profile.retry_success_rate > 50:
                warnings.append(
                    ProfileValidationWarning(
                        severity="warning",
                        category="metric_bounds",
                        message=f"Unusually high retry success rate: {profile.retry_success_rate}%",
                        details="Retry success rates >50% are unusual. Verify calculation.",
                    )
                )

        # Latency bounds
        if profile.p99_latency_ms is not None:
            if profile.p99_latency_ms < 0:
                warnings.append(
                    ProfileValidationWarning(
                        severity="error",
                        category="metric_bounds",
                        message=f"Invalid P99 latency: {profile.p99_latency_ms}ms",
                        details="Latency cannot be negative",
                    )
                )
            elif profile.p99_latency_ms > 10000:
                warnings.append(
                    ProfileValidationWarning(
                        severity="warning",
                        category="metric_bounds",
                        message=f"Extremely high P99 latency: {profile.p99_latency_ms}ms",
                        details="P99 latency >10s is unusual. Issuer may have availability issues.",
                    )
                )

        # Timeout rate bounds
        if profile.timeout_rate is not None:
            if profile.timeout_rate > 20:
                warnings.append(
                    ProfileValidationWarning(
                        severity="warning",
                        category="metric_bounds",
                        message=f"High timeout rate: {profile.timeout_rate}%",
                        details="Timeout rates >20% indicate serious availability issues.",
                    )
                )

        return warnings

    def _validate_consistency(
        self, profile: IssuerProfile
    ) -> list[ProfileValidationWarning]:
        """Validate internal consistency of metrics."""
        warnings = []

        # Soft + Hard decline rates should not exceed 100%
        if (
            profile.soft_decline_rate is not None
            and profile.hard_decline_rate is not None
        ):
            total_decline_rate = (
                profile.soft_decline_rate + profile.hard_decline_rate
            )
            if total_decline_rate > 100:
                warnings.append(
                    ProfileValidationWarning(
                        severity="error",
                        category="consistency",
                        message="Soft + hard decline rates exceed 100%",
                        details=f"Soft: {profile.soft_decline_rate}%, Hard: {profile.hard_decline_rate}%",
                    )
                )

        # Fraud + NSF + Limit should not exceed total declines
        if all(
            [
                profile.fraud_decline_rate,
                profile.nsf_decline_rate,
                profile.limit_decline_rate,
                profile.soft_decline_rate,
                profile.hard_decline_rate,
            ]
        ):
            specific_declines = (
                profile.fraud_decline_rate
                + profile.nsf_decline_rate
                + profile.limit_decline_rate
            )
            total_declines = (
                profile.soft_decline_rate + profile.hard_decline_rate
            )
            if specific_declines > total_declines * Decimal("1.1"):  # 10% tolerance
                warnings.append(
                    ProfileValidationWarning(
                        severity="warning",
                        category="consistency",
                        message="Specific decline rates exceed total decline rate",
                        details=f"Fraud+NSF+Limit: {specific_declines}%, Total: {total_declines}%",
                    )
                )

        # P50 <= P95 <= P99
        if all([profile.p50_latency_ms, profile.p95_latency_ms, profile.p99_latency_ms]):
            if not (
                profile.p50_latency_ms
                <= profile.p95_latency_ms
                <= profile.p99_latency_ms
            ):
                warnings.append(
                    ProfileValidationWarning(
                        severity="error",
                        category="consistency",
                        message="Latency percentiles violate ordering",
                        details=f"P50: {profile.p50_latency_ms}ms, P95: {profile.p95_latency_ms}ms, P99: {profile.p99_latency_ms}ms",
                    )
                )

        return warnings

    def _validate_stability(
        self, profile: IssuerProfile, previous: IssuerProfile
    ) -> list[ProfileValidationWarning]:
        """Validate profile stability compared to previous snapshot."""
        warnings = []

        # Approval rate stability (should not change by >10pp)
        if (
            profile.approval_rate_overall is not None
            and previous.approval_rate_overall is not None
        ):
            diff = abs(
                profile.approval_rate_overall - previous.approval_rate_overall
            )
            if diff > 10:
                warnings.append(
                    ProfileValidationWarning(
                        severity="warning",
                        category="stability",
                        message=f"Large approval rate change: {diff}pp",
                        details=f"Previous: {previous.approval_rate_overall}%, Current: {profile.approval_rate_overall}%",
                    )
                )

        # Retry success rate stability
        if (
            profile.retry_success_rate is not None
            and previous.retry_success_rate is not None
        ):
            diff = abs(
                profile.retry_success_rate - previous.retry_success_rate
            )
            if diff > 10:
                warnings.append(
                    ProfileValidationWarning(
                        severity="warning",
                        category="stability",
                        message=f"Large retry success rate change: {diff}pp",
                        details=f"Previous: {previous.retry_success_rate}%, Current: {profile.retry_success_rate}%",
                    )
                )

        # Segment stability (should not change frequently)
        if profile.behavior_segment != previous.behavior_segment:
            warnings.append(
                ProfileValidationWarning(
                    severity="info",
                    category="stability",
                    message="Behavior segment changed",
                    details=f"Previous: {previous.behavior_segment}, Current: {profile.behavior_segment}",
                )
            )

        # Latency stability (P95 should not change by >100%)
        if (
            profile.p95_latency_ms is not None
            and previous.p95_latency_ms is not None
            and previous.p95_latency_ms > 0
        ):
            pct_change = (
                abs(profile.p95_latency_ms - previous.p95_latency_ms)
                / previous.p95_latency_ms
                * 100
            )
            if pct_change > 100:
                warnings.append(
                    ProfileValidationWarning(
                        severity="warning",
                        category="stability",
                        message=f"Large P95 latency change: {pct_change:.0f}%",
                        details=f"Previous: {previous.p95_latency_ms}ms, Current: {profile.p95_latency_ms}ms",
                    )
                )

        return warnings


def print_validation_report(
    warnings: list[ProfileValidationWarning], issuer_name: str
) -> None:
    """
    Print validation report to console.

    Args:
        warnings: Validation warnings
        issuer_name: Issuer name for report header
    """
    if not warnings:
        logger.info(f"✅ Profile validation passed for {issuer_name}")
        return

    logger.warning(f"⚠️  Profile validation warnings for {issuer_name}:")

    errors = [w for w in warnings if w.severity == "error"]
    warnings_list = [w for w in warnings if w.severity == "warning"]
    infos = [w for w in warnings if w.severity == "info"]

    if errors:
        logger.error(f"  {len(errors)} ERROR(S):")
        for warning in errors:
            logger.error(f"    [{warning.category}] {warning.message}")
            if warning.details:
                logger.error(f"      {warning.details}")

    if warnings_list:
        logger.warning(f"  {len(warnings_list)} WARNING(S):")
        for warning in warnings_list:
            logger.warning(f"    [{warning.category}] {warning.message}")
            if warning.details:
                logger.warning(f"      {warning.details}")

    if infos:
        logger.info(f"  {len(infos)} INFO:")
        for warning in infos:
            logger.info(f"    [{warning.category}] {warning.message}")
            if warning.details:
                logger.info(f"      {warning.details}")
