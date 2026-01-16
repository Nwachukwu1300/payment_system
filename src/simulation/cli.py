"""
CLI for running payment authorization simulations.
"""

import asyncio
import logging
import sys
from decimal import Decimal

from sqlalchemy import select

from db.models import AuthorizationAttempt, AuthorizationResult
from db.models.enums import DeclineType
from db.session import close_db, get_session_factory, init_db
from src.core.config import get_settings
from src.core.logging import get_logger, setup_logging
from src.simulation.runner import SimulationConfig, SimulationRunner
from src.simulation.seed_data import seed_reference_data

# Setup logging
setup_logging()
logger = get_logger(__name__)


async def _print_declines(session_factory) -> None:
    """Print all declines grouped by soft vs hard."""
    async with session_factory() as session:
        result = await session.execute(
            select(
                AuthorizationAttempt.transaction_id,
                AuthorizationAttempt.attempt_number,
                AuthorizationAttempt.amount,
                AuthorizationAttempt.currency,
                AuthorizationResult.response_code,
                AuthorizationResult.decline_reason,
                AuthorizationResult.decline_type,
            ).join(
                AuthorizationAttempt,
                AuthorizationResult.authorization_attempt_id == AuthorizationAttempt.id,
            )
            .where(AuthorizationResult.approved.is_(False))
            .order_by(AuthorizationResult.decline_type, AuthorizationResult.created_at)
        )
        rows = result.all()

    soft = [row for row in rows if row.decline_type == DeclineType.SOFT_DECLINE]
    hard = [row for row in rows if row.decline_type == DeclineType.HARD_DECLINE]

    print("\nDeclines (soft)")
    if not soft:
        print("  (none)")
    for row in soft:
        print(
            f"  txn={row.transaction_id} attempt={row.attempt_number} "
            f"amount={row.amount} {row.currency} code={row.response_code} "
            f"reason={row.decline_reason or 'n/a'}"
        )

    print("\nDeclines (hard)")
    if not hard:
        print("  (none)")
    for row in hard:
        print(
            f"  txn={row.transaction_id} attempt={row.attempt_number} "
            f"amount={row.amount} {row.currency} code={row.response_code} "
            f"reason={row.decline_reason or 'n/a'}"
        )


async def run_simulation(
    num_transactions: int = 100, quiet: bool = False, show_declines: bool = False
):
    """
    Run payment authorization simulation.

    Args:
        num_transactions: Number of transactions to simulate
    """
    logger.info("=" * 60)
    logger.info("Payment Authorization Simulation")
    logger.info("=" * 60)

    # Initialize database
    await init_db()

    # Get session factory
    session_factory = get_session_factory()

    try:
        # Seed reference data
        async with session_factory() as session:
            logger.info("Seeding reference data...")
            references = await seed_reference_data(session)
            await session.commit()
            logger.info(
                f"Loaded {len(references['merchants'])} merchants, "
                f"{len(references['issuers'])} issuers, "
                f"{len(references['networks'])} networks, "
                f"{len(references['acquirers'])} acquirers"
            )

        # Run simulation
        async with session_factory() as session:
            config = SimulationConfig(
                num_transactions=num_transactions,
                min_amount=Decimal("10.00"),
                max_amount=Decimal("500.00"),
            )

            runner = SimulationRunner(config, session)
            results = await runner.run()

        # Print results
        if quiet:
            print("=" * 60)
            print("Simulation Results")
            print("=" * 60)
            print(f"Total transactions:  {results['total']}")
            print(f"Approved:            {results['approved']}")
            print(f"Declined:            {results['declined']}")
            print(f"  - Soft declines:   {results['soft_declines']}")
            print(f"  - Hard declines:   {results['hard_declines']}")
            print(f"Errors:              {results['errors']}")
            print(f"Approval rate:       {results['approval_rate']}%")
            print("=" * 60)
        else:
            logger.info("=" * 60)
            logger.info("Simulation Results")
            logger.info("=" * 60)
            logger.info(f"Total transactions:  {results['total']}")
            logger.info(f"Approved:            {results['approved']}")
            logger.info(f"Declined:            {results['declined']}")
            logger.info(f"  - Soft declines:   {results['soft_declines']}")
            logger.info(f"  - Hard declines:   {results['hard_declines']}")
            logger.info(f"Errors:              {results['errors']}")
            logger.info(f"Approval rate:       {results['approval_rate']}%")
            logger.info("=" * 60)

        if show_declines:
            await _print_declines(session_factory)

    finally:
        await close_db()


def main():
    """Main CLI entry point."""
    # Parse command line arguments
    args = sys.argv[1:]
    quiet = False
    show_declines = False
    if "-q" in args or "--quiet" in args:
        quiet = True
        args = [arg for arg in args if arg not in ("-q", "--quiet")]
    if "-d" in args or "--declines" in args:
        show_declines = True
        args = [arg for arg in args if arg not in ("-d", "--declines")]
        if not quiet:
            quiet = True

    num_transactions = 100
    if len(args) > 1:
        print(
            "Usage: python -m src.simulation.cli [num_transactions] [--quiet] [--declines]"
        )
        sys.exit(1)
    if len(args) == 1:
        try:
            num_transactions = int(args[0])
        except ValueError:
            print(f"Invalid number: {args[0]}")
            print(
                "Usage: python -m src.simulation.cli [num_transactions] [--quiet] [--declines]"
            )
            sys.exit(1)

    if quiet:
        logging.disable(logging.CRITICAL)

    # Run simulation
    asyncio.run(
        run_simulation(
            num_transactions, quiet=quiet, show_declines=show_declines
        )
    )


if __name__ == "__main__":
    main()
