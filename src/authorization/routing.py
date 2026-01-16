"""
Global acquirer routing logic.

This implements a naive baseline routing strategy:
- Primary acquirer for first attempt
- Fallback acquirer for retries
- Simple acquirer characteristics (success rate, latency)

This baseline exists to be beaten by intelligent routing optimization.
"""

import uuid
from dataclasses import dataclass
from typing import Dict, List, Optional

from src.core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class AcquirerCharacteristics:
    """
    Simple characteristics for an acquirer.

    In a real system, these would be learned from historical data.
    For the baseline, we use fixed values.
    """

    acquirer_id: uuid.UUID
    acquirer_code: str

    # Success rate modifiers by country
    # These represent how well this acquirer performs in different regions
    success_rate_by_country: Dict[str, float]

    # Average latency in milliseconds
    avg_latency_ms: int

    # Primary vs fallback
    is_primary: bool = True


class AcquirerRouter:
    """
    Routes authorization attempts to acquirers.

    Baseline Strategy:
    - Use primary acquirer for first attempt
    - Use fallback acquirer for retries
    - Log routing decision in routing_strategy field
    """

    def __init__(self, acquirer_profiles: List[AcquirerCharacteristics]):
        """
        Initialize router with acquirer profiles.

        Args:
            acquirer_profiles: List of acquirer characteristics
        """
        self.acquirer_profiles = {
            profile.acquirer_id: profile for profile in acquirer_profiles
        }

        # Identify primary and fallback acquirers
        self.primary_acquirer = None
        self.fallback_acquirers = []

        for profile in acquirer_profiles:
            if profile.is_primary:
                if self.primary_acquirer is None:
                    self.primary_acquirer = profile
                else:
                    logger.warning(
                        f"Multiple primary acquirers found, using {self.primary_acquirer.acquirer_code}"
                    )
            else:
                self.fallback_acquirers.append(profile)

        if not self.primary_acquirer and acquirer_profiles:
            # Default to first acquirer if none marked primary
            self.primary_acquirer = acquirer_profiles[0]
            logger.info(
                f"No primary acquirer configured, defaulting to {self.primary_acquirer.acquirer_code}"
            )

        logger.info(
            f"Acquirer router initialized: primary={self.primary_acquirer.acquirer_code if self.primary_acquirer else None}, "
            f"fallbacks={[a.acquirer_code for a in self.fallback_acquirers]}"
        )

    def select_acquirer(
        self, attempt_number: int, country: str, is_retry: bool
    ) -> tuple[uuid.UUID, str]:
        """
        Select acquirer for an authorization attempt.

        Baseline Strategy:
        - Attempt 1: Use primary acquirer
        - Attempt 2+: Use fallback acquirer (if available)

        Args:
            attempt_number: Attempt number (1 = first)
            country: Customer country code
            is_retry: Whether this is a retry

        Returns:
            Tuple of (acquirer_id, routing_strategy_description)
        """
        if attempt_number == 1:
            # First attempt: use primary
            acquirer = self.primary_acquirer
            routing_strategy = "primary"
        else:
            # Retry: use fallback if available
            if self.fallback_acquirers:
                # Simple fallback: use first fallback acquirer
                # More sophisticated would round-robin or choose based on success rate
                acquirer = self.fallback_acquirers[0]
                routing_strategy = f"fallback_attempt_{attempt_number}"
            else:
                # No fallback, retry with primary
                acquirer = self.primary_acquirer
                routing_strategy = f"primary_retry_{attempt_number}"

        logger.debug(
            f"Acquirer selected",
            extra={
                "acquirer_code": acquirer.acquirer_code,
                "attempt_number": attempt_number,
                "routing_strategy": routing_strategy,
                "country": country,
            },
        )

        return acquirer.acquirer_id, routing_strategy

    def get_acquirer_profile(
        self, acquirer_id: uuid.UUID
    ) -> Optional[AcquirerCharacteristics]:
        """Get acquirer characteristics by ID."""
        return self.acquirer_profiles.get(acquirer_id)


# Default acquirer characteristics for baseline
# These are fixed values that represent simple acquirer differences
# In reality, these would be learned from historical performance data

def create_default_acquirer_profiles(acquirer_list: List[tuple]) -> List[AcquirerCharacteristics]:
    """
    Create default acquirer profiles with baseline characteristics.

    Args:
        acquirer_list: List of (acquirer_id, acquirer_code, country) tuples

    Returns:
        List of AcquirerCharacteristics
    """
    profiles = []

    for i, (acquirer_id, acquirer_code, country) in enumerate(acquirer_list):
        # First acquirer is primary, others are fallbacks
        is_primary = (i == 0)

        # Simple baseline success rates by country
        # Primary acquirer has slightly better rates
        if is_primary:
            success_rate_by_country = {
                "US": 0.78,
                "GB": 0.76,
                "DE": 0.75,
                "FR": 0.74,
            }
            avg_latency = 150
        else:
            # Fallback acquirers have slightly different profiles
            success_rate_by_country = {
                "US": 0.76,
                "GB": 0.77,  # Better in UK
                "DE": 0.73,
                "FR": 0.75,
            }
            avg_latency = 180

        profile = AcquirerCharacteristics(
            acquirer_id=acquirer_id,
            acquirer_code=acquirer_code,
            success_rate_by_country=success_rate_by_country,
            avg_latency_ms=avg_latency,
            is_primary=is_primary,
        )
        profiles.append(profile)

    return profiles
