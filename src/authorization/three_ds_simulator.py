"""
3D Secure (3DS) authentication simulation.

Simulates realistic 3DS flows including:
- Frictionless vs challenged authentication
- Authentication success/failure
- Customer abandonment
- Latency impact

This is a simplified simulation for demonstration purposes.
Real 3DS involves complex issuer integrations and risk assessment.
"""

import random
from dataclasses import dataclass
from decimal import Decimal
from typing import Optional

from db.models.enums import ThreeDSStatus
from src.core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class ThreeDSOutcome:
    """
    Outcome of a 3DS authentication flow.

    Attributes:
        status: 3DS status (frictionless, challenged, failed, abandoned)
        authenticated: True if customer successfully authenticated
        liability_shift: True if liability shifts to issuer
        latency_ms: Additional latency from 3DS flow
        abandonment: True if customer abandoned the flow
    """

    status: ThreeDSStatus
    authenticated: bool
    liability_shift: bool
    latency_ms: int
    abandonment: bool = False


class ThreeDSSimulator:
    """
    Simulates 3D Secure authentication flows.

    Models realistic 3DS behavior:
    - Transaction amount affects challenge rate
    - Frictionless has higher success, lower abandonment
    - Challenged has lower success, higher abandonment
    - Latency varies by flow type
    """

    def __init__(
        self,
        frictionless_base_rate: float = 0.70,  # 70% frictionless by default
        frictionless_success_rate: float = 0.95,  # 95% auth success
        challenged_success_rate: float = 0.85,  # 85% auth success
        frictionless_abandonment_rate: float = 0.05,  # 5% abandon
        challenged_abandonment_rate: float = 0.18,  # 18% abandon
    ):
        """
        Initialize 3DS simulator.

        Args:
            frictionless_base_rate: Base probability of frictionless flow
            frictionless_success_rate: Success probability for frictionless
            challenged_success_rate: Success probability for challenged
            frictionless_abandonment_rate: Abandonment rate for frictionless
            challenged_abandonment_rate: Abandonment rate for challenged
        """
        self.frictionless_base_rate = frictionless_base_rate
        self.frictionless_success_rate = frictionless_success_rate
        self.challenged_success_rate = challenged_success_rate
        self.frictionless_abandonment_rate = frictionless_abandonment_rate
        self.challenged_abandonment_rate = challenged_abandonment_rate

    def simulate(
        self,
        amount: Decimal,
        issuer_code: str,
        issuer_segment: Optional[str] = None,
    ) -> ThreeDSOutcome:
        """
        Simulate a 3DS authentication flow.

        Args:
            amount: Transaction amount
            issuer_code: Issuer identifier
            issuer_segment: Issuer behavior segment (affects challenge rate)

        Returns:
            ThreeDSOutcome
        """
        # Step 1: Determine frictionless vs challenged
        is_frictionless = self._determine_flow_type(amount, issuer_segment)

        if is_frictionless:
            return self._simulate_frictionless(amount, issuer_code)
        else:
            return self._simulate_challenged(amount, issuer_code)

    def _determine_flow_type(
        self, amount: Decimal, issuer_segment: Optional[str]
    ) -> bool:
        """
        Determine if flow should be frictionless or challenged.

        Rules:
        - Low-value (<$100): 80% frictionless
        - Medium-value ($100-$500): 60% frictionless
        - High-value (>$500): 40% frictionless
        - High fraud sensitivity issuers: -20% frictionless rate

        Args:
            amount: Transaction amount
            issuer_segment: Issuer behavior segment

        Returns:
            True if frictionless, False if challenged
        """
        # Base rate by transaction amount
        if amount < Decimal("100.00"):
            frictionless_rate = 0.80
        elif amount < Decimal("500.00"):
            frictionless_rate = 0.60
        else:
            frictionless_rate = 0.40

        # Adjust for issuer segment
        if issuer_segment == "high_fraud_sensitivity":
            frictionless_rate -= 0.20  # More challenges for fraud-sensitive issuers

        # Random determination
        return random.random() < frictionless_rate

    def _simulate_frictionless(
        self, amount: Decimal, issuer_code: str
    ) -> ThreeDSOutcome:
        """
        Simulate a frictionless 3DS flow.

        Frictionless characteristics:
        - No customer interaction required
        - Fast (100-200ms additional latency)
        - High success rate (95%)
        - Low abandonment (5%)

        Args:
            amount: Transaction amount
            issuer_code: Issuer identifier

        Returns:
            ThreeDSOutcome
        """
        # Check for abandonment (rare in frictionless)
        if random.random() < self.frictionless_abandonment_rate:
            logger.info(
                f"3DS frictionless flow abandoned for issuer {issuer_code}, "
                f"amount ${amount}"
            )
            return ThreeDSOutcome(
                status=ThreeDSStatus.ABANDONED,
                authenticated=False,
                liability_shift=False,
                latency_ms=random.randint(50, 150),  # Partial flow
                abandonment=True,
            )

        # Determine authentication success
        authenticated = random.random() < self.frictionless_success_rate

        if authenticated:
            latency_ms = random.randint(100, 200)
            logger.debug(
                f"3DS frictionless authentication succeeded for issuer {issuer_code}, "
                f"latency={latency_ms}ms"
            )
            return ThreeDSOutcome(
                status=ThreeDSStatus.FRICTIONLESS,
                authenticated=True,
                liability_shift=True,  # Liability shifts on success
                latency_ms=latency_ms,
                abandonment=False,
            )
        else:
            logger.info(
                f"3DS frictionless authentication failed for issuer {issuer_code}"
            )
            return ThreeDSOutcome(
                status=ThreeDSStatus.FAILED,
                authenticated=False,
                liability_shift=False,
                latency_ms=random.randint(100, 200),
                abandonment=False,
            )

    def _simulate_challenged(
        self, amount: Decimal, issuer_code: str
    ) -> ThreeDSOutcome:
        """
        Simulate a challenged 3DS flow.

        Challenged characteristics:
        - Requires customer interaction (OTP, biometric, etc.)
        - Slower (800-1500ms additional latency)
        - Lower success rate (85%)
        - Higher abandonment (18%)

        Args:
            amount: Transaction amount
            issuer_code: Issuer identifier

        Returns:
            ThreeDSOutcome
        """
        # Check for abandonment (common in challenged flows)
        if random.random() < self.challenged_abandonment_rate:
            logger.info(
                f"3DS challenged flow abandoned for issuer {issuer_code}, "
                f"amount ${amount}"
            )
            return ThreeDSOutcome(
                status=ThreeDSStatus.ABANDONED,
                authenticated=False,
                liability_shift=False,
                latency_ms=random.randint(300, 800),  # Partial challenge flow
                abandonment=True,
            )

        # Determine authentication success
        authenticated = random.random() < self.challenged_success_rate

        if authenticated:
            latency_ms = random.randint(800, 1500)
            logger.debug(
                f"3DS challenged authentication succeeded for issuer {issuer_code}, "
                f"latency={latency_ms}ms"
            )
            return ThreeDSOutcome(
                status=ThreeDSStatus.CHALLENGED,
                authenticated=True,
                liability_shift=True,  # Liability shifts on success
                latency_ms=latency_ms,
                abandonment=False,
            )
        else:
            logger.info(
                f"3DS challenged authentication failed for issuer {issuer_code}"
            )
            return ThreeDSOutcome(
                status=ThreeDSStatus.FAILED,
                authenticated=False,
                liability_shift=False,
                latency_ms=random.randint(800, 1500),
                abandonment=False,
            )

    def get_expected_approval_uplift(
        self, status: ThreeDSStatus, authenticated: bool
    ) -> float:
        """
        Get expected approval rate uplift from 3DS.

        3DS reduces fraud risk, so issuers are more willing to approve.

        Args:
            status: 3DS status
            authenticated: Whether authentication succeeded

        Returns:
            Approval probability multiplier (e.g., 1.10 = +10%)
        """
        if not authenticated:
            # Failed or abandoned 3DS doesn't help
            return 1.0

        if status == ThreeDSStatus.FRICTIONLESS:
            # Frictionless provides moderate uplift
            return 1.08  # +8%
        elif status == ThreeDSStatus.CHALLENGED:
            # Challenged provides higher uplift (stronger authentication)
            return 1.12  # +12%
        else:
            return 1.0

    def get_abandonment_impact(self, status: ThreeDSStatus) -> dict:
        """
        Get abandonment metrics for a 3DS status.

        Args:
            status: 3DS status

        Returns:
            Dict with abandonment metrics
        """
        if status == ThreeDSStatus.FRICTIONLESS:
            return {
                "abandonment_rate": self.frictionless_abandonment_rate,
                "avg_latency_ms": 150,
                "conversion_impact": -0.05,  # -5% conversion
            }
        elif status == ThreeDSStatus.CHALLENGED:
            return {
                "abandonment_rate": self.challenged_abandonment_rate,
                "avg_latency_ms": 1150,
                "conversion_impact": -0.18,  # -18% conversion
            }
        elif status == ThreeDSStatus.ABANDONED:
            return {
                "abandonment_rate": 1.0,
                "avg_latency_ms": 500,
                "conversion_impact": -1.0,  # -100% conversion (transaction failed)
            }
        else:
            return {
                "abandonment_rate": 0.0,
                "avg_latency_ms": 0,
                "conversion_impact": 0.0,
            }


# Global simulator instance (can be configured)
_default_simulator = ThreeDSSimulator()


def simulate_3ds(
    amount: Decimal,
    issuer_code: str,
    issuer_segment: Optional[str] = None,
) -> ThreeDSOutcome:
    """
    Simulate a 3DS authentication flow (convenience function).

    Args:
        amount: Transaction amount
        issuer_code: Issuer identifier
        issuer_segment: Issuer behavior segment

    Returns:
        ThreeDSOutcome
    """
    return _default_simulator.simulate(amount, issuer_code, issuer_segment)


def get_approval_uplift(
    status: ThreeDSStatus, authenticated: bool
) -> float:
    """
    Get expected approval uplift from 3DS (convenience function).

    Args:
        status: 3DS status
        authenticated: Whether authentication succeeded

    Returns:
        Approval probability multiplier
    """
    return _default_simulator.get_expected_approval_uplift(status, authenticated)
