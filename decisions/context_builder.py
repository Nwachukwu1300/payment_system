"""
Decision context builder.

Builds DecisionContext from database entities and issuer profiles.
"""

from decimal import Decimal
from typing import Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from db.models.authorization import AuthorizationAttempt, AuthorizationResult
from db.models.issuer import Issuer
from db.models.issuer_profile import IssuerProfile
from db.models.transaction import Transaction
from decisions.models import DecisionContext
from learning.profile_learner import get_active_profile
from src.core.logging import get_logger

logger = get_logger(__name__)


class DecisionContextBuilder:
    """
    Builds DecisionContext from database entities.

    Fetches issuer profile and enriches context with learned metrics.
    """

    def __init__(self, session: AsyncSession):
        """
        Initialize builder.

        Args:
            session: Database session
        """
        self.session = session

    async def build_retry_context(
        self,
        transaction: Transaction,
        previous_attempt: AuthorizationAttempt,
        previous_result: AuthorizationResult,
        issuer: Issuer,
    ) -> DecisionContext:
        """
        Build context for retry decision.

        Args:
            transaction: Transaction being retried
            previous_attempt: Previous authorization attempt
            previous_result: Previous authorization result
            issuer: Issuer

        Returns:
            DecisionContext with issuer profile enrichment
        """
        # Get issuer profile
        profile = await get_active_profile(self.session, issuer.id)

        # Get approval rate for transaction amount
        approval_rate_for_amount = None
        if profile:
            approval_rate_for_amount = profile.approval_rate_for_amount(
                transaction.amount
            )

        context = DecisionContext(
            # Transaction details
            transaction_id=transaction.id,
            amount=transaction.amount,
            currency=transaction.currency,
            merchant_id=transaction.merchant_id,
            # Issuer details
            issuer_id=issuer.id,
            issuer_code=issuer.issuer_code,
            issuer_name=issuer.name,
            # Attempt details
            attempt_number=previous_attempt.attempt_number + 1,
            previous_response_code=previous_result.response_code,
            previous_decline_type=previous_result.decline_type.value
            if previous_result.decline_type
            else None,
            previous_latency_ms=previous_result.latency_ms,
            # Profile enrichment
            issuer_profile_id=profile.id if profile else None,
            behavior_segment=profile.behavior_segment if profile else None,
            retry_success_rate=profile.retry_success_rate if profile else None,
            retry_penalty_rate=profile.retry_penalty_rate if profile else None,
            approval_rate_overall=profile.approval_rate_overall
            if profile
            else None,
            approval_rate_for_amount=approval_rate_for_amount,
            timeout_rate=profile.timeout_rate if profile else None,
            unavailable_rate=profile.unavailable_rate if profile else None,
            p95_latency_ms=profile.p95_latency_ms if profile else None,
        )

        logger.debug(
            f"Built retry context for transaction {transaction.id}, "
            f"issuer {issuer.issuer_code}, "
            f"profile={'found' if profile else 'not found'}"
        )

        return context

    async def build_routing_context(
        self,
        transaction: Transaction,
        issuer: Issuer,
        available_acquirer_ids: list[UUID],
        current_acquirer_id: Optional[UUID] = None,
    ) -> DecisionContext:
        """
        Build context for routing decision.

        Args:
            transaction: Transaction to route
            issuer: Issuer
            available_acquirer_ids: List of available acquirer IDs
            current_acquirer_id: Current acquirer (if rerouting)

        Returns:
            DecisionContext with issuer profile enrichment
        """
        # Get issuer profile
        profile = await get_active_profile(self.session, issuer.id)

        context = DecisionContext(
            # Transaction details
            transaction_id=transaction.id,
            amount=transaction.amount,
            currency=transaction.currency,
            merchant_id=transaction.merchant_id,
            # Issuer details
            issuer_id=issuer.id,
            issuer_code=issuer.issuer_code,
            issuer_name=issuer.name,
            # Routing context
            available_acquirers=available_acquirer_ids,
            current_acquirer_id=current_acquirer_id,
            attempt_number=1,
            # Profile enrichment
            issuer_profile_id=profile.id if profile else None,
            behavior_segment=profile.behavior_segment if profile else None,
            p95_latency_ms=profile.p95_latency_ms if profile else None,
            timeout_rate=profile.timeout_rate if profile else None,
        )

        logger.debug(
            f"Built routing context for transaction {transaction.id}, "
            f"issuer {issuer.issuer_code}, "
            f"{len(available_acquirer_ids)} acquirers available"
        )

        return context

    async def build_3ds_context(
        self,
        transaction: Transaction,
        issuer: Issuer,
    ) -> DecisionContext:
        """
        Build context for 3DS decision.

        Args:
            transaction: Transaction
            issuer: Issuer

        Returns:
            DecisionContext with issuer profile enrichment
        """
        # Get issuer profile
        profile = await get_active_profile(self.session, issuer.id)

        # Get approval rate for transaction amount
        approval_rate_for_amount = None
        if profile:
            approval_rate_for_amount = profile.approval_rate_for_amount(
                transaction.amount
            )

        context = DecisionContext(
            # Transaction details
            transaction_id=transaction.id,
            amount=transaction.amount,
            currency=transaction.currency,
            merchant_id=transaction.merchant_id,
            # Issuer details
            issuer_id=issuer.id,
            issuer_code=issuer.issuer_code,
            issuer_name=issuer.name,
            attempt_number=1,
            # Profile enrichment
            issuer_profile_id=profile.id if profile else None,
            behavior_segment=profile.behavior_segment if profile else None,
            approval_rate_overall=profile.approval_rate_overall
            if profile
            else None,
            approval_rate_for_amount=approval_rate_for_amount,
        )

        logger.debug(
            f"Built 3DS context for transaction {transaction.id}, "
            f"issuer {issuer.issuer_code}"
        )

        return context
