"""
Feature computation for issuer behavior learning.

Computes metrics from historical authorization data to build issuer profiles.
Uses rolling windows and excludes incomplete recent data for stability.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Optional
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class AmountBandMetrics:
    """Metrics for a specific amount band."""

    approval_rate: Optional[Decimal]
    sample_size: int


@dataclass
class IssuerFeatures:
    """
    Computed features for an issuer.

    These features are derived from historical authorization data
    and represent learned behavior patterns.
    """

    # Metadata
    issuer_id: UUID
    snapshot_timestamp: datetime
    sample_size: int
    days_of_data: int
    confidence_score: Optional[Decimal]

    # Overall approval rate
    approval_rate_overall: Optional[Decimal]

    # Approval rates by amount band
    approval_rate_0_50: Optional[Decimal]
    approval_rate_50_200: Optional[Decimal]
    approval_rate_200_1000: Optional[Decimal]
    approval_rate_1000_plus: Optional[Decimal]

    # Sample sizes by amount band
    sample_size_0_50: int
    sample_size_50_200: int
    sample_size_200_1000: int
    sample_size_1000_plus: int

    # Decline distribution
    soft_decline_rate: Optional[Decimal]
    hard_decline_rate: Optional[Decimal]
    fraud_decline_rate: Optional[Decimal]
    nsf_decline_rate: Optional[Decimal]
    limit_decline_rate: Optional[Decimal]

    # Retry behavior
    retry_success_rate: Optional[Decimal]
    retry_penalty_rate: Optional[Decimal]
    avg_retries_per_transaction: Optional[Decimal]
    retried_transaction_count: int

    # Latency profile
    avg_latency_ms: Optional[int]
    p50_latency_ms: Optional[int]
    p95_latency_ms: Optional[int]
    p99_latency_ms: Optional[int]
    timeout_rate: Optional[Decimal]
    unavailable_rate: Optional[Decimal]

    # Notes
    notes: Optional[str] = None


async def compute_issuer_features(
    session: AsyncSession,
    issuer_id: UUID,
    window_days: int = 30,
    exclude_recent_hours: int = 24,
) -> IssuerFeatures:
    """
    Compute all features for an issuer from historical data.

    Args:
        session: Database session
        issuer_id: Issuer to compute features for
        window_days: Number of days of historical data to analyze (default 30)
        exclude_recent_hours: Hours of recent data to exclude (default 24, to avoid incomplete data)

    Returns:
        IssuerFeatures with all computed metrics

    Raises:
        ValueError: If issuer has insufficient data
    """
    logger.info(
        f"Computing features for issuer {issuer_id} "
        f"(window={window_days}d, exclude={exclude_recent_hours}h)"
    )

    snapshot_timestamp = datetime.utcnow()
    start_time = snapshot_timestamp - timedelta(days=window_days)
    end_time = snapshot_timestamp - timedelta(hours=exclude_recent_hours)

    # Get basic metrics and sample size
    basic_metrics = await _compute_basic_metrics(
        session, issuer_id, start_time, end_time
    )

    if basic_metrics["sample_size"] == 0:
        raise ValueError(
            f"Issuer {issuer_id} has no data in window "
            f"({start_time} to {end_time})"
        )

    logger.info(f"Sample size: {basic_metrics['sample_size']}")

    # Compute metrics by category
    amount_band_metrics = await _compute_amount_band_metrics(
        session, issuer_id, start_time, end_time
    )

    decline_metrics = await _compute_decline_metrics(
        session, issuer_id, start_time, end_time
    )

    retry_metrics = await _compute_retry_metrics(
        session, issuer_id, start_time, end_time
    )

    latency_metrics = await _compute_latency_metrics(
        session, issuer_id, start_time, end_time
    )

    # Compute confidence score
    confidence_score = _compute_confidence_score(
        sample_size=basic_metrics["sample_size"],
        days_of_data=window_days,
        approval_rate_variance=basic_metrics.get("approval_rate_variance"),
    )

    # Build notes
    notes = _build_notes(
        sample_size=basic_metrics["sample_size"],
        confidence_score=confidence_score,
        amount_band_metrics=amount_band_metrics,
    )

    return IssuerFeatures(
        issuer_id=issuer_id,
        snapshot_timestamp=snapshot_timestamp,
        sample_size=basic_metrics["sample_size"],
        days_of_data=window_days,
        confidence_score=confidence_score,
        approval_rate_overall=basic_metrics.get("approval_rate"),
        approval_rate_0_50=amount_band_metrics["0-50"].approval_rate,
        approval_rate_50_200=amount_band_metrics["50-200"].approval_rate,
        approval_rate_200_1000=amount_band_metrics["200-1000"].approval_rate,
        approval_rate_1000_plus=amount_band_metrics["1000+"].approval_rate,
        sample_size_0_50=amount_band_metrics["0-50"].sample_size,
        sample_size_50_200=amount_band_metrics["50-200"].sample_size,
        sample_size_200_1000=amount_band_metrics["200-1000"].sample_size,
        sample_size_1000_plus=amount_band_metrics["1000+"].sample_size,
        soft_decline_rate=decline_metrics.get("soft_decline_rate"),
        hard_decline_rate=decline_metrics.get("hard_decline_rate"),
        fraud_decline_rate=decline_metrics.get("fraud_decline_rate"),
        nsf_decline_rate=decline_metrics.get("nsf_decline_rate"),
        limit_decline_rate=decline_metrics.get("limit_decline_rate"),
        retry_success_rate=retry_metrics.get("retry_success_rate"),
        retry_penalty_rate=retry_metrics.get("retry_penalty_rate"),
        avg_retries_per_transaction=retry_metrics.get("avg_retries_per_transaction"),
        retried_transaction_count=retry_metrics.get("retried_transaction_count", 0),
        avg_latency_ms=latency_metrics.get("avg_latency_ms"),
        p50_latency_ms=latency_metrics.get("p50_latency_ms"),
        p95_latency_ms=latency_metrics.get("p95_latency_ms"),
        p99_latency_ms=latency_metrics.get("p99_latency_ms"),
        timeout_rate=latency_metrics.get("timeout_rate"),
        unavailable_rate=latency_metrics.get("unavailable_rate"),
        notes=notes,
    )


async def _compute_basic_metrics(
    session: AsyncSession,
    issuer_id: UUID,
    start_time: datetime,
    end_time: datetime,
) -> dict:
    """Compute basic overall metrics."""
    query = text(
        """
        SELECT
            COUNT(*) as sample_size,
            COUNT(DISTINCT DATE_TRUNC('day', a.created_at)) as days_of_data,
            ROUND(100.0 * SUM(CASE WHEN r.approved THEN 1 ELSE 0 END) / COUNT(*), 2) as approval_rate,
            VARIANCE(CASE WHEN r.approved THEN 100.0 ELSE 0.0 END) as approval_rate_variance
        FROM authorization_attempt a
        JOIN authorization_result r ON r.authorization_attempt_id = a.id
        WHERE a.issuer_id = :issuer_id
          AND a.created_at >= :start_time
          AND a.created_at < :end_time
    """
    )

    result = await session.execute(
        query,
        {
            "issuer_id": str(issuer_id),
            "start_time": start_time,
            "end_time": end_time,
        },
    )
    row = result.fetchone()

    return {
        "sample_size": row.sample_size if row else 0,
        "days_of_data": row.days_of_data if row else 0,
        "approval_rate": Decimal(str(row.approval_rate)) if row and row.approval_rate else None,
        "approval_rate_variance": float(row.approval_rate_variance) if row and row.approval_rate_variance else None,
    }


async def _compute_amount_band_metrics(
    session: AsyncSession,
    issuer_id: UUID,
    start_time: datetime,
    end_time: datetime,
) -> dict[str, AmountBandMetrics]:
    """Compute approval rates by amount band."""
    query = text(
        """
        SELECT
            CASE
                WHEN t.amount < 50 THEN '0-50'
                WHEN t.amount < 200 THEN '50-200'
                WHEN t.amount < 1000 THEN '200-1000'
                ELSE '1000+'
            END as amount_band,
            COUNT(*) as sample_size,
            ROUND(100.0 * SUM(CASE WHEN r.approved THEN 1 ELSE 0 END) / COUNT(*), 2) as approval_rate
        FROM authorization_attempt a
        JOIN authorization_result r ON r.authorization_attempt_id = a.id
        JOIN transaction t ON t.id = a.transaction_id
        WHERE a.issuer_id = :issuer_id
          AND a.created_at >= :start_time
          AND a.created_at < :end_time
        GROUP BY amount_band
    """
    )

    result = await session.execute(
        query,
        {
            "issuer_id": str(issuer_id),
            "start_time": start_time,
            "end_time": end_time,
        },
    )

    # Initialize all bands with zero metrics
    metrics = {
        "0-50": AmountBandMetrics(approval_rate=None, sample_size=0),
        "50-200": AmountBandMetrics(approval_rate=None, sample_size=0),
        "200-1000": AmountBandMetrics(approval_rate=None, sample_size=0),
        "1000+": AmountBandMetrics(approval_rate=None, sample_size=0),
    }

    # Update with actual data
    for row in result:
        approval_rate = Decimal(str(row.approval_rate)) if row.approval_rate else None
        metrics[row.amount_band] = AmountBandMetrics(
            approval_rate=approval_rate,
            sample_size=row.sample_size,
        )

    return metrics


async def _compute_decline_metrics(
    session: AsyncSession,
    issuer_id: UUID,
    start_time: datetime,
    end_time: datetime,
) -> dict:
    """Compute decline distribution metrics."""
    query = text(
        """
        WITH decline_types AS (
            SELECT
                r.response_code,
                r.decline_type,
                COUNT(*) as count
            FROM authorization_attempt a
            JOIN authorization_result r ON r.authorization_attempt_id = a.id
            WHERE a.issuer_id = :issuer_id
              AND a.created_at >= :start_time
              AND a.created_at < :end_time
              AND NOT r.approved
            GROUP BY r.response_code, r.decline_type
        ),
        total_attempts AS (
            SELECT COUNT(*) as total
            FROM authorization_attempt a
            WHERE a.issuer_id = :issuer_id
              AND a.created_at >= :start_time
              AND a.created_at < :end_time
        )
        SELECT
            ROUND(100.0 * SUM(CASE WHEN decline_type = 'SOFT' THEN count ELSE 0 END) / total.total, 2) as soft_decline_rate,
            ROUND(100.0 * SUM(CASE WHEN decline_type = 'HARD' THEN count ELSE 0 END) / total.total, 2) as hard_decline_rate,
            ROUND(100.0 * SUM(CASE WHEN response_code IN ('57', '59') THEN count ELSE 0 END) / total.total, 2) as fraud_decline_rate,
            ROUND(100.0 * SUM(CASE WHEN response_code = '51' THEN count ELSE 0 END) / total.total, 2) as nsf_decline_rate,
            ROUND(100.0 * SUM(CASE WHEN response_code = '61' THEN count ELSE 0 END) / total.total, 2) as limit_decline_rate
        FROM decline_types, total_attempts total
        GROUP BY total.total
    """
    )

    result = await session.execute(
        query,
        {
            "issuer_id": str(issuer_id),
            "start_time": start_time,
            "end_time": end_time,
        },
    )
    row = result.fetchone()

    if not row:
        return {}

    return {
        "soft_decline_rate": Decimal(str(row.soft_decline_rate)) if row.soft_decline_rate else None,
        "hard_decline_rate": Decimal(str(row.hard_decline_rate)) if row.hard_decline_rate else None,
        "fraud_decline_rate": Decimal(str(row.fraud_decline_rate)) if row.fraud_decline_rate else None,
        "nsf_decline_rate": Decimal(str(row.nsf_decline_rate)) if row.nsf_decline_rate else None,
        "limit_decline_rate": Decimal(str(row.limit_decline_rate)) if row.limit_decline_rate else None,
    }


async def _compute_retry_metrics(
    session: AsyncSession,
    issuer_id: UUID,
    start_time: datetime,
    end_time: datetime,
) -> dict:
    """Compute retry behavior metrics."""
    query = text(
        """
        WITH transaction_outcomes AS (
            SELECT
                t.id as transaction_id,
                COUNT(a.id) as attempt_count,
                MAX(CASE WHEN a.attempt_number = 1 THEN r.approved END) as first_approved,
                MAX(CASE WHEN a.attempt_number = 1 THEN r.decline_type END) as first_decline_type,
                BOOL_OR(r.approved) as eventually_approved,
                MAX(CASE WHEN a.attempt_number > 1 THEN r.decline_type END) as retry_decline_type
            FROM transaction t
            JOIN authorization_attempt a ON a.transaction_id = t.id
            JOIN authorization_result r ON r.authorization_attempt_id = a.id
            WHERE a.issuer_id = :issuer_id
              AND a.created_at >= :start_time
              AND a.created_at < :end_time
            GROUP BY t.id
            HAVING COUNT(a.id) > 1
        )
        SELECT
            COUNT(*) as retried_transaction_count,
            ROUND(AVG(attempt_count - 1), 2) as avg_retries_per_transaction,
            ROUND(100.0 * SUM(CASE WHEN NOT first_approved AND eventually_approved THEN 1 ELSE 0 END) /
                  NULLIF(SUM(CASE WHEN NOT first_approved AND first_decline_type = 'SOFT' THEN 1 ELSE 0 END), 0), 2) as retry_success_rate,
            ROUND(100.0 * SUM(CASE WHEN first_decline_type = 'SOFT' AND retry_decline_type = 'HARD' THEN 1 ELSE 0 END) /
                  NULLIF(SUM(CASE WHEN NOT first_approved THEN 1 ELSE 0 END), 0), 2) as retry_penalty_rate
        FROM transaction_outcomes
    """
    )

    result = await session.execute(
        query,
        {
            "issuer_id": str(issuer_id),
            "start_time": start_time,
            "end_time": end_time,
        },
    )
    row = result.fetchone()

    if not row or row.retried_transaction_count == 0:
        return {
            "retried_transaction_count": 0,
            "avg_retries_per_transaction": None,
            "retry_success_rate": None,
            "retry_penalty_rate": None,
        }

    return {
        "retried_transaction_count": row.retried_transaction_count,
        "avg_retries_per_transaction": Decimal(str(row.avg_retries_per_transaction)) if row.avg_retries_per_transaction else None,
        "retry_success_rate": Decimal(str(row.retry_success_rate)) if row.retry_success_rate else None,
        "retry_penalty_rate": Decimal(str(row.retry_penalty_rate)) if row.retry_penalty_rate else None,
    }


async def _compute_latency_metrics(
    session: AsyncSession,
    issuer_id: UUID,
    start_time: datetime,
    end_time: datetime,
) -> dict:
    """Compute latency profile metrics."""
    query = text(
        """
        WITH latency_data AS (
            SELECT
                r.latency_ms,
                r.response_code
            FROM authorization_attempt a
            JOIN authorization_result r ON r.authorization_attempt_id = a.id
            WHERE a.issuer_id = :issuer_id
              AND a.created_at >= :start_time
              AND a.created_at < :end_time
              AND r.latency_ms IS NOT NULL
        ),
        total_attempts AS (
            SELECT COUNT(*) as total
            FROM authorization_attempt a
            WHERE a.issuer_id = :issuer_id
              AND a.created_at >= :start_time
              AND a.created_at < :end_time
        )
        SELECT
            ROUND(AVG(latency_ms))::INTEGER as avg_latency_ms,
            PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY latency_ms)::INTEGER as p50_latency_ms,
            PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY latency_ms)::INTEGER as p95_latency_ms,
            PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY latency_ms)::INTEGER as p99_latency_ms,
            ROUND(100.0 * SUM(CASE WHEN response_code = '68' THEN 1 ELSE 0 END) / total.total, 2) as timeout_rate,
            ROUND(100.0 * SUM(CASE WHEN response_code = '91' THEN 1 ELSE 0 END) / total.total, 2) as unavailable_rate
        FROM latency_data, total_attempts total
        GROUP BY total.total
    """
    )

    result = await session.execute(
        query,
        {
            "issuer_id": str(issuer_id),
            "start_time": start_time,
            "end_time": end_time,
        },
    )
    row = result.fetchone()

    if not row:
        return {}

    return {
        "avg_latency_ms": row.avg_latency_ms,
        "p50_latency_ms": row.p50_latency_ms,
        "p95_latency_ms": row.p95_latency_ms,
        "p99_latency_ms": row.p99_latency_ms,
        "timeout_rate": Decimal(str(row.timeout_rate)) if row.timeout_rate else None,
        "unavailable_rate": Decimal(str(row.unavailable_rate)) if row.unavailable_rate else None,
    }


def _compute_confidence_score(
    sample_size: int,
    days_of_data: int,
    approval_rate_variance: Optional[float],
) -> Optional[Decimal]:
    """
    Compute confidence score for profile (0-100).

    Based on:
    - Sample size (larger = higher confidence)
    - Days of data (more days = higher confidence)
    - Variance (lower variance = higher confidence)

    Args:
        sample_size: Number of authorization attempts
        days_of_data: Number of days of data
        approval_rate_variance: Variance in approval rate

    Returns:
        Confidence score 0-100, or None if insufficient data
    """
    if sample_size < 10:
        return Decimal("0")

    # Sample size component (0-50 points)
    # Full points at 1000+ samples, linear from 10 to 1000
    if sample_size >= 1000:
        sample_score = 50.0
    else:
        sample_score = 50.0 * (sample_size - 10) / (1000 - 10)

    # Days component (0-30 points)
    # Full points at 30+ days, linear from 1 to 30
    if days_of_data >= 30:
        days_score = 30.0
    else:
        days_score = 30.0 * days_of_data / 30

    # Variance component (0-20 points)
    # Lower variance = higher score
    # Variance of 0 (all same) = 20 points
    # Variance of 2500 (50% split) = 0 points
    if approval_rate_variance is None:
        variance_score = 10.0  # Neutral if unknown
    elif approval_rate_variance == 0:
        variance_score = 20.0
    elif approval_rate_variance >= 2500:
        variance_score = 0.0
    else:
        variance_score = 20.0 * (1 - approval_rate_variance / 2500)

    total_score = sample_score + days_score + variance_score
    return Decimal(str(round(total_score, 2)))


def _build_notes(
    sample_size: int,
    confidence_score: Optional[Decimal],
    amount_band_metrics: dict[str, AmountBandMetrics],
) -> Optional[str]:
    """Build notes about profile quality and warnings."""
    notes = []

    # Low volume warning
    if sample_size < 100:
        notes.append(
            f"LOW VOLUME: Only {sample_size} samples. Profile may be unstable."
        )

    # Low confidence warning
    if confidence_score and confidence_score < 50:
        notes.append(
            f"LOW CONFIDENCE: Score {confidence_score}/100. Use with caution."
        )

    # Amount band coverage warnings
    low_coverage_bands = [
        band
        for band, metrics in amount_band_metrics.items()
        if metrics.sample_size < 20
    ]
    if low_coverage_bands:
        notes.append(
            f"Limited data in amount bands: {', '.join(low_coverage_bands)}"
        )

    return " | ".join(notes) if notes else None
