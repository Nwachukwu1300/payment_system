"""
Chargeback lifecycle simulator.

Simulates realistic chargeback flows including:
- Realistic delays (2-12 weeks from transaction to chargeback)
- Lifecycle progression through review and representment
- Win/loss outcomes with financial impact
- Fraud vs non-fraud reason code distribution

This is a simplified simulation for demonstration purposes.
Real chargeback flows involve complex network rules and merchant decisions.
"""

import random
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Optional
from uuid import UUID

from db.models.enums import ChargebackReasonCode, ChargebackStatus
from src.core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class ChargebackTimeline:
    """
    Timeline for a chargeback lifecycle.

    All delays are in days and represent realistic timeframes.
    """

    # Initial delay from transaction to chargeback
    days_to_initiation: int  # 14-84 days (2-12 weeks)

    # Review period
    days_in_review: int  # 7-28 days (1-4 weeks)

    # Representment period (if merchant contests)
    days_in_representment: Optional[int] = None  # 14-42 days (2-6 weeks)

    # Resolution period
    days_to_resolution: int = 7  # 7-28 days (1-4 weeks)

    @property
    def total_days_to_resolution(self) -> int:
        """Total days from transaction to final resolution."""
        total = self.days_to_initiation + self.days_in_review + self.days_to_resolution
        if self.days_in_representment:
            total += self.days_in_representment
        return total


@dataclass
class ChargebackOutcome:
    """
    Outcome of a chargeback simulation.

    Attributes:
        reason_code: Chargeback reason code
        is_fraud: True if fraud-related chargeback
        timeline: Timeline for lifecycle progression
        merchant_will_contest: True if merchant will submit representment
        merchant_wins: True if merchant wins representment (None if not contested)
        chargeback_amount: Amount disputed
        chargeback_fee: Fee charged to merchant
        final_amount_lost: Total financial impact on merchant
    """

    reason_code: ChargebackReasonCode
    is_fraud: bool
    timeline: ChargebackTimeline
    merchant_will_contest: bool
    merchant_wins: Optional[bool]
    chargeback_amount: Decimal
    chargeback_fee: Decimal
    final_amount_lost: Decimal


class ChargebackSimulator:
    """
    Simulates chargeback lifecycle and outcomes.

    Models realistic chargeback behavior:
    - Fraud chargebacks are ~30% of all chargebacks
    - Initiation delay: 2-12 weeks (weighted toward 4-8 weeks)
    - Merchant contests ~40% of chargebacks
    - Merchant win rate: ~30% when contested
    - Financial impact varies by outcome
    """

    def __init__(
        self,
        fraud_chargeback_rate: float = 0.30,  # 30% fraud, 70% non-fraud
        merchant_contestation_rate: float = 0.40,  # Contest 40%
        merchant_win_rate: float = 0.30,  # Win 30% when contested
        chargeback_fee: Decimal = Decimal("25.00"),  # Standard $25 fee
    ):
        """
        Initialize chargeback simulator.

        Args:
            fraud_chargeback_rate: Probability of fraud vs non-fraud chargeback
            merchant_contestation_rate: Probability merchant submits representment
            merchant_win_rate: Probability merchant wins when contested
            chargeback_fee: Fee charged to merchant per chargeback
        """
        self.fraud_chargeback_rate = fraud_chargeback_rate
        self.merchant_contestation_rate = merchant_contestation_rate
        self.merchant_win_rate = merchant_win_rate
        self.chargeback_fee = chargeback_fee

    def simulate(
        self,
        transaction_amount: Decimal,
        was_3ds_authenticated: bool = False,
        liability_shift_applied: bool = False,
    ) -> ChargebackOutcome:
        """
        Simulate a chargeback for a transaction.

        Args:
            transaction_amount: Original transaction amount
            was_3ds_authenticated: True if 3DS authentication succeeded
            liability_shift_applied: True if liability shifted to issuer

        Returns:
            ChargebackOutcome with timeline and financial impact
        """
        # Step 1: Determine if fraud or non-fraud
        is_fraud = random.random() < self.fraud_chargeback_rate

        # Step 2: Select reason code
        reason_code = self._select_reason_code(is_fraud)

        # Step 3: Generate timeline
        timeline = self._generate_timeline()

        # Step 4: Determine if merchant will contest
        # Merchants are more likely to contest non-fraud disputes
        contestation_rate = self.merchant_contestation_rate
        if not is_fraud:
            contestation_rate *= 1.5  # 60% for non-fraud vs 40% for fraud

        merchant_will_contest = random.random() < contestation_rate

        # Step 5: Determine outcome if contested
        merchant_wins = None
        if merchant_will_contest:
            # Add representment timeline
            timeline.days_in_representment = random.randint(14, 42)

            # Determine win/loss
            merchant_wins = random.random() < self.merchant_win_rate

        # Step 6: Calculate financial impact
        chargeback_amount = transaction_amount
        final_amount_lost = self._calculate_financial_impact(
            chargeback_amount=chargeback_amount,
            merchant_wins=merchant_wins,
            liability_shift_applied=liability_shift_applied,
        )

        logger.info(
            f"Simulated {reason_code.value} chargeback: "
            f"amount=${chargeback_amount}, "
            f"contested={merchant_will_contest}, "
            f"won={merchant_wins}, "
            f"loss=${final_amount_lost}"
        )

        return ChargebackOutcome(
            reason_code=reason_code,
            is_fraud=is_fraud,
            timeline=timeline,
            merchant_will_contest=merchant_will_contest,
            merchant_wins=merchant_wins,
            chargeback_amount=chargeback_amount,
            chargeback_fee=self.chargeback_fee,
            final_amount_lost=final_amount_lost,
        )

    def _select_reason_code(self, is_fraud: bool) -> ChargebackReasonCode:
        """
        Select a chargeback reason code.

        Args:
            is_fraud: True if fraud chargeback

        Returns:
            ChargebackReasonCode
        """
        if is_fraud:
            # Fraud reason codes
            fraud_codes = [
                ChargebackReasonCode.FRAUD_CARD_NOT_PRESENT,
                ChargebackReasonCode.FRAUD_CARD_STOLEN,
                ChargebackReasonCode.FRAUD_ACCOUNT_TAKEOVER,
            ]
            # Weighted: CNP fraud is most common (70%)
            weights = [0.70, 0.20, 0.10]
            return random.choices(fraud_codes, weights=weights)[0]
        else:
            # Non-fraud reason codes
            non_fraud_codes = [
                ChargebackReasonCode.NOT_AS_DESCRIBED,
                ChargebackReasonCode.NOT_RECEIVED,
                ChargebackReasonCode.DUPLICATE_PROCESSING,
                ChargebackReasonCode.CREDIT_NOT_PROCESSED,
                ChargebackReasonCode.CANCELLED_RECURRING,
                ChargebackReasonCode.PROCESSING_ERROR,
            ]
            # Weighted: not received and not as described most common
            weights = [0.30, 0.30, 0.15, 0.10, 0.10, 0.05]
            return random.choices(non_fraud_codes, weights=weights)[0]

    def _generate_timeline(self) -> ChargebackTimeline:
        """
        Generate realistic chargeback timeline.

        Chargebacks typically appear 4-8 weeks after transaction,
        with a long tail up to 12 weeks (or even 120 days in rare cases).

        Returns:
            ChargebackTimeline
        """
        # Days to initiation: weighted toward 4-8 weeks
        # Use triangular distribution: min=14, mode=42, max=84
        days_to_initiation = int(random.triangular(14, 84, 42))

        # Review period: 1-4 weeks
        days_in_review = random.randint(7, 28)

        # Resolution period: 1-4 weeks
        days_to_resolution = random.randint(7, 28)

        return ChargebackTimeline(
            days_to_initiation=days_to_initiation,
            days_in_review=days_in_review,
            days_to_resolution=days_to_resolution,
        )

    def _calculate_financial_impact(
        self,
        chargeback_amount: Decimal,
        merchant_wins: Optional[bool],
        liability_shift_applied: bool,
    ) -> Decimal:
        """
        Calculate final financial impact on merchant.

        Rules:
        - If liability shifted (3DS): Issuer bears fraud loss (merchant pays fee only)
        - If merchant wins representment: Recover chargeback amount, but still pay fee
        - If merchant loses or doesn't contest: Lose chargeback amount + fee

        Args:
            chargeback_amount: Amount disputed
            merchant_wins: True if won, False if lost, None if not contested
            liability_shift_applied: True if 3DS shifted liability

        Returns:
            Final amount lost by merchant
        """
        # If liability shifted to issuer (via 3DS)
        if liability_shift_applied:
            # Merchant only pays chargeback fee, not the amount
            logger.debug("Liability shift applied - merchant pays fee only")
            return self.chargeback_fee

        # If merchant contested and won
        if merchant_wins is True:
            # Merchant recovers amount but still pays fee
            return self.chargeback_fee

        # If merchant contested and lost, or didn't contest
        # Merchant loses chargeback amount + fee
        return chargeback_amount + self.chargeback_fee

    def calculate_expected_fraud_rate(
        self, total_chargebacks: int, fraud_chargebacks: int
    ) -> Decimal:
        """
        Calculate fraud rate from chargeback data.

        Note: This is a delayed signal. Fraud labels only appear
        when chargebacks are filed, which is 2-12 weeks after transaction.

        Args:
            total_chargebacks: Total number of chargebacks
            fraud_chargebacks: Number of fraud chargebacks

        Returns:
            Fraud rate (0.0 to 1.0)
        """
        if total_chargebacks == 0:
            return Decimal("0.00")

        return Decimal(fraud_chargebacks) / Decimal(total_chargebacks)

    def estimate_chargeback_cost(
        self,
        monthly_volume: Decimal,
        chargeback_rate: Decimal,
        fraud_rate: Decimal,
        avg_transaction_value: Decimal,
    ) -> dict:
        """
        Estimate monthly chargeback costs.

        Args:
            monthly_volume: Monthly transaction count
            chargeback_rate: Chargeback rate (e.g., 0.01 = 1%)
            fraud_rate: Fraud rate within chargebacks (e.g., 0.30 = 30%)
            avg_transaction_value: Average transaction value

        Returns:
            Dict with cost breakdown
        """
        monthly_chargebacks = monthly_volume * chargeback_rate
        fraud_chargebacks = monthly_chargebacks * fraud_rate
        non_fraud_chargebacks = monthly_chargebacks * (Decimal("1.0") - fraud_rate)

        # Assume merchant wins 30% of contested chargebacks
        # and contests 40% of all chargebacks
        contested = monthly_chargebacks * Decimal("0.40")
        won = contested * Decimal("0.30")
        lost = monthly_chargebacks - won

        # Cost calculation
        # - Lost chargebacks: amount + fee
        # - Won chargebacks: fee only
        chargeback_amount_loss = lost * avg_transaction_value
        chargeback_fee_cost = monthly_chargebacks * self.chargeback_fee

        total_cost = chargeback_amount_loss + chargeback_fee_cost

        return {
            "monthly_chargebacks": float(monthly_chargebacks),
            "fraud_chargebacks": float(fraud_chargebacks),
            "non_fraud_chargebacks": float(non_fraud_chargebacks),
            "contested_chargebacks": float(contested),
            "won_chargebacks": float(won),
            "lost_chargebacks": float(lost),
            "chargeback_amount_loss": float(chargeback_amount_loss),
            "chargeback_fee_cost": float(chargeback_fee_cost),
            "total_monthly_cost": float(total_cost),
        }


# Global simulator instance (can be configured)
_default_simulator = ChargebackSimulator()


def simulate_chargeback(
    transaction_amount: Decimal,
    was_3ds_authenticated: bool = False,
    liability_shift_applied: bool = False,
) -> ChargebackOutcome:
    """
    Simulate a chargeback (convenience function).

    Args:
        transaction_amount: Original transaction amount
        was_3ds_authenticated: True if 3DS authentication succeeded
        liability_shift_applied: True if liability shifted to issuer

    Returns:
        ChargebackOutcome
    """
    return _default_simulator.simulate(
        transaction_amount, was_3ds_authenticated, liability_shift_applied
    )


def apply_chargeback_timeline(
    base_datetime: datetime, timeline: ChargebackTimeline
) -> dict:
    """
    Apply chargeback timeline to generate actual timestamps.

    Args:
        base_datetime: Transaction timestamp
        timeline: Chargeback timeline with day offsets

    Returns:
        Dict with lifecycle timestamps
    """
    initiated_at = base_datetime + timedelta(days=timeline.days_to_initiation)
    review_started_at = initiated_at + timedelta(days=1)  # Next day

    if timeline.days_in_representment:
        # Merchant contested
        representment_submitted_at = review_started_at + timedelta(
            days=timeline.days_in_review
        )
        resolved_at = representment_submitted_at + timedelta(
            days=timeline.days_in_representment + timeline.days_to_resolution
        )
    else:
        # Merchant didn't contest
        representment_submitted_at = None
        resolved_at = review_started_at + timedelta(
            days=timeline.days_in_review + timeline.days_to_resolution
        )

    return {
        "initiated_at": initiated_at,
        "review_started_at": review_started_at,
        "representment_submitted_at": representment_submitted_at,
        "resolved_at": resolved_at,
    }
