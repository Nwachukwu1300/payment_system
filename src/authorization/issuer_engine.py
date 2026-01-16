"""
Issuer decision engine with realistic decline behavior.

Simulates how issuing banks make authorization decisions with context-aware logic:
- Amount-based fraud and NSF probability
- Time-of-day fraud probability
- Issuer-specific behavior profiles
- Realistic latency and timeout simulation
"""

import random
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Dict

from db.models.enums import DeclineType, ResponseCode, get_decline_type
from src.authorization.issuer_config import IssuerBehaviorProfile
from src.authorization.models import IssuerDecision, NetworkRequest
from src.core.logging import get_logger

logger = get_logger(__name__)


class IssuerDecisionEngine:
    """
    Simulates issuer authorization decisions with realistic behavior.

    Uses context (amount, time, issuer profile) to make intelligent decisions
    that mirror real-world payment processing.
    """

    def __init__(self, issuer_profiles: Dict[uuid.UUID, IssuerBehaviorProfile]):
        """
        Initialize the decision engine.

        Args:
            issuer_profiles: Map of issuer_id -> IssuerBehaviorProfile
        """
        self.issuer_profiles = issuer_profiles
        logger.info(
            f"Issuer decision engine initialized with {len(issuer_profiles)} issuer profiles"
        )

    def authorize(self, request: NetworkRequest) -> IssuerDecision:
        """
        Make an authorization decision with context-aware logic.

        Args:
            request: Network request containing transaction details

        Returns:
            IssuerDecision with approval/decline and response code
        """
        start_time = datetime.utcnow()
        issuer_id = request.issuer_id

        # Get issuer profile
        profile = self.issuer_profiles.get(issuer_id)
        if not profile:
            logger.warning(f"No profile for issuer {issuer_id}, using defaults")
            # Fallback to simple approval rate
            return self._simple_decision(request, 0.75)

        # Extract transaction context
        amount = request.acquirer.gateway.request.amount
        hour_of_day = datetime.utcnow().hour
        is_3ds = request.is_3ds_applied
        three_ds_authenticated = request.three_ds_authenticated

        # Check for timeout first (happens before decision)
        if self._should_timeout(profile):
            return self._create_timeout_decision(profile, start_time)

        # Check for issuer unavailable
        if self._should_be_unavailable(profile):
            return self._create_unavailable_decision(profile, start_time)

        # Make approval/decline decision (with 3DS consideration)
        approved = self._should_approve(
            profile, amount, hour_of_day, is_3ds, three_ds_authenticated
        )

        if approved:
            response_code = ResponseCode.APPROVED
            decline_type = DeclineType.APPROVAL
            decline_reason = None
        else:
            # Select decline code based on context (with 3DS consideration)
            response_code = self._select_decline_code(
                profile, amount, hour_of_day, is_3ds, three_ds_authenticated
            )
            decline_type = get_decline_type(response_code)
            decline_reason = self._get_decline_reason(response_code)

        # Simulate realistic latency
        latency_ms = self._simulate_latency(profile, approved)

        # Generate issuer reference
        issuer_reference = f"ISS-{uuid.uuid4().hex[:12].upper()}"

        decision = IssuerDecision(
            issuer_id=issuer_id,
            approved=approved,
            response_code=response_code,
            decline_type=decline_type,
            decline_reason=decline_reason,
            issuer_reference=issuer_reference,
            decided_at=datetime.utcnow(),
            latency_ms=latency_ms,
        )

        logger.info(
            f"Issuer decision made",
            extra={
                "issuer_id": str(issuer_id),
                "issuer_code": profile.issuer_code,
                "approved": approved,
                "response_code": response_code,
                "decline_type": decline_type,
                "latency_ms": latency_ms,
                "amount": str(amount),
                "hour": hour_of_day,
                "trace_id": str(request.acquirer.gateway.request.trace_id),
            },
        )

        return decision

    def _should_timeout(self, profile: IssuerBehaviorProfile) -> bool:
        """Check if request should timeout."""
        return random.random() < profile.timeout_probability

    def _should_be_unavailable(self, profile: IssuerBehaviorProfile) -> bool:
        """Check if issuer should be unavailable."""
        return random.random() < profile.unavailable_probability

    def _should_approve(
        self,
        profile: IssuerBehaviorProfile,
        amount: Decimal,
        hour: int,
        is_3ds: bool = False,
        three_ds_authenticated: bool = False,
    ) -> bool:
        """
        Determine if transaction should be approved.

        Approval rate is modified by context:
        - High amounts slightly decrease approval rate
        - Night time slightly decreases approval rate (fraud risk)
        - 3DS authentication increases approval rate (reduced fraud risk)
        """
        base_approval_rate = profile.approval_rate

        # Amount-based adjustment
        # Very high amounts (>$1000) reduce approval by up to 10%
        amount_float = float(amount)
        if amount_float > 1000:
            amount_penalty = min(0.10, (amount_float - 1000) / 10000)
            base_approval_rate -= amount_penalty
        elif amount_float > 500:
            amount_penalty = (amount_float - 500) / 10000
            base_approval_rate -= amount_penalty

        # Time-based adjustment
        # Night hours (22:00-06:00) reduce approval by up to 5%
        if hour >= 22 or hour < 6:
            # More fraud at night
            if profile.risk_profile == "conservative":
                base_approval_rate -= 0.05
            elif profile.risk_profile == "balanced":
                base_approval_rate -= 0.03
            # Permissive issuers don't care as much about time

        # 3DS adjustment
        # If 3DS authentication succeeded, issuer is more confident
        if is_3ds and three_ds_authenticated:
            # 3DS proves cardholder identity, reducing fraud risk
            # This gives a significant approval boost
            three_ds_uplift = 0.10  # +10% approval rate

            # Conservative issuers benefit more from 3DS
            if profile.risk_profile == "conservative":
                three_ds_uplift = 0.12  # +12%
            elif profile.risk_profile == "balanced":
                three_ds_uplift = 0.10  # +10%
            else:  # permissive
                three_ds_uplift = 0.08  # +8%

            base_approval_rate += three_ds_uplift
            # Cap at 1.0 (100%)
            base_approval_rate = min(1.0, base_approval_rate)

        # Make decision
        return random.random() < base_approval_rate

    def _select_decline_code(
        self,
        profile: IssuerBehaviorProfile,
        amount: Decimal,
        hour: int,
        is_3ds: bool = False,
        three_ds_authenticated: bool = False,
    ) -> ResponseCode:
        """
        Select appropriate decline code based on context.

        Context influences which decline reason is selected:
        - High amounts → More fraud declines, more NSF
        - Night time → More fraud declines
        - Issuer risk profile → Affects fraud sensitivity
        - 3DS authentication → Fewer fraud declines (identity verified)
        """
        amount_float = float(amount)

        # Calculate context-adjusted probabilities
        fraud_prob = profile.fraud_decline_rate
        nsf_prob = profile.insufficient_funds_rate
        limit_prob = profile.exceeds_limit_rate
        generic_prob = profile.generic_decline_rate

        # Amount adjustments
        if amount_float > 500:
            # High amounts increase fraud probability
            fraud_prob *= 1.5
            # High amounts increase NSF probability
            nsf_prob *= 1.3
        elif amount_float > 1000:
            # Very high amounts
            fraud_prob *= 2.0
            nsf_prob *= 1.5

        # Time adjustments (night = more fraud)
        if hour >= 22 or hour < 6:
            fraud_prob *= 1.4

        # Risk profile adjustments
        if profile.risk_profile == "conservative":
            # Conservative issuers decline more for fraud
            fraud_prob *= 1.3
        elif profile.risk_profile == "permissive":
            # Permissive issuers decline less for fraud
            fraud_prob *= 0.7

        # 3DS adjustments
        # If 3DS authenticated successfully, fraud risk is much lower
        if is_3ds and three_ds_authenticated:
            # Dramatically reduce fraud declines (identity is verified)
            fraud_prob *= 0.40  # 60% reduction in fraud declines
            # Velocity/limit declines also reduced (trust the customer)
            limit_prob *= 0.60  # 40% reduction

        # Normalize probabilities to sum to 1.0
        total = fraud_prob + nsf_prob + limit_prob + generic_prob
        fraud_prob /= total
        nsf_prob /= total
        limit_prob /= total
        generic_prob /= total

        # Select decline code based on probabilities
        rand = random.random()

        if rand < fraud_prob:
            # Fraud-related declines
            return random.choice(
                [
                    ResponseCode.FRAUD_SUSPECTED,
                    ResponseCode.STOLEN_CARD,
                    ResponseCode.LOST_CARD,
                ]
            )
        elif rand < fraud_prob + nsf_prob:
            # Insufficient funds
            return ResponseCode.INSUFFICIENT_FUNDS
        elif rand < fraud_prob + nsf_prob + limit_prob:
            # Limit exceeded
            return ResponseCode.EXCEEDS_LIMIT
        elif rand < fraud_prob + nsf_prob + limit_prob + generic_prob:
            # Generic decline
            return random.choice(
                [
                    ResponseCode.DO_NOT_HONOR,
                    ResponseCode.CONTACT_ISSUER,
                    ResponseCode.ISSUER_DECLINED,
                ]
            )
        else:
            # Fallback to other decline reasons
            return random.choice(
                [
                    ResponseCode.INVALID_CARD,
                    ResponseCode.EXPIRED_CARD,
                    ResponseCode.RESTRICTED_CARD,
                    ResponseCode.INVALID_AMOUNT,
                ]
            )

    def _simulate_latency(
        self, profile: IssuerBehaviorProfile, approved: bool
    ) -> int:
        """
        Simulate realistic response latency.

        Distribution:
        - 70% fast responses: avg_latency ± 50ms
        - 25% normal responses: avg_latency + 100-300ms
        - 4% slow responses: avg_latency + 500-1500ms
        - 1% very slow: avg_latency + 1500-2500ms

        Declines may be slightly faster (less processing needed).
        """
        base_latency = profile.avg_latency_ms

        # Declines are often slightly faster
        if not approved:
            base_latency = int(base_latency * 0.9)

        rand = random.random()

        if rand < 0.70:
            # Fast response: ±50ms
            latency = base_latency + random.randint(-50, 50)
        elif rand < 0.95:
            # Normal response: +100-300ms
            latency = base_latency + random.randint(100, 300)
        elif rand < 0.99:
            # Slow response: +500-1500ms
            latency = base_latency + random.randint(500, 1500)
        else:
            # Very slow response: +1500-2500ms
            latency = base_latency + random.randint(1500, 2500)

        # Ensure minimum latency
        return max(latency, 30)

    def _create_timeout_decision(
        self, profile: IssuerBehaviorProfile, start_time: datetime
    ) -> IssuerDecision:
        """Create a timeout decision."""
        # Timeouts take 3000ms by definition
        latency_ms = 3000

        return IssuerDecision(
            issuer_id=profile.issuer_id,
            approved=False,
            response_code=ResponseCode.TIMEOUT,
            decline_type=DeclineType.SOFT_DECLINE,
            decline_reason="Authorization request timed out",
            issuer_reference=f"ISS-TIMEOUT-{uuid.uuid4().hex[:8].upper()}",
            decided_at=datetime.utcnow(),
            latency_ms=latency_ms,
        )

    def _create_unavailable_decision(
        self, profile: IssuerBehaviorProfile, start_time: datetime
    ) -> IssuerDecision:
        """Create an issuer unavailable decision."""
        # Unavailable responses are typically fast (immediate rejection)
        latency_ms = random.randint(50, 150)

        return IssuerDecision(
            issuer_id=profile.issuer_id,
            approved=False,
            response_code=ResponseCode.ISSUER_UNAVAILABLE,
            decline_type=DeclineType.SOFT_DECLINE,
            decline_reason="Issuer system temporarily unavailable",
            issuer_reference=f"ISS-UNAVAIL-{uuid.uuid4().hex[:8].upper()}",
            decided_at=datetime.utcnow(),
            latency_ms=latency_ms,
        )

    def _simple_decision(
        self, request: NetworkRequest, approval_rate: float
    ) -> IssuerDecision:
        """Fallback to simple decision if no profile exists."""
        approved = random.random() < approval_rate

        if approved:
            response_code = ResponseCode.APPROVED
            decline_type = DeclineType.APPROVAL
            decline_reason = None
        else:
            response_code = ResponseCode.ISSUER_DECLINED
            decline_type = DeclineType.HARD_DECLINE
            decline_reason = "Issuer declined transaction"

        return IssuerDecision(
            issuer_id=request.issuer_id,
            approved=approved,
            response_code=response_code,
            decline_type=decline_type,
            decline_reason=decline_reason,
            issuer_reference=f"ISS-{uuid.uuid4().hex[:12].upper()}",
            decided_at=datetime.utcnow(),
            latency_ms=random.randint(50, 500),
        )

    def _get_decline_reason(self, response_code: ResponseCode) -> str:
        """Get human-readable decline reason for a response code."""
        reasons = {
            ResponseCode.INSUFFICIENT_FUNDS: "Insufficient funds in account",
            ResponseCode.EXCEEDS_LIMIT: "Transaction exceeds card limit",
            ResponseCode.CONTACT_ISSUER: "Cardholder should contact issuer",
            ResponseCode.ISSUER_UNAVAILABLE: "Issuer system temporarily unavailable",
            ResponseCode.TIMEOUT: "Authorization request timed out",
            ResponseCode.FRAUD_SUSPECTED: "Transaction flagged as potential fraud",
            ResponseCode.INVALID_CARD: "Invalid card number",
            ResponseCode.EXPIRED_CARD: "Card has expired",
            ResponseCode.DO_NOT_HONOR: "Issuer declined transaction",
            ResponseCode.STOLEN_CARD: "Card reported stolen",
            ResponseCode.LOST_CARD: "Card reported lost",
            ResponseCode.RESTRICTED_CARD: "Card is restricted",
            ResponseCode.INVALID_AMOUNT: "Invalid transaction amount",
            ResponseCode.INVALID_MERCHANT: "Invalid merchant",
            ResponseCode.SYSTEM_ERROR: "System error occurred",
            ResponseCode.NETWORK_ERROR: "Network routing error",
            ResponseCode.ISSUER_DECLINED: "Issuer declined for unspecified reason",
        }
        return reasons.get(response_code, "Declined by issuer")
