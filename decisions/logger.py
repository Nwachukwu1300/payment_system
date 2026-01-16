"""
Decision logging and explainability.

Logs all decisions with full context for audit and analysis.
"""

import json
from typing import Optional

from decisions.models import DecisionContext, DecisionResult
from src.core.logging import get_logger

logger = get_logger(__name__)


class DecisionLogger:
    """
    Logs authorization decisions with full explainability.

    All decisions are logged with:
    - Input context
    - Decision outcome
    - Reasoning
    - Profile metrics used
    - Strategy mode
    """

    @staticmethod
    def log_decision(
        context: DecisionContext,
        result: DecisionResult,
        additional_context: Optional[dict] = None,
    ) -> None:
        """
        Log a decision with full context.

        Args:
            context: Decision context
            result: Decision result
            additional_context: Optional additional context
        """
        log_entry = {
            # Transaction context
            "transaction_id": str(context.transaction_id),
            "amount": float(context.amount),
            "currency": context.currency,
            "attempt_number": context.attempt_number,
            # Issuer context
            "issuer_id": str(context.issuer_id),
            "issuer_code": context.issuer_code,
            "issuer_name": context.issuer_name,
            # Previous result context (for retries)
            "previous_response_code": context.previous_response_code,
            "previous_decline_type": context.previous_decline_type,
            "previous_latency_ms": context.previous_latency_ms,
            # Profile context
            "issuer_profile_id": str(context.issuer_profile_id)
            if context.issuer_profile_id
            else None,
            "behavior_segment": context.behavior_segment,
            "profile_metrics": {
                "retry_success_rate": float(context.retry_success_rate)
                if context.retry_success_rate
                else None,
                "retry_penalty_rate": float(context.retry_penalty_rate)
                if context.retry_penalty_rate
                else None,
                "approval_rate_overall": float(context.approval_rate_overall)
                if context.approval_rate_overall
                else None,
                "approval_rate_for_amount": float(
                    context.approval_rate_for_amount
                )
                if context.approval_rate_for_amount
                else None,
                "timeout_rate": float(context.timeout_rate)
                if context.timeout_rate
                else None,
                "p95_latency_ms": context.p95_latency_ms,
            },
            # Decision result
            "decision": result.to_dict(),
            # Timing
            "decision_timestamp": context.decision_timestamp.isoformat(),
            "processing_time_ms": result.processing_time_ms,
        }

        # Add additional context if provided
        if additional_context:
            log_entry["additional_context"] = additional_context

        # Log at INFO level for successful decisions
        logger.info(
            f"Decision logged: {result.decision_type.value} "
            f"for issuer {context.issuer_code} "
            f"(strategy={result.strategy_mode.value})",
            extra={"decision_log": log_entry},
        )

    @staticmethod
    def log_decision_comparison(
        context: DecisionContext,
        baseline_result: DecisionResult,
        issuer_aware_result: DecisionResult,
    ) -> None:
        """
        Log comparison between baseline and issuer-aware decisions.

        Useful for analyzing the impact of issuer-aware logic.

        Args:
            context: Decision context
            baseline_result: Baseline decision result
            issuer_aware_result: Issuer-aware decision result
        """
        comparison = {
            # Transaction context
            "transaction_id": str(context.transaction_id),
            "issuer_code": context.issuer_code,
            "behavior_segment": context.behavior_segment,
            # Baseline decision
            "baseline": baseline_result.to_dict(),
            # Issuer-aware decision
            "issuer_aware": issuer_aware_result.to_dict(),
            # Differences
            "decisions_differ": _decisions_differ(
                baseline_result, issuer_aware_result
            ),
        }

        # Add specific differences
        if baseline_result.decision_type.value == "retry":
            comparison["retry_differs"] = (
                baseline_result.should_retry != issuer_aware_result.should_retry
            )
            comparison["delay_differs"] = (
                baseline_result.retry_delay_ms
                != issuer_aware_result.retry_delay_ms
            )

        logger.info(
            f"Decision comparison for issuer {context.issuer_code}: "
            f"decisions_differ={comparison['decisions_differ']}",
            extra={"decision_comparison": comparison},
        )

    @staticmethod
    def log_strategy_switch(
        from_mode: str, to_mode: str, reason: Optional[str] = None
    ) -> None:
        """
        Log strategy mode switch.

        Args:
            from_mode: Previous strategy mode
            to_mode: New strategy mode
            reason: Reason for switch
        """
        logger.warning(
            f"Strategy mode switched: {from_mode} → {to_mode}",
            extra={
                "strategy_switch": {
                    "from_mode": from_mode,
                    "to_mode": to_mode,
                    "reason": reason,
                }
            },
        )


def _decisions_differ(result1: DecisionResult, result2: DecisionResult) -> bool:
    """Check if two decisions differ in outcome."""
    if result1.decision_type != result2.decision_type:
        return True

    if result1.decision_type.value == "retry":
        return (
            result1.should_retry != result2.should_retry
            or result1.retry_delay_ms != result2.retry_delay_ms
        )
    elif result1.decision_type.value == "routing":
        return result1.selected_acquirer_id != result2.selected_acquirer_id
    elif result1.decision_type.value == "3ds":
        return result1.use_3ds != result2.use_3ds

    return False


def format_decision_for_display(result: DecisionResult) -> str:
    """
    Format decision result for human-readable display.

    Args:
        result: Decision result

    Returns:
        Formatted string
    """
    lines = []
    lines.append("=" * 80)
    lines.append(f"DECISION: {result.decision_type.value.upper()}")
    lines.append("=" * 80)
    lines.append(f"Strategy: {result.strategy_mode.value}")
    lines.append(f"Timestamp: {result.decision_timestamp}")
    lines.append(f"Processing Time: {result.processing_time_ms}ms")
    lines.append("")

    # Decision outcome
    lines.append("OUTCOME:")
    if result.should_retry is not None:
        lines.append(f"  Should Retry: {result.should_retry}")
        if result.retry_delay_ms is not None:
            lines.append(f"  Retry Delay: {result.retry_delay_ms}ms")
    if result.selected_acquirer_id is not None:
        lines.append(f"  Selected Acquirer: {result.selected_acquirer_id}")
    if result.use_3ds is not None:
        lines.append(f"  Use 3DS: {result.use_3ds}")
    lines.append("")

    # Reasoning
    if result.reason:
        lines.append("REASONING:")
        lines.append(f"  Code: {result.reason.reason_code}")
        lines.append(f"  Message: {result.reason.reason_message}")
        if result.reason.rule_name:
            lines.append(f"  Rule: {result.reason.rule_name}")
        if result.reason.rule_description:
            lines.append(f"  Description: {result.reason.rule_description}")
        if result.reason.confidence:
            lines.append(f"  Confidence: {result.reason.confidence}")
        lines.append("")

        if result.reason.profile_metrics:
            lines.append("PROFILE METRICS USED:")
            for key, value in result.reason.profile_metrics.items():
                lines.append(f"  {key}: {value}")
            lines.append("")

    lines.append("=" * 80)

    return "\n".join(lines)
