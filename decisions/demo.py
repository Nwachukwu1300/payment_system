"""
Decision engine demonstration.

Shows how baseline and issuer-aware strategies produce different outcomes.
"""

import asyncio
from decimal import Decimal
from uuid import uuid4

import click

from decisions.logger import DecisionLogger, format_decision_for_display
from decisions.models import DecisionContext, StrategyMode
from decisions.strategy import BaselineStrategy, IssuerAwareStrategy, set_active_strategy


@click.group()
def cli():
    """Decision engine demonstration commands."""
    pass


@cli.command()
def compare_retry_decisions():
    """
    Compare retry decisions for different issuer profiles.

    Shows how the same decline produces different decisions
    based on issuer behavior segment.
    """
    click.echo("=" * 80)
    click.echo("DECISION ENGINE COMPARISON: RETRY DECISIONS")
    click.echo("=" * 80)
    click.echo()

    # Scenario: NSF decline (soft decline, code 51)
    click.echo("SCENARIO: Insufficient Funds (NSF) decline")
    click.echo("Response Code: 51")
    click.echo("Decline Type: SOFT")
    click.echo("Amount: $150.00")
    click.echo()

    baseline_strategy = BaselineStrategy()
    issuer_aware_strategy = IssuerAwareStrategy()

    # Test Case 1: Standard issuer (baseline behavior)
    click.echo("-" * 80)
    click.echo("TEST CASE 1: Standard Issuer (no extreme characteristics)")
    click.echo("-" * 80)

    context = DecisionContext(
        transaction_id=uuid4(),
        amount=Decimal("150.00"),
        currency="USD",
        merchant_id=uuid4(),
        issuer_id=uuid4(),
        issuer_code="STANDARD_BANK",
        issuer_name="Standard Bank",
        attempt_number=1,
        previous_response_code="51",
        previous_decline_type="SOFT",
        issuer_profile_id=uuid4(),
        behavior_segment="standard",
        retry_success_rate=Decimal("8.0"),
        retry_penalty_rate=Decimal("12.0"),
    )

    baseline_result = baseline_strategy.decide_retry(context)
    issuer_aware_result = issuer_aware_strategy.decide_retry(context)

    click.echo("\nBASELINE DECISION:")
    click.echo(f"  Should Retry: {baseline_result.should_retry}")
    click.echo(f"  Delay: {baseline_result.retry_delay_ms}ms")
    click.echo(f"  Reason: {baseline_result.reason.reason_message}")

    click.echo("\nISSUER-AWARE DECISION:")
    click.echo(f"  Should Retry: {issuer_aware_result.should_retry}")
    click.echo(f"  Delay: {issuer_aware_result.retry_delay_ms}ms")
    click.echo(f"  Reason: {issuer_aware_result.reason.reason_message}")

    click.echo(f"\nDECISIONS DIFFER: {baseline_result.should_retry != issuer_aware_result.should_retry or baseline_result.retry_delay_ms != issuer_aware_result.retry_delay_ms}")
    click.echo()

    # Test Case 2: Retry Hostile Issuer
    click.echo("-" * 80)
    click.echo("TEST CASE 2: Retry Hostile Issuer")
    click.echo("-" * 80)
    click.echo("Profile: retry_success_rate=3%, retry_penalty_rate=25%")

    context = DecisionContext(
        transaction_id=uuid4(),
        amount=Decimal("150.00"),
        currency="USD",
        merchant_id=uuid4(),
        issuer_id=uuid4(),
        issuer_code="HOSTILE_BANK",
        issuer_name="Hostile Bank",
        attempt_number=1,
        previous_response_code="51",
        previous_decline_type="SOFT",
        issuer_profile_id=uuid4(),
        behavior_segment="retry_hostile",
        retry_success_rate=Decimal("3.0"),
        retry_penalty_rate=Decimal("25.0"),
    )

    baseline_result = baseline_strategy.decide_retry(context)
    issuer_aware_result = issuer_aware_strategy.decide_retry(context)

    click.echo("\nBASELINE DECISION:")
    click.echo(f"  Should Retry: {baseline_result.should_retry}")
    click.echo(f"  Delay: {baseline_result.retry_delay_ms}ms")
    click.echo(f"  Reason: {baseline_result.reason.reason_message}")

    click.echo("\nISSUER-AWARE DECISION:")
    click.echo(f"  Should Retry: {issuer_aware_result.should_retry}")
    click.echo(f"  Delay: {issuer_aware_result.retry_delay_ms}ms")
    click.echo(f"  Reason: {issuer_aware_result.reason.reason_message}")
    click.echo(f"  Profile Metrics Used: {issuer_aware_result.reason.profile_metrics}")

    click.echo(f"\n⚠️  DECISIONS DIFFER: {baseline_result.should_retry != issuer_aware_result.should_retry}")
    click.echo("   Baseline would retry (wastes resources)")
    click.echo("   Issuer-aware avoids retry (prevents penalty)")
    click.echo()

    # Test Case 3: Retry Tolerant Issuer
    click.echo("-" * 80)
    click.echo("TEST CASE 3: Retry Tolerant Issuer")
    click.echo("-" * 80)
    click.echo("Profile: retry_success_rate=18%, retry_penalty_rate=7%")

    context = DecisionContext(
        transaction_id=uuid4(),
        amount=Decimal("150.00"),
        currency="USD",
        merchant_id=uuid4(),
        issuer_id=uuid4(),
        issuer_code="TOLERANT_BANK",
        issuer_name="Tolerant Bank",
        attempt_number=1,
        previous_response_code="51",
        previous_decline_type="SOFT",
        issuer_profile_id=uuid4(),
        behavior_segment="retry_tolerant",
        retry_success_rate=Decimal("18.0"),
        retry_penalty_rate=Decimal("7.0"),
    )

    baseline_result = baseline_strategy.decide_retry(context)
    issuer_aware_result = issuer_aware_strategy.decide_retry(context)

    click.echo("\nBASELINE DECISION:")
    click.echo(f"  Should Retry: {baseline_result.should_retry}")
    click.echo(f"  Reason: {baseline_result.reason.reason_message}")

    click.echo("\nISSUER-AWARE DECISION:")
    click.echo(f"  Should Retry: {issuer_aware_result.should_retry}")
    click.echo(f"  Reason: {issuer_aware_result.reason.reason_message}")
    click.echo(f"  Profile Metrics Used: {issuer_aware_result.reason.profile_metrics}")

    click.echo(f"\n✅ DECISIONS SAME: {baseline_result.should_retry == issuer_aware_result.should_retry}")
    click.echo("   Both retry, but issuer-aware has higher confidence")
    click.echo()

    # Test Case 4: Latency Sensitive Issuer
    click.echo("-" * 80)
    click.echo("TEST CASE 4: Latency Sensitive Issuer (Timeout)")
    click.echo("-" * 80)
    click.echo("Profile: timeout_rate=8%, p95_latency=650ms")
    click.echo("Previous Response: Timeout (68)")

    context = DecisionContext(
        transaction_id=uuid4(),
        amount=Decimal("150.00"),
        currency="USD",
        merchant_id=uuid4(),
        issuer_id=uuid4(),
        issuer_code="SLOW_BANK",
        issuer_name="Slow Bank",
        attempt_number=1,
        previous_response_code="68",  # Timeout
        previous_decline_type="SOFT",
        issuer_profile_id=uuid4(),
        behavior_segment="latency_sensitive",
        timeout_rate=Decimal("8.0"),
        p95_latency_ms=650,
    )

    baseline_result = baseline_strategy.decide_retry(context)
    issuer_aware_result = issuer_aware_strategy.decide_retry(context)

    click.echo("\nBASELINE DECISION:")
    click.echo(f"  Should Retry: {baseline_result.should_retry}")
    click.echo(f"  Delay: {baseline_result.retry_delay_ms}ms")
    click.echo(f"  Reason: {baseline_result.reason.reason_message}")

    click.echo("\nISSUER-AWARE DECISION:")
    click.echo(f"  Should Retry: {issuer_aware_result.should_retry}")
    click.echo(f"  Delay: {issuer_aware_result.retry_delay_ms}ms")
    click.echo(f"  Reason: {issuer_aware_result.reason.reason_message}")
    click.echo(f"  Profile Metrics Used: {issuer_aware_result.reason.profile_metrics}")

    click.echo(f"\n⚠️  DELAYS DIFFER: {baseline_result.retry_delay_ms} vs {issuer_aware_result.retry_delay_ms}ms")
    click.echo("   Baseline retries immediately (likely to timeout again)")
    click.echo("   Issuer-aware adds 2s delay (gives issuer time to recover)")
    click.echo()


@cli.command()
def compare_3ds_decisions():
    """
    Compare 3DS decisions for different issuer profiles.

    Shows how fraud sensitivity affects 3DS recommendations.
    """
    click.echo("=" * 80)
    click.echo("DECISION ENGINE COMPARISON: 3DS DECISIONS")
    click.echo("=" * 80)
    click.echo()

    baseline_strategy = BaselineStrategy()
    issuer_aware_strategy = IssuerAwareStrategy()

    # Test Case 1: High fraud sensitivity issuer
    click.echo("-" * 80)
    click.echo("TEST CASE 1: High Fraud Sensitivity Issuer")
    click.echo("-" * 80)
    click.echo("Amount: $250.00")

    context = DecisionContext(
        transaction_id=uuid4(),
        amount=Decimal("250.00"),
        currency="USD",
        merchant_id=uuid4(),
        issuer_id=uuid4(),
        issuer_code="FRAUD_SENSITIVE",
        issuer_name="Fraud Sensitive Bank",
        attempt_number=1,
        issuer_profile_id=uuid4(),
        behavior_segment="high_fraud_sensitivity",
    )

    baseline_result = baseline_strategy.decide_3ds(context)
    issuer_aware_result = issuer_aware_strategy.decide_3ds(context)

    click.echo("\nBASELINE DECISION:")
    click.echo(f"  Use 3DS: {baseline_result.use_3ds}")
    click.echo(f"  Reason: {baseline_result.reason.reason_message}")

    click.echo("\nISSUER-AWARE DECISION:")
    click.echo(f"  Use 3DS: {issuer_aware_result.use_3ds}")
    click.echo(f"  Reason: {issuer_aware_result.reason.reason_message}")

    click.echo(f"\n⚠️  DECISIONS DIFFER: {baseline_result.use_3ds != issuer_aware_result.use_3ds}")
    click.echo("   Baseline never uses 3DS")
    click.echo("   Issuer-aware recommends 3DS for fraud-sensitive issuers")
    click.echo()

    # Test Case 2: High-value transaction with low approval rate
    click.echo("-" * 80)
    click.echo("TEST CASE 2: High-Value Transaction ($1500)")
    click.echo("-" * 80)
    click.echo("Approval rate for $1000+ transactions: 65%")

    context = DecisionContext(
        transaction_id=uuid4(),
        amount=Decimal("1500.00"),
        currency="USD",
        merchant_id=uuid4(),
        issuer_id=uuid4(),
        issuer_code="CONSERVATIVE",
        issuer_name="Conservative Bank",
        attempt_number=1,
        issuer_profile_id=uuid4(),
        behavior_segment="standard",
        approval_rate_for_amount=Decimal("65.0"),
    )

    baseline_result = baseline_strategy.decide_3ds(context)
    issuer_aware_result = issuer_aware_strategy.decide_3ds(context)

    click.echo("\nBASELINE DECISION:")
    click.echo(f"  Use 3DS: {baseline_result.use_3ds}")

    click.echo("\nISSUER-AWARE DECISION:")
    click.echo(f"  Use 3DS: {issuer_aware_result.use_3ds}")
    click.echo(f"  Reason: {issuer_aware_result.reason.reason_message}")
    click.echo(f"  Profile Metrics Used: {issuer_aware_result.reason.profile_metrics}")

    click.echo(f"\n⚠️  DECISIONS DIFFER: {baseline_result.use_3ds != issuer_aware_result.use_3ds}")
    click.echo("   Issuer-aware uses amount-specific approval rate")
    click.echo("   Recommends 3DS for high-value with low approval rate")
    click.echo()


@cli.command()
def show_decision_logging():
    """
    Demonstrate decision logging and explainability.

    Shows how all decisions are logged with full context.
    """
    click.echo("=" * 80)
    click.echo("DECISION LOGGING DEMONSTRATION")
    click.echo("=" * 80)
    click.echo()

    click.echo("Making an issuer-aware retry decision...")
    click.echo()

    strategy = IssuerAwareStrategy()

    context = DecisionContext(
        transaction_id=uuid4(),
        amount=Decimal("150.00"),
        currency="USD",
        merchant_id=uuid4(),
        issuer_id=uuid4(),
        issuer_code="HOSTILE_BANK",
        issuer_name="Hostile Bank",
        attempt_number=2,
        previous_response_code="51",
        previous_decline_type="SOFT",
        issuer_profile_id=uuid4(),
        behavior_segment="retry_hostile",
        retry_success_rate=Decimal("3.0"),
        retry_penalty_rate=Decimal("25.0"),
    )

    result = strategy.decide_retry(context)

    # Show formatted decision
    click.echo(format_decision_for_display(result))

    # Log decision
    logger = DecisionLogger()
    logger.log_decision(context, result)

    click.echo()
    click.echo("✅ Decision logged with full explainability")
    click.echo("   Check application logs for complete JSON log entry")
    click.echo()


if __name__ == "__main__":
    cli()
