"""
Issuer profile learner.

Orchestrates the learning process: computes features, segments issuers,
and persists profiles to the database.
"""

from datetime import datetime
from typing import Optional
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models.issuer import Issuer
from db.models.issuer_profile import IssuerProfile
from learning.feature_computation import compute_issuer_features
from learning.segmentation import (
    classify_risk_profile,
    segment_issuer,
)
from learning.validation import ProfileValidator, print_validation_report
from src.core.logging import get_logger

logger = get_logger(__name__)


class IssuerProfileLearner:
    """
    Learns and persists issuer behavior profiles.

    This class orchestrates the full learning pipeline:
    1. Compute features from historical data
    2. Segment issuer based on behavior
    3. Validate profile quality
    4. Persist to database
    5. Log changes
    """

    def __init__(self, session: AsyncSession):
        """
        Initialize learner.

        Args:
            session: Database session
        """
        self.session = session

    async def learn_issuer_profile(
        self,
        issuer_id: UUID,
        window_days: int = 30,
        exclude_recent_hours: int = 24,
    ) -> IssuerProfile:
        """
        Learn profile for a single issuer.

        Args:
            issuer_id: Issuer to learn profile for
            window_days: Days of historical data to analyze
            exclude_recent_hours: Hours of recent data to exclude

        Returns:
            Created IssuerProfile

        Raises:
            ValueError: If issuer not found or has insufficient data
        """
        logger.info(f"Learning profile for issuer {issuer_id}")

        # Verify issuer exists
        issuer = await self._get_issuer(issuer_id)
        if not issuer:
            raise ValueError(f"Issuer {issuer_id} not found")

        logger.info(
            f"Learning profile for {issuer.name} ({issuer.issuer_code})"
        )

        # Compute features
        try:
            features = await compute_issuer_features(
                self.session,
                issuer_id,
                window_days=window_days,
                exclude_recent_hours=exclude_recent_hours,
            )
        except ValueError as e:
            logger.error(f"Failed to compute features for issuer {issuer_id}: {e}")
            raise

        # Segment issuer
        behavior_segment = segment_issuer(features)
        risk_profile = classify_risk_profile(features)

        logger.info(
            f"Issuer {issuer.issuer_code} segmented as {behavior_segment} "
            f"with {risk_profile} risk profile"
        )

        # Check for previous profile
        previous_profile = await self._get_latest_profile(issuer_id)
        if previous_profile:
            await self._log_profile_changes(previous_profile, features, behavior_segment)

        # Create profile
        profile = IssuerProfile(
            id=uuid4(),
            issuer_id=issuer_id,
            snapshot_timestamp=features.snapshot_timestamp,
            sample_size=features.sample_size,
            days_of_data=features.days_of_data,
            confidence_score=features.confidence_score,
            approval_rate_overall=features.approval_rate_overall,
            approval_rate_0_50=features.approval_rate_0_50,
            approval_rate_50_200=features.approval_rate_50_200,
            approval_rate_200_1000=features.approval_rate_200_1000,
            approval_rate_1000_plus=features.approval_rate_1000_plus,
            sample_size_0_50=features.sample_size_0_50,
            sample_size_50_200=features.sample_size_50_200,
            sample_size_200_1000=features.sample_size_200_1000,
            sample_size_1000_plus=features.sample_size_1000_plus,
            soft_decline_rate=features.soft_decline_rate,
            hard_decline_rate=features.hard_decline_rate,
            fraud_decline_rate=features.fraud_decline_rate,
            nsf_decline_rate=features.nsf_decline_rate,
            limit_decline_rate=features.limit_decline_rate,
            retry_success_rate=features.retry_success_rate,
            retry_penalty_rate=features.retry_penalty_rate,
            avg_retries_per_transaction=features.avg_retries_per_transaction,
            retried_transaction_count=features.retried_transaction_count,
            avg_latency_ms=features.avg_latency_ms,
            p50_latency_ms=features.p50_latency_ms,
            p95_latency_ms=features.p95_latency_ms,
            p99_latency_ms=features.p99_latency_ms,
            timeout_rate=features.timeout_rate,
            unavailable_rate=features.unavailable_rate,
            behavior_segment=behavior_segment,
            risk_profile=risk_profile,
            three_ds_uplift=None,  # Placeholder for future
            three_ds_sample_size=None,  # Placeholder for future
            notes=features.notes,
        )

        # Validate profile
        validator = ProfileValidator()
        validation_warnings = validator.validate_profile(profile, previous_profile)

        if validation_warnings:
            print_validation_report(validation_warnings, issuer.name)

        # Persist
        self.session.add(profile)
        await self.session.commit()
        await self.session.refresh(profile)

        logger.info(
            f"Profile created for issuer {issuer.issuer_code} "
            f"(id={profile.id}, confidence={profile.confidence_score})"
        )

        return profile

    async def learn_all_profiles(
        self,
        window_days: int = 30,
        exclude_recent_hours: int = 24,
        min_sample_size: int = 10,
    ) -> list[IssuerProfile]:
        """
        Learn profiles for all issuers.

        Args:
            window_days: Days of historical data to analyze
            exclude_recent_hours: Hours of recent data to exclude
            min_sample_size: Minimum samples required (issuers with fewer are skipped)

        Returns:
            List of created IssuerProfiles
        """
        logger.info("Learning profiles for all issuers")

        # Get all issuers
        issuers = await self._get_all_issuers()
        logger.info(f"Found {len(issuers)} issuers")

        profiles = []
        skipped = []
        errors = []

        for issuer in issuers:
            try:
                profile = await self.learn_issuer_profile(
                    issuer.id,
                    window_days=window_days,
                    exclude_recent_hours=exclude_recent_hours,
                )
                profiles.append(profile)
            except ValueError as e:
                # Insufficient data - skip
                logger.warning(f"Skipping issuer {issuer.issuer_code}: {e}")
                skipped.append(issuer.issuer_code)
            except Exception as e:
                # Unexpected error
                logger.error(
                    f"Error learning profile for issuer {issuer.issuer_code}: {e}",
                    exc_info=True,
                )
                errors.append((issuer.issuer_code, str(e)))

        logger.info(
            f"Profile learning complete: {len(profiles)} created, "
            f"{len(skipped)} skipped, {len(errors)} errors"
        )

        if skipped:
            logger.info(f"Skipped issuers: {', '.join(skipped)}")

        if errors:
            logger.error(
                f"Errors: {', '.join([f'{code}: {err}' for code, err in errors])}"
            )

        return profiles

    async def _get_issuer(self, issuer_id: UUID) -> Optional[Issuer]:
        """Get issuer by ID."""
        result = await self.session.execute(
            select(Issuer).where(Issuer.id == issuer_id)
        )
        return result.scalar_one_or_none()

    async def _get_all_issuers(self) -> list[Issuer]:
        """Get all issuers."""
        result = await self.session.execute(select(Issuer))
        return list(result.scalars().all())

    async def _get_latest_profile(
        self, issuer_id: UUID
    ) -> Optional[IssuerProfile]:
        """Get latest profile for issuer."""
        result = await self.session.execute(
            select(IssuerProfile)
            .where(IssuerProfile.issuer_id == issuer_id)
            .order_by(IssuerProfile.snapshot_timestamp.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def _log_profile_changes(
        self,
        previous_profile: IssuerProfile,
        new_features,
        new_segment: str,
    ) -> None:
        """Log significant changes between profiles."""
        changes = []

        # Check approval rate change
        if (
            previous_profile.approval_rate_overall is not None
            and new_features.approval_rate_overall is not None
        ):
            diff = abs(
                new_features.approval_rate_overall
                - previous_profile.approval_rate_overall
            )
            if diff > 5:  # More than 5 percentage points
                changes.append(
                    f"Approval rate changed by {diff}pp "
                    f"({previous_profile.approval_rate_overall}% → "
                    f"{new_features.approval_rate_overall}%)"
                )

        # Check segment change
        if previous_profile.behavior_segment != new_segment:
            changes.append(
                f"Segment changed from {previous_profile.behavior_segment} "
                f"to {new_segment}"
            )

        # Check retry success rate change
        if (
            previous_profile.retry_success_rate is not None
            and new_features.retry_success_rate is not None
        ):
            diff = abs(
                new_features.retry_success_rate
                - previous_profile.retry_success_rate
            )
            if diff > 5:
                changes.append(
                    f"Retry success rate changed by {diff}pp "
                    f"({previous_profile.retry_success_rate}% → "
                    f"{new_features.retry_success_rate}%)"
                )

        # Check latency change
        if (
            previous_profile.p95_latency_ms is not None
            and new_features.p95_latency_ms is not None
        ):
            pct_change = (
                abs(
                    new_features.p95_latency_ms
                    - previous_profile.p95_latency_ms
                )
                / previous_profile.p95_latency_ms
                * 100
            )
            if pct_change > 50:  # More than 50% change
                changes.append(
                    f"P95 latency changed by {pct_change:.0f}% "
                    f"({previous_profile.p95_latency_ms}ms → "
                    f"{new_features.p95_latency_ms}ms)"
                )

        if changes:
            logger.warning(
                f"Significant profile changes detected for issuer {new_features.issuer_id}: "
                f"{'; '.join(changes)}"
            )
        else:
            logger.info(f"Profile stable for issuer {new_features.issuer_id}")


async def get_active_profile(
    session: AsyncSession, issuer_id: UUID
) -> Optional[IssuerProfile]:
    """
    Get the most recent active profile for an issuer.

    Args:
        session: Database session
        issuer_id: Issuer ID

    Returns:
        Latest IssuerProfile, or None if no profile exists
    """
    result = await session.execute(
        select(IssuerProfile)
        .where(IssuerProfile.issuer_id == issuer_id)
        .order_by(IssuerProfile.snapshot_timestamp.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def get_all_active_profiles(
    session: AsyncSession,
) -> list[IssuerProfile]:
    """
    Get the most recent profile for each issuer.

    Args:
        session: Database session

    Returns:
        List of latest IssuerProfiles (one per issuer)
    """
    # This query gets the latest profile for each issuer
    query = """
    SELECT DISTINCT ON (issuer_id) *
    FROM issuer_profile
    ORDER BY issuer_id, snapshot_timestamp DESC
    """

    result = await session.execute(query)
    return list(result.scalars().all())
