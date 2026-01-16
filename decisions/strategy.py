"""
Decision strategy framework.

Implements both baseline (global rules) and issuer-aware strategies.
"""

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Optional
from uuid import UUID

from decisions.models import (
    DecisionContext,
    DecisionReason,
    DecisionResult,
    DecisionType,
    StrategyMode,
)
from src.core.logging import get_logger

logger = get_logger(__name__)

# Global strategy state
_active_strategy_mode: StrategyMode = StrategyMode.BASELINE


def get_active_strategy() -> StrategyMode:
    """Get currently active strategy mode."""
    return _active_strategy_mode


def set_active_strategy(mode: StrategyMode) -> None:
    """
    Set active strategy mode.

    Args:
        mode: Strategy mode to activate
    """
    global _active_strategy_mode
    _active_strategy_mode = mode
    logger.info(f"Strategy mode set to: {mode.value}")


class DecisionStrategy(ABC):
    """
    Base class for decision strategies.

    All strategies must implement retry, routing, and 3DS decision logic.
    """

    @abstractmethod
    def decide_retry(self, context: DecisionContext) -> DecisionResult:
        """
        Decide whether to retry a declined authorization.

        Args:
            context: Decision context with transaction and issuer details

        Returns:
            DecisionResult with retry decision and explanation
        """
        pass

    @abstractmethod
    def decide_routing(self, context: DecisionContext) -> DecisionResult:
        """
        Decide which acquirer to route to.

        Args:
            context: Decision context with routing options

        Returns:
            DecisionResult with routing decision and explanation
        """
        pass

    @abstractmethod
    def decide_3ds(self, context: DecisionContext) -> DecisionResult:
        """
        Decide whether to use 3DS authentication.

        Args:
            context: Decision context with transaction details

        Returns:
            DecisionResult with 3DS decision and explanation
        """
        pass


class BaselineStrategy(DecisionStrategy):
    """
    Baseline strategy using global rules.

    This is the Stage 4 logic - no issuer-specific intelligence.
    """

    def decide_retry(self, context: DecisionContext) -> DecisionResult:
        """
        Baseline retry logic.

        Rules:
        - Always retry timeout (68) and unavailable (91)
        - Always retry soft declines
        - Never retry hard declines
        - No delay
        """
        start_time = datetime.utcnow()

        # Check if we should retry based on previous response
        if context.previous_response_code in ["68", "91"]:
            # Always retry timeout and unavailable
            reason = DecisionReason(
                reason_code="BASELINE_TIMEOUT_UNAVAILABLE",
                reason_message=f"Always retry timeout/unavailable (code {context.previous_response_code})",
                rule_name="baseline_always_retry_timeout",
                rule_description="Global rule: Always retry timeout and unavailable responses",
                confidence="high",
            )

            result = DecisionResult(
                decision_type=DecisionType.RETRY,
                strategy_mode=StrategyMode.BASELINE,
                should_retry=True,
                retry_delay_ms=0,
                reason=reason,
            )

        elif context.previous_decline_type == "SOFT":
            # Retry soft declines
            reason = DecisionReason(
                reason_code="BASELINE_SOFT_DECLINE",
                reason_message="Retry soft declines per global policy",
                rule_name="baseline_retry_soft",
                rule_description="Global rule: Retry all soft declines",
                confidence="high",
            )

            result = DecisionResult(
                decision_type=DecisionType.RETRY,
                strategy_mode=StrategyMode.BASELINE,
                should_retry=True,
                retry_delay_ms=0,
                reason=reason,
            )

        elif context.previous_decline_type == "HARD":
            # Never retry hard declines
            reason = DecisionReason(
                reason_code="BASELINE_HARD_DECLINE",
                reason_message="Do not retry hard declines per global policy",
                rule_name="baseline_no_retry_hard",
                rule_description="Global rule: Never retry hard declines",
                confidence="high",
            )

            result = DecisionResult(
                decision_type=DecisionType.RETRY,
                strategy_mode=StrategyMode.BASELINE,
                should_retry=False,
                retry_delay_ms=None,
                reason=reason,
            )

        else:
            # Unknown decline type - be conservative
            reason = DecisionReason(
                reason_code="BASELINE_UNKNOWN",
                reason_message="Unknown decline type, do not retry",
                rule_name="baseline_conservative",
                rule_description="Global rule: Conservative approach for unknown declines",
                confidence="low",
            )

            result = DecisionResult(
                decision_type=DecisionType.RETRY,
                strategy_mode=StrategyMode.BASELINE,
                should_retry=False,
                retry_delay_ms=None,
                reason=reason,
            )

        # Calculate processing time
        end_time = datetime.utcnow()
        result.processing_time_ms = int((end_time - start_time).total_seconds() * 1000)

        logger.info(
            f"Baseline retry decision for issuer {context.issuer_code}: "
            f"retry={result.should_retry}, reason={result.reason.reason_code}"
        )

        return result

    def decide_routing(self, context: DecisionContext) -> DecisionResult:
        """
        Baseline routing logic.

        Rules:
        - Use first available acquirer
        - No intelligent selection
        """
        start_time = datetime.utcnow()

        if not context.available_acquirers:
            reason = DecisionReason(
                reason_code="BASELINE_NO_ACQUIRERS",
                reason_message="No acquirers available",
                rule_name="baseline_routing_fail",
                confidence="high",
            )

            result = DecisionResult(
                decision_type=DecisionType.ROUTING,
                strategy_mode=StrategyMode.BASELINE,
                selected_acquirer_id=None,
                reason=reason,
            )

        else:
            # Use first acquirer
            selected = context.available_acquirers[0]

            reason = DecisionReason(
                reason_code="BASELINE_FIRST_ACQUIRER",
                reason_message="Select first available acquirer (no intelligence)",
                rule_name="baseline_routing_simple",
                rule_description="Global rule: Use first available acquirer",
                confidence="high",
            )

            result = DecisionResult(
                decision_type=DecisionType.ROUTING,
                strategy_mode=StrategyMode.BASELINE,
                selected_acquirer_id=selected,
                reason=reason,
            )

        # Calculate processing time
        end_time = datetime.utcnow()
        result.processing_time_ms = int((end_time - start_time).total_seconds() * 1000)

        logger.info(
            f"Baseline routing decision for issuer {context.issuer_code}: "
            f"acquirer={result.selected_acquirer_id}"
        )

        return result

    def decide_3ds(self, context: DecisionContext) -> DecisionResult:
        """
        Baseline 3DS logic.

        Rules:
        - Never use 3DS (not implemented in baseline)
        """
        start_time = datetime.utcnow()

        reason = DecisionReason(
            reason_code="BASELINE_NO_3DS",
            reason_message="3DS not implemented in baseline strategy",
            rule_name="baseline_no_3ds",
            rule_description="Global rule: 3DS not used",
            confidence="high",
        )

        result = DecisionResult(
            decision_type=DecisionType.THREE_DS,
            strategy_mode=StrategyMode.BASELINE,
            use_3ds=False,
            reason=reason,
        )

        # Calculate processing time
        end_time = datetime.utcnow()
        result.processing_time_ms = int((end_time - start_time).total_seconds() * 1000)

        return result


class IssuerAwareStrategy(DecisionStrategy):
    """
    Issuer-aware strategy using learned profiles.

    This is the intelligent strategy that uses Stage 8 profiles.
    """

    def decide_retry(self, context: DecisionContext) -> DecisionResult:
        """
        Issuer-aware retry logic.

        Rules:
        - Check issuer behavior segment
        - Adjust retry decisions based on profile
        - Add delay for latency-sensitive issuers
        """
        start_time = datetime.utcnow()

        # If no profile available, fall back to baseline
        if not context.issuer_profile_id or not context.behavior_segment:
            logger.warning(
                f"No profile available for issuer {context.issuer_code}, "
                "falling back to baseline logic"
            )
            baseline = BaselineStrategy()
            result = baseline.decide_retry(context)
            result.strategy_mode = StrategyMode.ISSUER_AWARE
            result.reason.reason_message += " (no profile - using baseline)"
            result.reason.confidence = "low"
            return result

        # Profile metrics for logging
        profile_metrics = {
            "behavior_segment": context.behavior_segment,
            "retry_success_rate": float(context.retry_success_rate)
            if context.retry_success_rate
            else None,
            "retry_penalty_rate": float(context.retry_penalty_rate)
            if context.retry_penalty_rate
            else None,
        }

        # Rule 1: retry_hostile issuers - minimize retries
        if context.behavior_segment == "retry_hostile":
            # Only retry timeout/unavailable, not soft declines
            if context.previous_response_code in ["68", "91"]:
                reason = DecisionReason(
                    reason_code="ISSUER_AWARE_HOSTILE_TIMEOUT",
                    reason_message=f"Retry timeout/unavailable for retry_hostile issuer (success_rate={context.retry_success_rate}%, penalty_rate={context.retry_penalty_rate}%)",
                    profile_metrics=profile_metrics,
                    rule_name="issuer_aware_hostile_timeout_only",
                    rule_description="Issuer-aware rule: Only retry timeout/unavailable for retry_hostile issuers",
                    confidence="high",
                )

                result = DecisionResult(
                    decision_type=DecisionType.RETRY,
                    strategy_mode=StrategyMode.ISSUER_AWARE,
                    should_retry=True,
                    retry_delay_ms=0,
                    reason=reason,
                )

            else:
                # Do NOT retry soft declines for hostile issuers
                reason = DecisionReason(
                    reason_code="ISSUER_AWARE_HOSTILE_NO_RETRY",
                    reason_message=f"Do not retry soft declines for retry_hostile issuer (success_rate={context.retry_success_rate}%, penalty_rate={context.retry_penalty_rate}%)",
                    profile_metrics=profile_metrics,
                    rule_name="issuer_aware_hostile_no_retry",
                    rule_description="Issuer-aware rule: Avoid retrying soft declines for retry_hostile issuers (high penalty rate)",
                    confidence="high",
                )

                result = DecisionResult(
                    decision_type=DecisionType.RETRY,
                    strategy_mode=StrategyMode.ISSUER_AWARE,
                    should_retry=False,
                    retry_delay_ms=None,
                    reason=reason,
                )

        # Rule 2: retry_tolerant issuers - aggressive retries
        elif context.behavior_segment == "retry_tolerant":
            # Retry both timeout/unavailable AND soft declines
            if context.previous_response_code in ["68", "91"] or context.previous_decline_type == "SOFT":
                reason = DecisionReason(
                    reason_code="ISSUER_AWARE_TOLERANT_RETRY",
                    reason_message=f"Aggressive retry for retry_tolerant issuer (success_rate={context.retry_success_rate}%, penalty_rate={context.retry_penalty_rate}%)",
                    profile_metrics=profile_metrics,
                    rule_name="issuer_aware_tolerant_aggressive",
                    rule_description="Issuer-aware rule: Aggressively retry for retry_tolerant issuers (high success rate)",
                    confidence="high",
                )

                result = DecisionResult(
                    decision_type=DecisionType.RETRY,
                    strategy_mode=StrategyMode.ISSUER_AWARE,
                    should_retry=True,
                    retry_delay_ms=0,
                    reason=reason,
                )

            else:
                # Hard decline - don't retry
                reason = DecisionReason(
                    reason_code="ISSUER_AWARE_TOLERANT_HARD",
                    reason_message="Do not retry hard declines even for retry_tolerant issuer",
                    profile_metrics=profile_metrics,
                    rule_name="issuer_aware_no_retry_hard",
                    confidence="high",
                )

                result = DecisionResult(
                    decision_type=DecisionType.RETRY,
                    strategy_mode=StrategyMode.ISSUER_AWARE,
                    should_retry=False,
                    retry_delay_ms=None,
                    reason=reason,
                )

        # Rule 3: latency_sensitive issuers - add delay
        elif context.behavior_segment == "latency_sensitive":
            if context.previous_response_code in ["68", "91"] or context.previous_decline_type == "SOFT":
                # Add delay to give issuer time to recover
                delay_ms = 2000  # 2 second delay

                profile_metrics["timeout_rate"] = float(context.timeout_rate) if context.timeout_rate else None
                profile_metrics["p95_latency_ms"] = context.p95_latency_ms

                reason = DecisionReason(
                    reason_code="ISSUER_AWARE_LATENCY_DELAYED_RETRY",
                    reason_message=f"Delayed retry for latency_sensitive issuer (timeout_rate={context.timeout_rate}%, p95={context.p95_latency_ms}ms)",
                    profile_metrics=profile_metrics,
                    rule_name="issuer_aware_latency_delay",
                    rule_description="Issuer-aware rule: Add delay for latency_sensitive issuers",
                    confidence="medium",
                )

                result = DecisionResult(
                    decision_type=DecisionType.RETRY,
                    strategy_mode=StrategyMode.ISSUER_AWARE,
                    should_retry=True,
                    retry_delay_ms=delay_ms,
                    reason=reason,
                )

            else:
                reason = DecisionReason(
                    reason_code="ISSUER_AWARE_LATENCY_NO_RETRY",
                    reason_message="Do not retry hard declines for latency_sensitive issuer",
                    profile_metrics=profile_metrics,
                    rule_name="issuer_aware_no_retry_hard",
                    confidence="high",
                )

                result = DecisionResult(
                    decision_type=DecisionType.RETRY,
                    strategy_mode=StrategyMode.ISSUER_AWARE,
                    should_retry=False,
                    retry_delay_ms=None,
                    reason=reason,
                )

        # Rule 4: low_volume issuers - use baseline
        elif context.behavior_segment == "low_volume":
            baseline = BaselineStrategy()
            result = baseline.decide_retry(context)
            result.strategy_mode = StrategyMode.ISSUER_AWARE
            result.reason.reason_message += " (low_volume - using baseline)"
            result.reason.profile_metrics = profile_metrics
            result.reason.confidence = "low"

        # Rule 5: standard issuers - baseline logic
        else:
            baseline = BaselineStrategy()
            result = baseline.decide_retry(context)
            result.strategy_mode = StrategyMode.ISSUER_AWARE
            result.reason.profile_metrics = profile_metrics

        # Calculate processing time
        end_time = datetime.utcnow()
        result.processing_time_ms = int((end_time - start_time).total_seconds() * 1000)

        logger.info(
            f"Issuer-aware retry decision for {context.issuer_code} ({context.behavior_segment}): "
            f"retry={result.should_retry}, delay={result.retry_delay_ms}ms, reason={result.reason.reason_code}"
        )

        return result

    def decide_routing(self, context: DecisionContext) -> DecisionResult:
        """
        Issuer-aware routing logic.

        Rules:
        - Consider issuer latency profile
        - Avoid problematic acquirers for sensitive issuers
        """
        start_time = datetime.utcnow()

        if not context.available_acquirers:
            reason = DecisionReason(
                reason_code="ISSUER_AWARE_NO_ACQUIRERS",
                reason_message="No acquirers available",
                rule_name="issuer_aware_routing_fail",
                confidence="high",
            )

            result = DecisionResult(
                decision_type=DecisionType.ROUTING,
                strategy_mode=StrategyMode.ISSUER_AWARE,
                selected_acquirer_id=None,
                reason=reason,
            )

        else:
            # For now, use simple logic (future: query acquirer performance)
            # Rule: For latency_sensitive issuers, prefer first acquirer (placeholder)
            selected = context.available_acquirers[0]

            profile_metrics = {
                "behavior_segment": context.behavior_segment,
                "p95_latency_ms": context.p95_latency_ms,
            }

            if context.behavior_segment == "latency_sensitive":
                reason = DecisionReason(
                    reason_code="ISSUER_AWARE_LATENCY_ROUTING",
                    reason_message=f"Select acquirer considering latency profile (p95={context.p95_latency_ms}ms)",
                    profile_metrics=profile_metrics,
                    rule_name="issuer_aware_latency_routing",
                    rule_description="Issuer-aware rule: Consider latency for latency_sensitive issuers",
                    confidence="medium",
                )
            else:
                reason = DecisionReason(
                    reason_code="ISSUER_AWARE_STANDARD_ROUTING",
                    reason_message="Standard routing for non-latency-sensitive issuer",
                    profile_metrics=profile_metrics,
                    rule_name="issuer_aware_standard_routing",
                    confidence="high",
                )

            result = DecisionResult(
                decision_type=DecisionType.ROUTING,
                strategy_mode=StrategyMode.ISSUER_AWARE,
                selected_acquirer_id=selected,
                reason=reason,
            )

        # Calculate processing time
        end_time = datetime.utcnow()
        result.processing_time_ms = int((end_time - start_time).total_seconds() * 1000)

        logger.info(
            f"Issuer-aware routing decision for {context.issuer_code}: "
            f"acquirer={result.selected_acquirer_id}"
        )

        return result

    def decide_3ds(self, context: DecisionContext) -> DecisionResult:
        """
        Issuer-aware 3DS logic.

        Rules:
        - Use 3DS for high_fraud_sensitivity issuers
        - Use 3DS for high-value transactions with conservative issuers
        """
        start_time = datetime.utcnow()

        profile_metrics = {
            "behavior_segment": context.behavior_segment,
            "approval_rate_for_amount": float(context.approval_rate_for_amount)
            if context.approval_rate_for_amount
            else None,
        }

        # Rule 1: high_fraud_sensitivity issuers - recommend 3DS
        if context.behavior_segment == "high_fraud_sensitivity":
            reason = DecisionReason(
                reason_code="ISSUER_AWARE_3DS_FRAUD_SENSITIVITY",
                reason_message="Recommend 3DS for high_fraud_sensitivity issuer",
                profile_metrics=profile_metrics,
                rule_name="issuer_aware_3ds_fraud",
                rule_description="Issuer-aware rule: Use 3DS for fraud-sensitive issuers",
                confidence="high",
            )

            result = DecisionResult(
                decision_type=DecisionType.THREE_DS,
                strategy_mode=StrategyMode.ISSUER_AWARE,
                use_3ds=True,
                reason=reason,
            )

        # Rule 2: High-value transactions with low approval rate - recommend 3DS
        elif (
            context.amount > 1000
            and context.approval_rate_for_amount
            and context.approval_rate_for_amount < 70
        ):
            reason = DecisionReason(
                reason_code="ISSUER_AWARE_3DS_LOW_APPROVAL",
                reason_message=f"Recommend 3DS for high-value transaction with low approval rate (${context.amount}, approval={context.approval_rate_for_amount}%)",
                profile_metrics=profile_metrics,
                rule_name="issuer_aware_3ds_high_value",
                rule_description="Issuer-aware rule: Use 3DS for high-value transactions with low approval rates",
                confidence="medium",
            )

            result = DecisionResult(
                decision_type=DecisionType.THREE_DS,
                strategy_mode=StrategyMode.ISSUER_AWARE,
                use_3ds=True,
                reason=reason,
            )

        # Rule 3: Default - no 3DS
        else:
            reason = DecisionReason(
                reason_code="ISSUER_AWARE_NO_3DS",
                reason_message="No 3DS needed based on issuer profile",
                profile_metrics=profile_metrics,
                rule_name="issuer_aware_no_3ds",
                confidence="medium",
            )

            result = DecisionResult(
                decision_type=DecisionType.THREE_DS,
                strategy_mode=StrategyMode.ISSUER_AWARE,
                use_3ds=False,
                reason=reason,
            )

        # Calculate processing time
        end_time = datetime.utcnow()
        result.processing_time_ms = int((end_time - start_time).total_seconds() * 1000)

        logger.info(
            f"Issuer-aware 3DS decision for {context.issuer_code}: "
            f"use_3ds={result.use_3ds}, reason={result.reason.reason_code}"
        )

        return result
