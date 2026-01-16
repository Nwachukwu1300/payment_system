"""
Issuer segmentation logic.

Rule-based classification of issuers into behavior segments.
This is NOT machine learning - it's explicit, explainable domain logic.
"""

from decimal import Decimal
from typing import Optional

from learning.feature_computation import IssuerFeatures
from src.core.logging import get_logger

logger = get_logger(__name__)


def segment_issuer(features: IssuerFeatures) -> str:
    """
    Classify issuer into behavior segment based on features.

    Segments (in priority order):
    1. low_volume - Insufficient data for reliable classification
    2. retry_tolerant - Retries often succeed, low penalty rate
    3. retry_hostile - Retries rarely succeed, high penalty rate
    4. high_fraud_sensitivity - High fraud decline rate
    5. latency_sensitive - High timeout/unavailable rate or slow responses
    6. standard - Default segment

    Args:
        features: Computed issuer features

    Returns:
        Segment name
    """
    # Priority 1: Low volume (insufficient data)
    if features.sample_size < 100:
        logger.info(
            f"Issuer {features.issuer_id} classified as low_volume "
            f"(sample_size={features.sample_size})"
        )
        return "low_volume"

    # Priority 2: Retry tolerant
    # Criteria: retry_success_rate > 15% AND retry_penalty_rate < 10%
    if (
        features.retry_success_rate is not None
        and features.retry_penalty_rate is not None
        and features.retry_success_rate > Decimal("15")
        and features.retry_penalty_rate < Decimal("10")
    ):
        logger.info(
            f"Issuer {features.issuer_id} classified as retry_tolerant "
            f"(success_rate={features.retry_success_rate}%, penalty_rate={features.retry_penalty_rate}%)"
        )
        return "retry_tolerant"

    # Priority 3: Retry hostile
    # Criteria: retry_success_rate < 5% AND retry_penalty_rate > 20%
    if (
        features.retry_success_rate is not None
        and features.retry_penalty_rate is not None
        and features.retry_success_rate < Decimal("5")
        and features.retry_penalty_rate > Decimal("20")
    ):
        logger.info(
            f"Issuer {features.issuer_id} classified as retry_hostile "
            f"(success_rate={features.retry_success_rate}%, penalty_rate={features.retry_penalty_rate}%)"
        )
        return "retry_hostile"

    # Priority 4: High fraud sensitivity
    # Criteria: fraud_decline_rate > 12%
    if (
        features.fraud_decline_rate is not None
        and features.fraud_decline_rate > Decimal("12")
    ):
        logger.info(
            f"Issuer {features.issuer_id} classified as high_fraud_sensitivity "
            f"(fraud_rate={features.fraud_decline_rate}%)"
        )
        return "high_fraud_sensitivity"

    # Priority 5: Latency sensitive
    # Criteria: timeout_rate > 5% OR unavailable_rate > 3% OR p95_latency > 500ms
    if features.timeout_rate is not None and features.timeout_rate > Decimal("5"):
        logger.info(
            f"Issuer {features.issuer_id} classified as latency_sensitive "
            f"(timeout_rate={features.timeout_rate}%)"
        )
        return "latency_sensitive"

    if (
        features.unavailable_rate is not None
        and features.unavailable_rate > Decimal("3")
    ):
        logger.info(
            f"Issuer {features.issuer_id} classified as latency_sensitive "
            f"(unavailable_rate={features.unavailable_rate}%)"
        )
        return "latency_sensitive"

    if features.p95_latency_ms is not None and features.p95_latency_ms > 500:
        logger.info(
            f"Issuer {features.issuer_id} classified as latency_sensitive "
            f"(p95_latency={features.p95_latency_ms}ms)"
        )
        return "latency_sensitive"

    # Default: Standard
    logger.info(f"Issuer {features.issuer_id} classified as standard")
    return "standard"


def classify_risk_profile(features: IssuerFeatures) -> str:
    """
    Classify issuer risk appetite based on approval rate and decline patterns.

    Risk profiles:
    - conservative: Low approval rate, high fraud sensitivity (strict)
    - balanced: Moderate approval rate
    - permissive: High approval rate (lenient)
    - unknown: Insufficient data

    Args:
        features: Computed issuer features

    Returns:
        Risk profile classification
    """
    if features.approval_rate_overall is None:
        return "unknown"

    approval_rate = features.approval_rate_overall

    # Conservative: approval < 70% OR fraud_decline_rate > 10%
    if approval_rate < Decimal("70"):
        logger.debug(
            f"Issuer {features.issuer_id} risk profile: conservative "
            f"(approval_rate={approval_rate}%)"
        )
        return "conservative"

    if (
        features.fraud_decline_rate is not None
        and features.fraud_decline_rate > Decimal("10")
    ):
        logger.debug(
            f"Issuer {features.issuer_id} risk profile: conservative "
            f"(fraud_rate={features.fraud_decline_rate}%)"
        )
        return "conservative"

    # Permissive: approval > 85%
    if approval_rate > Decimal("85"):
        logger.debug(
            f"Issuer {features.issuer_id} risk profile: permissive "
            f"(approval_rate={approval_rate}%)"
        )
        return "permissive"

    # Balanced: 70% <= approval <= 85%
    logger.debug(
        f"Issuer {features.issuer_id} risk profile: balanced "
        f"(approval_rate={approval_rate}%)"
    )
    return "balanced"


def explain_segment(segment: str) -> str:
    """
    Get human-readable explanation of segment.

    Args:
        segment: Segment name

    Returns:
        Explanation text
    """
    explanations = {
        "low_volume": (
            "Issuer has insufficient transaction volume (<100 samples) for reliable "
            "behavioral classification. Profile may be unstable."
        ),
        "retry_tolerant": (
            "Issuer responds well to retries. Retry success rate >15% and penalty "
            "rate <10%. Retrying soft declines is effective."
        ),
        "retry_hostile": (
            "Issuer penalizes retries. Retry success rate <5% and penalty rate >20%. "
            "Retries often result in harder declines. Minimize retry attempts."
        ),
        "high_fraud_sensitivity": (
            "Issuer has high fraud/security decline rate (>12%). May have strict "
            "fraud controls or serve high-risk markets. 3DS likely beneficial."
        ),
        "latency_sensitive": (
            "Issuer has performance issues: timeouts >5%, unavailable >3%, or "
            "P95 latency >500ms. May benefit from alternative routing or longer timeouts."
        ),
        "standard": (
            "Issuer exhibits typical authorization behavior without extreme "
            "characteristics. Use standard retry and routing strategies."
        ),
    }
    return explanations.get(segment, "Unknown segment")


def explain_risk_profile(risk_profile: str) -> str:
    """
    Get human-readable explanation of risk profile.

    Args:
        risk_profile: Risk profile classification

    Returns:
        Explanation text
    """
    explanations = {
        "conservative": (
            "Issuer has strict authorization policies with low approval rate (<70%) "
            "or high fraud sensitivity (>10%). Expect more declines."
        ),
        "balanced": (
            "Issuer has moderate authorization policies with approval rate between "
            "70-85%. Typical risk appetite."
        ),
        "permissive": (
            "Issuer has lenient authorization policies with high approval rate (>85%). "
            "More tolerant of risk."
        ),
        "unknown": "Insufficient data to classify risk profile.",
    }
    return explanations.get(risk_profile, "Unknown risk profile")


def get_segment_recommendations(segment: str) -> list[str]:
    """
    Get operational recommendations for a segment.

    Args:
        segment: Segment name

    Returns:
        List of recommendation strings
    """
    recommendations = {
        "low_volume": [
            "Collect more transaction data before making routing decisions",
            "Use conservative retry policies until more data available",
            "Consider using network averages instead of issuer-specific metrics",
        ],
        "retry_tolerant": [
            "Implement aggressive retry policies for soft declines",
            "Consider immediate retry for timeout/unavailable responses",
            "Monitor retry success rate to detect behavior changes",
        ],
        "retry_hostile": [
            "Minimize retry attempts to avoid penalty declines",
            "Only retry timeout/unavailable responses, not soft declines",
            "Consider alternative issuers for retry candidates",
        ],
        "high_fraud_sensitivity": [
            "Recommend 3DS authentication for transactions",
            "Add fraud signals to authorization requests",
            "Consider step-up authentication for high-value transactions",
        ],
        "latency_sensitive": [
            "Use longer timeout thresholds for this issuer",
            "Consider backup routing during high-latency periods",
            "Monitor availability and route around outages",
        ],
        "standard": [
            "Use standard retry and routing policies",
            "Continue monitoring for behavior changes",
            "Periodically re-evaluate segment classification",
        ],
    }
    return recommendations.get(segment, [])
