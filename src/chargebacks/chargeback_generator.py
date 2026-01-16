"""
Chargeback generator.

Generates chargeback records for approved transactions with realistic delays.
This simulates real-world chargeback flows where disputes appear weeks after settlement.
"""

from datetime import datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from db.models.authorization import AuthorizationAttempt
from db.models.chargeback import Chargeback
from db.models.enums import ChargebackStatus, EventType
from db.models.payment_event import PaymentEvent
from db.models.transaction import Transaction
from src.chargebacks.chargeback_simulator import (
    ChargebackOutcome,
    apply_chargeback_timeline,
    simulate_chargeback,
)
from src.core.logging import get_logger

logger = get_logger(__name__)


class ChargebackGenerator:
    """
    Generates chargeback records for transactions.

    This service creates chargebacks with realistic delays and lifecycle progression.
    Used in simulations to generate delayed fraud signals.
    """

    def __init__(self, session: AsyncSession):
        """
        Initialize chargeback generator.

        Args:
            session: Database session
        """
        self.session = session

    async def generate_chargeback(
        self,
        transaction_id: UUID,
        authorization_attempt_id: Optional[UUID] = None,
        transaction_datetime: Optional[datetime] = None,
    ) -> Chargeback:
        """
        Generate a chargeback for a transaction.

        Args:
            transaction_id: Transaction that will be charged back
            authorization_attempt_id: Authorization attempt (if available)
            transaction_datetime: Transaction timestamp (for timeline calculation)

        Returns:
            Created Chargeback record
        """
        # Fetch transaction
        transaction = await self.session.get(Transaction, transaction_id)
        if not transaction:
            raise ValueError(f"Transaction {transaction_id} not found")

        # Fetch authorization attempt if provided
        authorization_attempt = None
        was_3ds_authenticated = False
        liability_shift_applied = False

        if authorization_attempt_id:
            authorization_attempt = await self.session.get(
                AuthorizationAttempt, authorization_attempt_id
            )
            if authorization_attempt:
                was_3ds_authenticated = authorization_attempt.three_ds_authenticated
                liability_shift_applied = authorization_attempt.liability_shift_applied

        # Simulate chargeback outcome
        outcome = simulate_chargeback(
            transaction_amount=transaction.amount,
            was_3ds_authenticated=was_3ds_authenticated,
            liability_shift_applied=liability_shift_applied,
        )

        # Generate timeline timestamps
        base_datetime = transaction_datetime or transaction.created_at
        timestamps = apply_chargeback_timeline(base_datetime, outcome.timeline)

        # Determine final status and merchant outcome
        if outcome.merchant_will_contest:
            if outcome.merchant_wins:
                status = ChargebackStatus.RESOLVED_MERCHANT_WIN
            else:
                status = ChargebackStatus.RESOLVED_MERCHANT_LOSS
        else:
            # Auto-loss if merchant doesn't contest
            status = ChargebackStatus.RESOLVED_MERCHANT_LOSS

        # Create chargeback record
        chargeback = Chargeback(
            transaction_id=transaction_id,
            authorization_attempt_id=authorization_attempt_id,
            reason_code=outcome.reason_code.value,
            status=status.value,
            is_fraud=outcome.is_fraud,
            chargeback_amount=outcome.chargeback_amount,
            chargeback_fee=outcome.chargeback_fee,
            initiated_at=timestamps["initiated_at"],
            review_started_at=timestamps["review_started_at"],
            representment_submitted_at=timestamps["representment_submitted_at"],
            resolved_at=timestamps["resolved_at"],
            merchant_won=outcome.merchant_wins,
            final_amount_lost=outcome.final_amount_lost,
            network_case_id=f"CB-{transaction_id.hex[:12].upper()}",
        )

        self.session.add(chargeback)

        # Emit events
        await self._emit_chargeback_events(
            chargeback=chargeback,
            transaction=transaction,
            outcome=outcome,
        )

        await self.session.flush()

        logger.info(
            f"Generated chargeback {chargeback.id} for transaction {transaction_id}: "
            f"{outcome.reason_code.value}, loss=${outcome.final_amount_lost}"
        )

        return chargeback

    async def _emit_chargeback_events(
        self,
        chargeback: Chargeback,
        transaction: Transaction,
        outcome: ChargebackOutcome,
    ) -> None:
        """
        Emit payment events for chargeback lifecycle.

        Args:
            chargeback: Chargeback record
            transaction: Original transaction
            outcome: Chargeback simulation outcome
        """
        # Event 1: Chargeback initiated
        initiated_event = PaymentEvent(
            event_type=EventType.CHARGEBACK_INITIATED.value,
            transaction_id=transaction.id,
            authorization_attempt_id=chargeback.authorization_attempt_id,
            event_timestamp=chargeback.initiated_at,
            event_data={
                "chargeback_id": str(chargeback.id),
                "reason_code": chargeback.reason_code,
                "is_fraud": chargeback.is_fraud,
                "chargeback_amount": str(chargeback.chargeback_amount),
                "days_since_transaction": chargeback.days_since_transaction,
            },
        )
        self.session.add(initiated_event)

        # Event 2: Representment (if merchant contested)
        if chargeback.representment_submitted_at:
            representment_event = PaymentEvent(
                event_type=EventType.CHARGEBACK_REPRESENTMENT.value,
                transaction_id=transaction.id,
                authorization_attempt_id=chargeback.authorization_attempt_id,
                event_timestamp=chargeback.representment_submitted_at,
                event_data={
                    "chargeback_id": str(chargeback.id),
                    "merchant_contested": True,
                },
            )
            self.session.add(representment_event)

        # Event 3: Chargeback resolved
        if chargeback.resolved_at:
            resolved_event = PaymentEvent(
                event_type=EventType.CHARGEBACK_RESOLVED.value,
                transaction_id=transaction.id,
                authorization_attempt_id=chargeback.authorization_attempt_id,
                event_timestamp=chargeback.resolved_at,
                event_data={
                    "chargeback_id": str(chargeback.id),
                    "status": chargeback.status,
                    "merchant_won": chargeback.merchant_won,
                    "final_amount_lost": str(chargeback.final_amount_lost),
                    "days_to_resolution": chargeback.days_to_resolution,
                },
            )
            self.session.add(resolved_event)

    async def batch_generate_chargebacks(
        self,
        transaction_ids: list[UUID],
        chargeback_rate: float = 0.01,  # 1% of transactions
    ) -> list[Chargeback]:
        """
        Generate chargebacks for a batch of transactions.

        Simulates realistic chargeback rates by randomly selecting
        which transactions will result in chargebacks.

        Args:
            transaction_ids: List of transaction IDs
            chargeback_rate: Probability each transaction gets charged back

        Returns:
            List of created chargebacks
        """
        import random

        chargebacks = []

        for transaction_id in transaction_ids:
            # Randomly determine if this transaction gets charged back
            if random.random() < chargeback_rate:
                try:
                    chargeback = await self.generate_chargeback(transaction_id)
                    chargebacks.append(chargeback)
                except Exception as e:
                    logger.error(
                        f"Failed to generate chargeback for {transaction_id}: {e}"
                    )

        logger.info(
            f"Generated {len(chargebacks)} chargebacks from "
            f"{len(transaction_ids)} transactions "
            f"({len(chargebacks) / len(transaction_ids) * 100:.2f}%)"
        )

        return chargebacks

    async def get_fraud_label(
        self, transaction_id: UUID, as_of_date: Optional[datetime] = None
    ) -> Optional[bool]:
        """
        Get fraud label for a transaction based on chargebacks.

        Fraud labels are derived from fraud chargebacks only.
        Returns None if:
        - No chargebacks exist yet (label not available)
        - Only non-fraud chargebacks exist (not fraud)
        - as_of_date is before chargeback initiation (label not yet available)

        This demonstrates the delayed nature of fraud labels.

        Args:
            transaction_id: Transaction to check
            as_of_date: Check fraud label as of this date (None = current time)

        Returns:
            True if fraud, False if not fraud, None if label not available
        """
        from sqlalchemy import select

        # Query chargebacks for this transaction
        stmt = (
            select(Chargeback)
            .where(Chargeback.transaction_id == transaction_id)
            .order_by(Chargeback.initiated_at)
        )

        result = await self.session.execute(stmt)
        chargebacks = result.scalars().all()

        if not chargebacks:
            # No chargebacks = no fraud label
            return None

        # Filter by as_of_date if provided
        if as_of_date:
            chargebacks = [
                cb for cb in chargebacks if cb.initiated_at <= as_of_date
            ]

        if not chargebacks:
            # Chargebacks exist, but not yet as of this date
            return None

        # Check if any fraud chargebacks exist
        fraud_chargebacks = [cb for cb in chargebacks if cb.is_fraud]

        if fraud_chargebacks:
            # At least one fraud chargeback = fraud label
            return True
        else:
            # Only non-fraud chargebacks = not fraud
            return False

    async def get_fraud_label_delay_stats(self) -> dict:
        """
        Calculate statistics about fraud label delays.

        Shows how long it takes for fraud labels to become available.

        Returns:
            Dict with delay statistics
        """
        from sqlalchemy import func, select

        # Query all fraud chargebacks with transaction timestamps
        stmt = (
            select(
                func.count(Chargeback.id).label("count"),
                func.avg(
                    func.extract(
                        "epoch",
                        Chargeback.initiated_at - Transaction.created_at,
                    )
                    / 86400
                ).label("avg_days"),
                func.min(
                    func.extract(
                        "epoch",
                        Chargeback.initiated_at - Transaction.created_at,
                    )
                    / 86400
                ).label("min_days"),
                func.max(
                    func.extract(
                        "epoch",
                        Chargeback.initiated_at - Transaction.created_at,
                    )
                    / 86400
                ).label("max_days"),
            )
            .select_from(Chargeback)
            .join(Transaction, Chargeback.transaction_id == Transaction.id)
            .where(Chargeback.is_fraud == True)
        )

        result = await self.session.execute(stmt)
        row = result.first()

        if not row or row.count == 0:
            return {
                "fraud_chargebacks": 0,
                "avg_delay_days": None,
                "min_delay_days": None,
                "max_delay_days": None,
            }

        return {
            "fraud_chargebacks": row.count,
            "avg_delay_days": float(row.avg_days) if row.avg_days else None,
            "min_delay_days": float(row.min_days) if row.min_days else None,
            "max_delay_days": float(row.max_days) if row.max_days else None,
        }
