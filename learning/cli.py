"""
CLI for issuer profile learning.

Provides commands to learn profiles, show profiles, and analyze behavior.
"""

import asyncio
import sys
from decimal import Decimal
from typing import Optional
from uuid import UUID

import click
from sqlalchemy import select

from db.models.issuer import Issuer
from db.models.issuer_profile import IssuerProfile
from db.session import get_db_session
from learning.profile_learner import IssuerProfileLearner, get_active_profile
from learning.segmentation import (
    explain_risk_profile,
    explain_segment,
    get_segment_recommendations,
)
from src.core.logging import get_logger, setup_logging

setup_logging()
logger = get_logger(__name__)


@click.group()
def cli():
    """Issuer behavior learning commands."""
    pass


@cli.command()
@click.option(
    "--window-days",
    default=30,
    help="Days of historical data to analyze (default: 30)",
)
@click.option(
    "--exclude-recent-hours",
    default=24,
    help="Hours of recent data to exclude (default: 24)",
)
@click.option(
    "--min-sample-size",
    default=10,
    help="Minimum samples required (default: 10)",
)
def learn_all(window_days: int, exclude_recent_hours: int, min_sample_size: int):
    """Learn profiles for all issuers."""
    click.echo("=" * 80)
    click.echo("ISSUER PROFILE LEARNING")
    click.echo("=" * 80)
    click.echo(f"Window: {window_days} days")
    click.echo(f"Excluding recent: {exclude_recent_hours} hours")
    click.echo(f"Minimum sample size: {min_sample_size}")
    click.echo()

    async def _run():
        async with get_db_session() as session:
            learner = IssuerProfileLearner(session)
            profiles = await learner.learn_all_profiles(
                window_days=window_days,
                exclude_recent_hours=exclude_recent_hours,
                min_sample_size=min_sample_size,
            )

            click.echo()
            click.echo(f"✅ Successfully learned {len(profiles)} issuer profiles")
            click.echo()

            # Print summary
            if profiles:
                click.echo("SUMMARY BY SEGMENT:")
                segments = {}
                for profile in profiles:
                    segment = profile.behavior_segment
                    segments[segment] = segments.get(segment, 0) + 1

                for segment, count in sorted(segments.items()):
                    click.echo(f"  {segment}: {count}")

    asyncio.run(_run())


@cli.command()
@click.argument("issuer_code")
@click.option(
    "--window-days",
    default=30,
    help="Days of historical data to analyze (default: 30)",
)
@click.option(
    "--exclude-recent-hours",
    default=24,
    help="Hours of recent data to exclude (default: 24)",
)
def learn_issuer(issuer_code: str, window_days: int, exclude_recent_hours: int):
    """Learn profile for a specific issuer."""
    click.echo(f"Learning profile for issuer: {issuer_code}")
    click.echo()

    async def _run():
        async with get_db_session() as session:
            # Find issuer
            result = await session.execute(
                select(Issuer).where(Issuer.issuer_code == issuer_code)
            )
            issuer = result.scalar_one_or_none()

            if not issuer:
                click.echo(f"❌ Issuer '{issuer_code}' not found", err=True)
                sys.exit(1)

            # Learn profile
            learner = IssuerProfileLearner(session)
            try:
                profile = await learner.learn_issuer_profile(
                    issuer.id,
                    window_days=window_days,
                    exclude_recent_hours=exclude_recent_hours,
                )

                click.echo("✅ Profile learned successfully")
                click.echo()
                _print_profile(profile, issuer)

            except ValueError as e:
                click.echo(f"❌ Error: {e}", err=True)
                sys.exit(1)

    asyncio.run(_run())


@cli.command()
@click.argument("issuer_code")
def show_profile(issuer_code: str):
    """Show the latest profile for an issuer."""

    async def _run():
        async with get_db_session() as session:
            # Find issuer
            result = await session.execute(
                select(Issuer).where(Issuer.issuer_code == issuer_code)
            )
            issuer = result.scalar_one_or_none()

            if not issuer:
                click.echo(f"❌ Issuer '{issuer_code}' not found", err=True)
                sys.exit(1)

            # Get profile
            profile = await get_active_profile(session, issuer.id)

            if not profile:
                click.echo(
                    f"❌ No profile found for issuer '{issuer_code}'", err=True
                )
                click.echo(
                    f"Run: python -m learning.cli learn-issuer {issuer_code}"
                )
                sys.exit(1)

            _print_profile(profile, issuer)

    asyncio.run(_run())


@cli.command()
def list_profiles():
    """List all issuer profiles with summary statistics."""

    async def _run():
        async with get_db_session() as session:
            # Get all issuers with their latest profiles
            query = """
            SELECT DISTINCT ON (i.issuer_code)
                i.issuer_code,
                i.name,
                ip.behavior_segment,
                ip.risk_profile,
                ip.approval_rate_overall,
                ip.sample_size,
                ip.confidence_score,
                ip.snapshot_timestamp
            FROM issuer i
            LEFT JOIN issuer_profile ip ON ip.issuer_id = i.id
            ORDER BY i.issuer_code, ip.snapshot_timestamp DESC
            """

            result = await session.execute(query)
            rows = result.fetchall()

            if not rows:
                click.echo("No profiles found")
                return

            click.echo("=" * 120)
            click.echo("ISSUER PROFILES")
            click.echo("=" * 120)
            click.echo(
                f"{'Code':<15} {'Name':<30} {'Segment':<20} {'Risk':<15} {'Approval':<10} {'Samples':<10} {'Confidence':<12}"
            )
            click.echo("-" * 120)

            for row in rows:
                code = row.issuer_code
                name = row.name[:28] if row.name else "N/A"
                segment = row.behavior_segment or "N/A"
                risk = row.risk_profile or "N/A"
                approval = (
                    f"{row.approval_rate_overall}%"
                    if row.approval_rate_overall
                    else "N/A"
                )
                samples = f"{row.sample_size:,}" if row.sample_size else "N/A"
                confidence = (
                    f"{row.confidence_score}/100"
                    if row.confidence_score
                    else "N/A"
                )

                click.echo(
                    f"{code:<15} {name:<30} {segment:<20} {risk:<15} {approval:<10} {samples:<10} {confidence:<12}"
                )

            click.echo()

    asyncio.run(_run())


def _print_profile(profile: IssuerProfile, issuer: Issuer):
    """Print detailed profile information."""
    click.echo("=" * 80)
    click.echo(f"ISSUER PROFILE: {issuer.name} ({issuer.issuer_code})")
    click.echo("=" * 80)
    click.echo()

    # Metadata
    click.echo("METADATA:")
    click.echo(f"  Snapshot: {profile.snapshot_timestamp}")
    click.echo(f"  Sample Size: {profile.sample_size:,}")
    click.echo(f"  Days of Data: {profile.days_of_data}")
    click.echo(
        f"  Confidence Score: {profile.confidence_score}/100"
        if profile.confidence_score
        else "  Confidence Score: N/A"
    )
    click.echo()

    # Classification
    click.echo("CLASSIFICATION:")
    click.echo(f"  Behavior Segment: {profile.behavior_segment}")
    click.echo(f"  Risk Profile: {profile.risk_profile}")
    click.echo()
    click.echo(f"  {explain_segment(profile.behavior_segment)}")
    click.echo(f"  {explain_risk_profile(profile.risk_profile)}")
    click.echo()

    # Approval Rates
    click.echo("APPROVAL RATES:")
    click.echo(
        f"  Overall: {profile.approval_rate_overall}%"
        if profile.approval_rate_overall
        else "  Overall: N/A"
    )
    click.echo("  By Amount Band:")
    _print_amount_band(
        "    $0-50", profile.approval_rate_0_50, profile.sample_size_0_50
    )
    _print_amount_band(
        "    $50-200", profile.approval_rate_50_200, profile.sample_size_50_200
    )
    _print_amount_band(
        "    $200-1000",
        profile.approval_rate_200_1000,
        profile.sample_size_200_1000,
    )
    _print_amount_band(
        "    $1000+",
        profile.approval_rate_1000_plus,
        profile.sample_size_1000_plus,
    )
    click.echo()

    # Decline Distribution
    click.echo("DECLINE DISTRIBUTION:")
    _print_metric("  Soft Declines", profile.soft_decline_rate, "%")
    _print_metric("  Hard Declines", profile.hard_decline_rate, "%")
    _print_metric("  Fraud Declines", profile.fraud_decline_rate, "%")
    _print_metric("  NSF Declines", profile.nsf_decline_rate, "%")
    _print_metric("  Limit Declines", profile.limit_decline_rate, "%")
    click.echo()

    # Retry Behavior
    click.echo("RETRY BEHAVIOR:")
    _print_metric("  Retry Success Rate", profile.retry_success_rate, "%")
    _print_metric("  Retry Penalty Rate", profile.retry_penalty_rate, "%")
    _print_metric(
        "  Avg Retries/Transaction", profile.avg_retries_per_transaction, ""
    )
    click.echo(
        f"  Retried Transactions: {profile.retried_transaction_count:,}"
        if profile.retried_transaction_count
        else "  Retried Transactions: N/A"
    )
    click.echo()

    # Latency Profile
    click.echo("LATENCY PROFILE:")
    _print_metric("  Average", profile.avg_latency_ms, "ms")
    _print_metric("  P50", profile.p50_latency_ms, "ms")
    _print_metric("  P95", profile.p95_latency_ms, "ms")
    _print_metric("  P99", profile.p99_latency_ms, "ms")
    _print_metric("  Timeout Rate", profile.timeout_rate, "%")
    _print_metric("  Unavailable Rate", profile.unavailable_rate, "%")
    click.echo()

    # Recommendations
    recommendations = get_segment_recommendations(profile.behavior_segment)
    if recommendations:
        click.echo("RECOMMENDATIONS:")
        for rec in recommendations:
            click.echo(f"  • {rec}")
        click.echo()

    # Notes
    if profile.notes:
        click.echo("NOTES:")
        click.echo(f"  {profile.notes}")
        click.echo()


def _print_amount_band(
    label: str, approval_rate: Optional[Decimal], sample_size: Optional[int]
):
    """Print amount band metric."""
    if approval_rate is not None and sample_size is not None:
        click.echo(f"{label}: {approval_rate}% (n={sample_size:,})")
    else:
        click.echo(f"{label}: N/A")


def _print_metric(label: str, value: Optional[Decimal], unit: str):
    """Print a metric with optional unit."""
    if value is not None:
        click.echo(f"{label}: {value}{unit}")
    else:
        click.echo(f"{label}: N/A")


if __name__ == "__main__":
    cli()
