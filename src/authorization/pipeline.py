"""
Authorization pipeline.

Implements the complete payment authorization flow:
merchant → gateway → acquirer → network → issuer → response

Each layer adds metadata and emits events.

Stage 4: Enhanced with retry and routing support.
"""

import asyncio
import uuid
from datetime import datetime
from typing import Dict, List, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import (
    Acquirer,
    AuthorizationAttempt,
    AuthorizationResult,
    CardNetwork,
    EventType,
    Issuer,
    Merchant,
    NetworkCode,
    PaymentEvent,
    RetryReason,
    ThreeDSStatus,
    Transaction,
)
from decisions.context_builder import DecisionContextBuilder
from decisions.strategy import IssuerAwareStrategy
from src.authorization.issuer_engine import IssuerDecisionEngine
from src.authorization.models import (
    AcquirerRequest,
    AuthorizationRequest,
    AuthorizationResponse,
    GatewayRequest,
    IssuerDecision,
    NetworkRequest,
)
from src.authorization.retry import RetryPolicy
from src.authorization.routing import AcquirerRouter
from src.authorization.three_ds_simulator import simulate_3ds, ThreeDSOutcome
from src.core.logging import get_logger, set_transaction_id

logger = get_logger(__name__)


class AuthorizationPipeline:
    """
    Complete authorization pipeline.

    Processes authorization requests through all layers:
    1. Gateway - validates and enriches request
    2. Acquirer - routes to appropriate network
    3. Network - routes to issuer
    4. Issuer - makes authorization decision
    5. Response - flows back through stack

    Persists all data and emits events at each stage.
    """

    def __init__(
        self,
        issuer_engine: IssuerDecisionEngine,
        db_session: AsyncSession,
        retry_policy: Optional[RetryPolicy] = None,
        acquirer_router: Optional[AcquirerRouter] = None,
        decision_strategy: Optional[IssuerAwareStrategy] = None,
    ):
        """
        Initialize the pipeline.

        Args:
            issuer_engine: Issuer decision engine for authorization decisions
            db_session: Database session for persistence
            retry_policy: Optional retry policy (if None, no retries)
            acquirer_router: Optional acquirer router (if None, uses first acquirer)
            decision_strategy: Optional decision strategy for 3DS/routing decisions
        """
        self.issuer_engine = issuer_engine
        self.db_session = db_session
        self.retry_policy = retry_policy or RetryPolicy()  # Default policy
        self.acquirer_router = acquirer_router  # Can be None
        self.decision_strategy = decision_strategy or IssuerAwareStrategy()
        logger.info(
            "Authorization pipeline initialized",
            extra={
                "retry_enabled": retry_policy is not None,
                "routing_enabled": acquirer_router is not None,
                "decision_strategy": type(self.decision_strategy).__name__,
            },
        )

    async def authorize(
        self, request: AuthorizationRequest
    ) -> AuthorizationResponse:
        """
        Process an authorization request through the complete pipeline.

        Stage 4: Enhanced with retry loop support.

        Args:
            request: Authorization request from merchant

        Returns:
            Authorization response with decision and references

        This is the main entry point for authorization.
        """
        # Set transaction ID in logging context
        set_transaction_id(str(request.transaction_id))

        logger.info(
            f"Authorization started",
            extra={
                "transaction_id": str(request.transaction_id),
                "trace_id": str(request.trace_id),
                "amount": str(request.amount),
                "currency": request.currency,
            },
        )

        start_time = datetime.utcnow()

        try:
            # 1. Create transaction record
            transaction = await self._create_transaction(request)
            await self._emit_event(
                transaction_id=transaction.id,
                event_type=EventType.TRANSACTION_CREATED,
                event_data={
                    "merchant_id": str(request.merchant_id),
                    "amount": str(request.amount),
                    "currency": request.currency,
                },
            )

            # 2. Gateway processing (once per transaction)
            gateway_req = await self._process_gateway(request)

            # Retry loop variables
            attempt_number = 1
            previous_attempt_id: Optional[uuid.UUID] = None
            final_response: Optional[AuthorizationResponse] = None

            # 3. Retry loop (up to max_attempts)
            while attempt_number <= self.retry_policy.max_attempts:
                logger.info(
                    f"Processing attempt {attempt_number}",
                    extra={
                        "transaction_id": str(request.transaction_id),
                        "attempt_number": attempt_number,
                        "is_retry": attempt_number > 1,
                    },
                )

                # 3a. Acquirer routing (may change on retry)
                acquirer_req = await self._process_acquirer_with_routing(
                    gateway_req, attempt_number, request.customer_country
                )

                # 3b. Network routing
                network_req = await self._process_network(acquirer_req)

                # 3b.1. 3DS Decision Point (NEW in Stage 5)
                # Decide whether to apply 3DS authentication
                three_ds_outcome = await self._process_3ds_decision(
                    transaction, network_req, attempt_number
                )

                # Update network request with 3DS information
                if three_ds_outcome:
                    network_req.is_3ds_applied = True
                    network_req.three_ds_authenticated = three_ds_outcome.authenticated
                    network_req.three_ds_status = three_ds_outcome.status.value

                # 3c. Create authorization attempt record
                attempt = await self._create_authorization_attempt(
                    network_req=network_req,
                    attempt_number=attempt_number,
                    is_retry=(attempt_number > 1),
                    retry_reason=None,  # Set on previous iteration
                    previous_attempt_id=previous_attempt_id,
                    routing_strategy=acquirer_req.routing_strategy,
                    three_ds_outcome=three_ds_outcome,
                )
                await self._emit_event(
                    transaction_id=transaction.id,
                    authorization_attempt_id=attempt.id,
                    event_type=EventType.ATTEMPT_STARTED,
                    event_data={
                        "attempt_number": attempt.attempt_number,
                        "is_retry": attempt.is_retry,
                        "issuer_id": str(attempt.issuer_id),
                        "network_id": str(attempt.network_id),
                        "acquirer_id": str(attempt.acquirer_id),
                        "routing_strategy": attempt.routing_strategy,
                        "is_3ds_applied": attempt.is_3ds_applied,
                        "three_ds_status": attempt.three_ds_status,
                    },
                )

                # 3c.1. Check for 3DS abandonment
                if three_ds_outcome and three_ds_outcome.abandonment:
                    # Customer abandoned 3DS flow - fail transaction immediately
                    from db.models.enums import ResponseCode, DeclineType

                    logger.warning(
                        f"Transaction {transaction.id} failed due to 3DS abandonment"
                    )

                    # Create a declined result for abandoned 3DS
                    decision = IssuerDecision(
                        issuer_id=attempt.issuer_id,
                        approved=False,
                        response_code=ResponseCode.DO_NOT_HONOR,
                        decline_type=DeclineType.HARD_DECLINE,
                        decline_reason="Customer abandoned 3DS authentication",
                        issuer_reference=f"ABANDONED-{uuid.uuid4().hex[:12].upper()}",
                        decided_at=datetime.utcnow(),
                        latency_ms=three_ds_outcome.latency_ms,
                    )

                    # Create result and break out of retry loop
                    result = await self._create_authorization_result(attempt, decision)
                    await self._emit_event(
                        transaction_id=transaction.id,
                        authorization_attempt_id=attempt.id,
                        event_type=EventType.RESULT_RECEIVED,
                        event_data={
                            "approved": False,
                            "response_code": decision.response_code,
                            "decline_type": decision.decline_type,
                            "decline_reason": "3DS_ABANDONED",
                        },
                    )

                    # Return failed response
                    return AuthorizationResponse(
                        transaction_id=transaction.id,
                        approved=False,
                        response_code=decision.response_code,
                        decline_type=decision.decline_type,
                        decline_reason="Customer abandoned 3DS authentication",
                        authorization_reference=decision.issuer_reference,
                        completed_at=datetime.utcnow(),
                        attempts=1,
                        total_latency_ms=decision.latency_ms,
                    )

                # 3d. Issuer decision
                decision = self.issuer_engine.authorize(network_req)

                # 3e. Create authorization result
                result = await self._create_authorization_result(attempt, decision)
                await self._emit_event(
                    transaction_id=transaction.id,
                    authorization_attempt_id=attempt.id,
                    event_type=EventType.RESULT_RECEIVED,
                    event_data={
                        "approved": decision.approved,
                        "response_code": decision.response_code,
                        "decline_type": decision.decline_type,
                        "latency_ms": decision.latency_ms,
                    },
                )

                await self._emit_event(
                    transaction_id=transaction.id,
                    authorization_attempt_id=attempt.id,
                    event_type=EventType.ATTEMPT_COMPLETED,
                    event_data={
                        "approved": decision.approved,
                        "response_code": decision.response_code,
                    },
                )

                # 3f. Check if approved or should retry
                if decision.approved:
                    # Success! Build response and exit loop
                    total_latency = int(
                        (datetime.utcnow() - start_time).total_seconds() * 1000
                    )
                    final_response = self._build_response(
                        request, network_req, decision, total_latency
                    )
                    logger.info(
                        f"Authorization approved on attempt {attempt_number}",
                        extra={
                            "transaction_id": str(request.transaction_id),
                            "attempt_number": attempt_number,
                        },
                    )
                    break
                else:
                    # Declined - check if we should retry
                    should_retry, retry_reason = self.retry_policy.should_retry(
                        decision.response_code, attempt_number
                    )

                    if should_retry:
                        # Schedule retry
                        retry_delay_ms = self.retry_policy.get_retry_delay(
                            attempt_number
                        )

                        logger.info(
                            f"Scheduling retry",
                            extra={
                                "transaction_id": str(request.transaction_id),
                                "attempt_number": attempt_number,
                                "retry_reason": retry_reason.value if retry_reason else None,
                                "retry_delay_ms": retry_delay_ms,
                                "next_attempt": attempt_number + 1,
                            },
                        )

                        await self._emit_event(
                            transaction_id=transaction.id,
                            authorization_attempt_id=attempt.id,
                            event_type=EventType.RETRY_SCHEDULED,
                            event_data={
                                "retry_reason": retry_reason.value if retry_reason else None,
                                "retry_delay_ms": retry_delay_ms,
                                "next_attempt_number": attempt_number + 1,
                            },
                        )

                        # Update retry reason on current attempt
                        attempt.retry_reason = retry_reason
                        await self.db_session.flush()

                        # Simulate retry delay
                        await asyncio.sleep(retry_delay_ms / 1000.0)

                        # Prepare for next iteration
                        previous_attempt_id = attempt.id
                        attempt_number += 1
                    else:
                        # No retry - build final decline response and exit loop
                        total_latency = int(
                            (datetime.utcnow() - start_time).total_seconds() * 1000
                        )
                        final_response = self._build_response(
                            request, network_req, decision, total_latency
                        )
                        logger.info(
                            f"Authorization declined, no retry eligible",
                            extra={
                                "transaction_id": str(request.transaction_id),
                                "attempt_number": attempt_number,
                                "response_code": decision.response_code,
                            },
                        )
                        break

            # 4. Final response
            if final_response is None:
                # Exhausted all retries - use last decision
                total_latency = int(
                    (datetime.utcnow() - start_time).total_seconds() * 1000
                )
                final_response = self._build_response(
                    request, network_req, decision, total_latency
                )
                logger.info(
                    f"Authorization exhausted all retries",
                    extra={
                        "transaction_id": str(request.transaction_id),
                        "max_attempts": self.retry_policy.max_attempts,
                    },
                )

            logger.info(
                f"Authorization completed",
                extra={
                    "transaction_id": str(request.transaction_id),
                    "trace_id": str(request.trace_id),
                    "approved": final_response.approved,
                    "response_code": final_response.response_code,
                    "total_attempts": attempt_number,
                    "total_latency_ms": final_response.total_latency_ms,
                },
            )

            # Commit all database changes
            await self.db_session.commit()

            return final_response

        except Exception as e:
            logger.error(
                f"Authorization failed: {e}",
                exc_info=True,
                extra={
                    "transaction_id": str(request.transaction_id),
                    "trace_id": str(request.trace_id),
                },
            )
            await self.db_session.rollback()
            raise

    async def _process_gateway(
        self, request: AuthorizationRequest
    ) -> GatewayRequest:
        """
        Gateway layer processing.

        Validates the request and adds gateway metadata.
        """
        gateway_reference = f"GW-{uuid.uuid4().hex[:12].upper()}"

        logger.debug(
            f"Gateway processing",
            extra={
                "trace_id": str(request.trace_id),
                "gateway_reference": gateway_reference,
            },
        )

        return GatewayRequest(
            request=request,
            gateway_reference=gateway_reference,
            validated_at=datetime.utcnow(),
        )

    async def _process_acquirer(
        self, gateway_req: GatewayRequest
    ) -> AcquirerRequest:
        """
        Acquirer layer processing (legacy, no routing).

        Routes to the appropriate acquirer based on merchant.
        In production, this would consider merchant agreements, routing rules, etc.
        For simulation, we pick the first acquirer.
        """
        # Get first acquirer (in production, this would be rule-based routing)
        acquirer = await self.db_session.execute(
            "SELECT id FROM acquirer LIMIT 1"
        )
        acquirer_id = acquirer.scalar_one()

        acquirer_reference = f"ACQ-{uuid.uuid4().hex[:12].upper()}"

        logger.debug(
            f"Acquirer routing",
            extra={
                "trace_id": str(gateway_req.request.trace_id),
                "acquirer_id": str(acquirer_id),
                "acquirer_reference": acquirer_reference,
            },
        )

        return AcquirerRequest(
            gateway=gateway_req,
            acquirer_id=acquirer_id,
            acquirer_reference=acquirer_reference,
            routing_strategy="default",
            routed_at=datetime.utcnow(),
        )

    async def _process_acquirer_with_routing(
        self, gateway_req: GatewayRequest, attempt_number: int, country: str
    ) -> AcquirerRequest:
        """
        Acquirer layer processing with intelligent routing.

        Stage 4: Uses AcquirerRouter to select acquirer based on attempt number.

        Args:
            gateway_req: Gateway request
            attempt_number: Current attempt number (1, 2, 3, ...)
            country: Customer country code

        Returns:
            AcquirerRequest with routed acquirer
        """
        if self.acquirer_router:
            # Use router to select acquirer
            acquirer_id, routing_strategy = self.acquirer_router.select_acquirer(
                attempt_number=attempt_number,
                country=country,
                is_retry=(attempt_number > 1),
            )
        else:
            # Fallback to first acquirer if no router
            acquirer = await self.db_session.execute("SELECT id FROM acquirer LIMIT 1")
            acquirer_id = acquirer.scalar_one()
            routing_strategy = "default"

        acquirer_reference = f"ACQ-{uuid.uuid4().hex[:12].upper()}"

        logger.debug(
            f"Acquirer routing",
            extra={
                "trace_id": str(gateway_req.request.trace_id),
                "acquirer_id": str(acquirer_id),
                "acquirer_reference": acquirer_reference,
                "routing_strategy": routing_strategy,
                "attempt_number": attempt_number,
            },
        )

        return AcquirerRequest(
            gateway=gateway_req,
            acquirer_id=acquirer_id,
            acquirer_reference=acquirer_reference,
            routing_strategy=routing_strategy,
            routed_at=datetime.utcnow(),
        )

    async def _process_network(
        self, acquirer_req: AcquirerRequest
    ) -> NetworkRequest:
        """
        Network layer processing.

        Routes to card network and issuer based on card BIN.
        In production, this uses BIN tables to determine network and issuer.
        For simulation, we use deterministic routing based on card BIN.
        """
        card_bin = acquirer_req.gateway.request.card_bin

        # Determine network from BIN (simplified)
        # In production, this would lookup BIN ranges
        network_code = self._determine_network_from_bin(card_bin)

        # Get network ID
        network = await self.db_session.execute(
            select(CardNetwork.id)
            .where(CardNetwork.network_code == network_code)
            .limit(1)
        )
        network_id = network.scalar_one_or_none()
        if network_id is None:
            fallback = await self.db_session.execute(select(CardNetwork.id).limit(1))
            network_id = fallback.scalar_one_or_none()
            if network_id is None:
                raise ValueError(
                    "No card networks found. Seed reference data before running simulation."
                )
            logger.warning(
                "Network code not found, falling back to first available network",
                extra={
                    "requested_network_code": network_code,
                    "fallback_network_id": str(network_id),
                },
            )

        # Determine issuer from BIN
        # For simulation, we round-robin through issuers
        issuer = await self.db_session.execute(
            select(Issuer.id).order_by(func.random()).limit(1)
        )
        issuer_id = issuer.scalar_one_or_none()
        if issuer_id is None:
            raise ValueError(
                "No issuers found. Seed reference data before running simulation."
            )

        network_reference = f"NET-{uuid.uuid4().hex[:12].upper()}"

        logger.debug(
            f"Network routing",
            extra={
                "trace_id": str(acquirer_req.gateway.request.trace_id),
                "network_code": network_code,
                "network_id": str(network_id),
                "issuer_id": str(issuer_id),
                "network_reference": network_reference,
            },
        )

        return NetworkRequest(
            acquirer=acquirer_req,
            network_id=network_id,
            network_code=network_code,
            issuer_id=issuer_id,
            network_reference=network_reference,
            routed_to_issuer_at=datetime.utcnow(),
        )

    def _determine_network_from_bin(self, card_bin: str) -> NetworkCode:
        """
        Determine card network from BIN.

        Uses first digit to determine network:
        4 = Visa
        5 = Mastercard
        3 = Amex
        6 = Discover
        """
        first_digit = card_bin[0]
        if first_digit == "4":
            return NetworkCode.VISA
        elif first_digit == "5":
            return NetworkCode.MASTERCARD
        elif first_digit == "3":
            return NetworkCode.AMEX
        elif first_digit == "6":
            return NetworkCode.DISCOVER
        else:
            # Default to Visa
            return NetworkCode.VISA

    async def _create_transaction(
        self, request: AuthorizationRequest
    ) -> Transaction:
        """Create transaction database record."""
        transaction = Transaction(
            id=request.transaction_id,
            merchant_id=request.merchant_id,
            amount=request.amount,
            currency=request.currency,
            customer_country=request.customer_country,
            card_bin=request.card_bin,
            card_last4=request.card_last4,
            mcc=request.mcc,
            created_at=request.timestamp,
        )
        self.db_session.add(transaction)
        await self.db_session.flush()
        return transaction

    async def _process_3ds_decision(
        self,
        transaction: Transaction,
        network_req: NetworkRequest,
        attempt_number: int,
    ) -> Optional[ThreeDSOutcome]:
        """
        Make 3DS decision and simulate authentication flow.

        Stage 5: NEW 3DS decision point.

        This method:
        1. Builds decision context
        2. Calls decision strategy to decide if 3DS should be applied
        3. If yes, simulates the 3DS authentication flow
        4. Emits events for tracking

        Args:
            transaction: Transaction being processed
            network_req: Network request
            attempt_number: Current attempt number

        Returns:
            ThreeDSOutcome if 3DS was applied, None otherwise
        """
        # Get issuer
        issuer = await self.db_session.get(Issuer, network_req.issuer_id)
        if not issuer:
            logger.warning(f"Issuer {network_req.issuer_id} not found, skipping 3DS")
            return None

        # Build decision context
        context_builder = DecisionContextBuilder(self.db_session)
        context = await context_builder.build_3ds_context(transaction, issuer)

        # Make 3DS decision
        decision = self.decision_strategy.decide_3ds(context)

        logger.info(
            f"3DS decision made for issuer {issuer.issuer_code}",
            extra={
                "use_3ds": decision.use_3ds,
                "reason": decision.reason.reason_message if decision.reason else None,
                "confidence": decision.reason.confidence if decision.reason else None,
                "transaction_id": str(transaction.id),
                "attempt_number": attempt_number,
            },
        )

        # If decision is to not use 3DS, return None
        if not decision.use_3ds:
            return None

        # Emit 3DS initiated event
        await self._emit_event(
            transaction_id=transaction.id,
            authorization_attempt_id=None,  # Attempt not created yet
            event_type=EventType.THREE_DS_INITIATED,
            event_data={
                "issuer_id": str(issuer.id),
                "issuer_code": issuer.issuer_code,
                "amount": str(transaction.amount),
                "attempt_number": attempt_number,
                "decision_reason": decision.reason.reason_message
                if decision.reason
                else None,
            },
        )

        # Simulate 3DS flow
        outcome = simulate_3ds(
            amount=transaction.amount,
            issuer_code=issuer.issuer_code,
            issuer_segment=context.behavior_segment,
        )

        # Check for abandonment
        if outcome.abandonment:
            logger.warning(
                f"Customer abandoned 3DS flow for transaction {transaction.id}"
            )
            # Emit abandonment event
            await self._emit_event(
                transaction_id=transaction.id,
                authorization_attempt_id=None,
                event_type=EventType.THREE_DS_COMPLETED,
                event_data={
                    "status": outcome.status.value,
                    "authenticated": False,
                    "abandoned": True,
                    "latency_ms": outcome.latency_ms,
                },
            )
            # Return outcome (pipeline will handle abandonment)
            return outcome

        # Emit 3DS completed event
        await self._emit_event(
            transaction_id=transaction.id,
            authorization_attempt_id=None,
            event_type=EventType.THREE_DS_COMPLETED,
            event_data={
                "status": outcome.status.value,
                "authenticated": outcome.authenticated,
                "liability_shift": outcome.liability_shift,
                "latency_ms": outcome.latency_ms,
            },
        )

        logger.info(
            f"3DS authentication completed",
            extra={
                "transaction_id": str(transaction.id),
                "status": outcome.status.value,
                "authenticated": outcome.authenticated,
                "liability_shift": outcome.liability_shift,
                "latency_ms": outcome.latency_ms,
            },
        )

        return outcome

    async def _create_authorization_attempt(
        self,
        network_req: NetworkRequest,
        attempt_number: int = 1,
        is_retry: bool = False,
        retry_reason: Optional[RetryReason] = None,
        previous_attempt_id: Optional[uuid.UUID] = None,
        routing_strategy: str = "default",
        three_ds_outcome: Optional[ThreeDSOutcome] = None,
    ) -> AuthorizationAttempt:
        """
        Create authorization attempt database record.

        Stage 5: Enhanced with 3DS support.

        Args:
            network_req: Network request
            attempt_number: Attempt number (1, 2, 3, ...)
            is_retry: Whether this is a retry
            retry_reason: Reason for retry (if is_retry)
            previous_attempt_id: ID of previous attempt (if is_retry)
            routing_strategy: Routing strategy used
            three_ds_outcome: 3DS outcome (if 3DS was applied)

        Returns:
            AuthorizationAttempt record
        """
        request = network_req.acquirer.gateway.request

        # Generate unique attempt ID
        attempt_id = uuid.uuid4()

        # 3DS fields
        is_3ds_applied = three_ds_outcome is not None
        three_ds_version = "2.0" if is_3ds_applied else None
        three_ds_status = (
            three_ds_outcome.status.value
            if three_ds_outcome
            else ThreeDSStatus.NOT_APPLIED.value
        )
        three_ds_authenticated = (
            three_ds_outcome.authenticated if three_ds_outcome else False
        )
        liability_shift_applied = (
            three_ds_outcome.liability_shift if three_ds_outcome else False
        )
        three_ds_latency_ms = (
            three_ds_outcome.latency_ms if three_ds_outcome else None
        )

        attempt = AuthorizationAttempt(
            id=attempt_id,
            transaction_id=request.transaction_id,
            acquirer_id=network_req.acquirer.acquirer_id,
            network_id=network_req.network_id,
            issuer_id=network_req.issuer_id,
            attempt_number=attempt_number,
            amount=request.amount,
            currency=request.currency,
            country=request.customer_country,
            mcc=request.mcc,
            is_retry=is_retry,
            retry_reason=retry_reason,
            previous_attempt_id=previous_attempt_id,
            is_3ds_applied=is_3ds_applied,
            three_ds_version=three_ds_version,
            three_ds_status=three_ds_status,
            three_ds_authenticated=three_ds_authenticated,
            liability_shift_applied=liability_shift_applied,
            three_ds_latency_ms=three_ds_latency_ms,
            routing_strategy=routing_strategy,
            created_at=datetime.utcnow(),
        )
        self.db_session.add(attempt)
        await self.db_session.flush()
        return attempt

    async def _create_authorization_result(
        self, attempt: AuthorizationAttempt, decision: IssuerDecision
    ) -> AuthorizationResult:
        """Create authorization result database record."""
        result = AuthorizationResult(
            id=uuid.uuid4(),
            authorization_attempt_id=attempt.id,
            approved=decision.approved,
            response_code=decision.response_code,
            decline_type=decision.decline_type,
            decline_reason=decision.decline_reason,
            latency_ms=decision.latency_ms,
            created_at=decision.decided_at,
        )
        self.db_session.add(result)
        await self.db_session.flush()
        return result

    async def _emit_event(
        self,
        transaction_id: uuid.UUID,
        event_type: EventType,
        event_data: dict,
        authorization_attempt_id: uuid.UUID = None,
    ) -> PaymentEvent:
        """Emit a payment event."""
        event = PaymentEvent(
            id=uuid.uuid4(),
            transaction_id=transaction_id,
            authorization_attempt_id=authorization_attempt_id,
            event_type=event_type,
            event_data=event_data,
            created_at=datetime.utcnow(),
        )
        self.db_session.add(event)
        await self.db_session.flush()
        return event

    def _build_response(
        self,
        request: AuthorizationRequest,
        network_req: NetworkRequest,
        decision: IssuerDecision,
        total_latency_ms: int,
    ) -> AuthorizationResponse:
        """Build final authorization response."""
        return AuthorizationResponse(
            trace_id=request.trace_id,
            transaction_id=request.transaction_id,
            approved=decision.approved,
            response_code=decision.response_code,
            decline_type=decision.decline_type,
            decline_reason=decision.decline_reason,
            gateway_reference=network_req.acquirer.gateway.gateway_reference,
            acquirer_reference=network_req.acquirer.acquirer_reference,
            network_reference=network_req.network_reference,
            issuer_reference=decision.issuer_reference,
            acquirer_id=network_req.acquirer.acquirer_id,
            network_id=network_req.network_id,
            issuer_id=network_req.issuer_id,
            total_latency_ms=total_latency_ms,
            completed_at=datetime.utcnow(),
        )
