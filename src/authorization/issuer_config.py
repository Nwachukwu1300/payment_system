"""
Issuer behavior configuration.

Defines how different issuers behave in terms of:
- Approval rates
- Decline reason distributions
- Fraud detection sensitivity
- Response latency
- Timeout probability
"""

import uuid
from dataclasses import dataclass
from typing import Literal

RiskProfile = Literal["conservative", "balanced", "permissive"]


@dataclass
class IssuerBehaviorProfile:
    """
    Configuration for issuer-specific authorization behavior.

    This captures how different issuers make decisions and respond to transactions.
    """

    # Issuer identification
    issuer_id: uuid.UUID
    issuer_code: str

    # Overall approval rate (0.0 to 1.0)
    approval_rate: float

    # Decline reason probabilities (as fraction of total declines)
    fraud_decline_rate: float  # Probability decline is due to fraud
    insufficient_funds_rate: float  # Probability decline is NSF
    exceeds_limit_rate: float  # Probability decline is limit exceeded
    generic_decline_rate: float  # Probability of generic "do not honor"

    # Risk profile affects how context modifies base rates
    risk_profile: RiskProfile

    # Latency characteristics
    avg_latency_ms: int  # Average response time
    timeout_probability: float  # Probability of timeout (0.0 to 1.0)

    # System reliability
    unavailable_probability: float  # Probability issuer is temporarily unavailable

    def __post_init__(self):
        """Validate configuration."""
        # Ensure decline probabilities sum to <= 1.0
        total_decline_prob = (
            self.fraud_decline_rate
            + self.insufficient_funds_rate
            + self.exceeds_limit_rate
            + self.generic_decline_rate
        )
        if total_decline_prob > 1.0:
            raise ValueError(
                f"Decline probabilities sum to {total_decline_prob}, must be <= 1.0"
            )

        # Ensure rates are valid
        if not 0 <= self.approval_rate <= 1:
            raise ValueError(f"Approval rate must be 0-1, got {self.approval_rate}")

        if not 0 <= self.timeout_probability <= 1:
            raise ValueError(
                f"Timeout probability must be 0-1, got {self.timeout_probability}"
            )


# Predefined issuer behavior profiles
# These represent different types of issuers with realistic characteristics

CONSERVATIVE_PROFILE = {
    "risk_profile": "conservative",
    "fraud_decline_rate": 0.15,  # 15% of declines are fraud-related
    "insufficient_funds_rate": 0.30,
    "exceeds_limit_rate": 0.15,
    "generic_decline_rate": 0.05,
    "avg_latency_ms": 180,
    "timeout_probability": 0.008,  # 0.8% timeout rate
    "unavailable_probability": 0.003,  # 0.3% unavailable
}

BALANCED_PROFILE = {
    "risk_profile": "balanced",
    "fraud_decline_rate": 0.10,  # 10% of declines are fraud-related
    "insufficient_funds_rate": 0.40,
    "exceeds_limit_rate": 0.12,
    "generic_decline_rate": 0.08,
    "avg_latency_ms": 150,
    "timeout_probability": 0.005,  # 0.5% timeout rate
    "unavailable_probability": 0.002,  # 0.2% unavailable
}

PERMISSIVE_PROFILE = {
    "risk_profile": "permissive",
    "fraud_decline_rate": 0.05,  # 5% of declines are fraud-related
    "insufficient_funds_rate": 0.45,
    "exceeds_limit_rate": 0.10,
    "generic_decline_rate": 0.10,
    "avg_latency_ms": 140,
    "timeout_probability": 0.003,  # 0.3% timeout rate
    "unavailable_probability": 0.001,  # 0.1% unavailable
}

LEGACY_PROFILE = {
    "risk_profile": "balanced",
    "fraud_decline_rate": 0.12,
    "insufficient_funds_rate": 0.38,
    "exceeds_limit_rate": 0.13,
    "generic_decline_rate": 0.07,
    "avg_latency_ms": 350,  # Slower legacy systems
    "timeout_probability": 0.015,  # 1.5% timeout rate (higher for legacy)
    "unavailable_probability": 0.005,  # 0.5% unavailable
}

INTERNATIONAL_PROFILE = {
    "risk_profile": "balanced",
    "fraud_decline_rate": 0.11,
    "insufficient_funds_rate": 0.35,
    "exceeds_limit_rate": 0.14,
    "generic_decline_rate": 0.10,
    "avg_latency_ms": 450,  # Higher latency for international
    "timeout_probability": 0.012,  # 1.2% timeout rate
    "unavailable_probability": 0.004,  # 0.4% unavailable
}


def create_issuer_profile(
    issuer_id: uuid.UUID,
    issuer_code: str,
    approval_rate: float,
    profile_template: dict,
) -> IssuerBehaviorProfile:
    """
    Create an issuer behavior profile from a template.

    Args:
        issuer_id: Issuer UUID
        issuer_code: Issuer code (e.g., "CHASE_US")
        approval_rate: Overall approval rate (0.0 to 1.0)
        profile_template: Template dict (CONSERVATIVE_PROFILE, etc.)

    Returns:
        Configured IssuerBehaviorProfile
    """
    return IssuerBehaviorProfile(
        issuer_id=issuer_id,
        issuer_code=issuer_code,
        approval_rate=approval_rate,
        **profile_template,
    )
