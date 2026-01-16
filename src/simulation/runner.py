"""
Simulation runner.

Generates and processes payment authorization requests.

Stage 4: Enhanced with retry and routing support.
"""

import random
import uuid
from decimal import Decimal
from typing import Dict, List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Acquirer, Issuer, Merchant
from src.authorization.issuer_config import (
    BALANCED_PROFILE,
    CONSERVATIVE_PROFILE,
    LEGACY_PROFILE,
    PERMISSIVE_PROFILE,
    create_issuer_profile,
)
from src.authorization.issuer_engine import IssuerDecisionEngine
from src.authorization.models import AuthorizationRequest
from src.authorization.pipeline import AuthorizationPipeline
from src.authorization.retry import RetryPolicy
from src.authorization.routing import AcquirerRouter
from src.core.logging import get_logger
from src.simulation.seed_data import get_acquirer_profiles

logger = get_logger(__name__)


class SimulationConfig:
    """Configuration for simulation run."""

    def __init__(
        self,
        num_transactions: int = 100,
        min_amount: Decimal = Decimal("10.00"),
        max_amount: Decimal = Decimal("500.00"),
        currencies: List[str] = None,
        countries: List[str] = None,
        issuer_approval_rates: Dict[str, float] = None,
    ):
        """
        Initialize simulation configuration.

        Args:
            num_transactions: Number of transactions to generate
            min_amount: Minimum transaction amount
            max_amount: Maximum transaction amount
            currencies: List of currencies to use (defaults to USD, EUR, GBP)
            countries: List of countries to use (defaults to US, GB, DE, FR)
            issuer_approval_rates: Map of issuer_code -> approval rate
        """
        self.num_transactions = num_transactions
        self.min_amount = min_amount
        self.max_amount = max_amount
        self.currencies = currencies or ["USD", "EUR", "GBP"]
        self.countries = countries or ["US", "GB", "DE", "FR"]

        # Default approval rates by issuer code
        self.issuer_approval_rates = issuer_approval_rates or {
            "CHASE_US": 0.85,
            "BOA_US": 0.82,
            "WELLS_US": 0.75,
            "CITI_US": 0.78,
            "CAPITAL_ONE_US": 0.68,
            "BARCLAYS_UK": 0.72,
            "HSBC_GB": 0.80,
        }


class SimulationRunner:
    """
    Simulation runner.

    Generates synthetic transactions and processes them through
    the authorization pipeline.
    """

    def __init__(
        self,
        config: SimulationConfig,
        db_session: AsyncSession,
    ):
        """
        Initialize simulation runner.

        Args:
            config: Simulation configuration
            db_session: Database session
        """
        self.config = config
        self.db_session = db_session
        logger.info(
            f"Simulation runner initialized for {config.num_transactions} transactions"
        )

    async def run(self) -> Dict:
        """
        Run the simulation.

        Generates transactions and processes them through the pipeline.

        Stage 4: Enhanced with retry and routing.

        Returns:
            Summary statistics of the simulation run
        """
        logger.info("Starting simulation...")

        # Get reference data
        merchants = await self._get_merchants()
        issuers = await self._get_issuers()
        acquirers = await self._get_acquirers()

        if not merchants or not issuers:
            raise ValueError(
                "No merchants or issuers found. Run seed_reference_data first."
            )

        # Build issuer behavior profiles (issuer_id -> IssuerBehaviorProfile)
        # Stage 3+: Use realistic behavior profiles instead of simple approval rates
        issuer_profiles = {}
        for issuer in issuers:
            approval_rate = self.config.issuer_approval_rates.get(
                issuer.issuer_code, 0.75
            )

            # Select profile template based on issuer characteristics
            if "CAPITAL_ONE" in issuer.issuer_code:
                profile_template = CONSERVATIVE_PROFILE
            elif "WELLS" in issuer.issuer_code:
                profile_template = LEGACY_PROFILE
            elif "CHASE" in issuer.issuer_code or "HSBC" in issuer.issuer_code:
                profile_template = PERMISSIVE_PROFILE
            else:
                profile_template = BALANCED_PROFILE

            issuer_profiles[issuer.id] = create_issuer_profile(
                issuer_id=issuer.id,
                issuer_code=issuer.issuer_code,
                approval_rate=approval_rate,
                profile_template=profile_template,
            )

        # Initialize issuer engine
        issuer_engine = IssuerDecisionEngine(issuer_profiles)

        # Initialize retry policy (Stage 4)
        retry_policy = RetryPolicy()

        # Initialize acquirer router (Stage 4)
        acquirer_router = None
        if acquirers:
            acquirer_profiles = get_acquirer_profiles(acquirers)
            acquirer_router = AcquirerRouter(acquirer_profiles)
            logger.info(
                f"Acquirer routing enabled with {len(acquirer_profiles)} acquirers"
            )

        # Initialize pipeline with retry and routing
        pipeline = AuthorizationPipeline(
            issuer_engine, self.db_session, retry_policy, acquirer_router
        )

        # Generate and process transactions
        results = {
            "total": 0,
            "approved": 0,
            "declined": 0,
            "soft_declines": 0,
            "hard_declines": 0,
            "errors": 0,
        }

        for i in range(self.config.num_transactions):
            try:
                # Generate random transaction
                request = self._generate_transaction(merchants)

                # Process through pipeline
                response = await pipeline.authorize(request)

                # Update stats
                results["total"] += 1
                if response.approved:
                    results["approved"] += 1
                else:
                    results["declined"] += 1
                    if response.decline_type == "soft_decline":
                        results["soft_declines"] += 1
                    elif response.decline_type == "hard_decline":
                        results["hard_declines"] += 1

                if (i + 1) % 10 == 0:
                    logger.info(f"Processed {i + 1}/{self.config.num_transactions} transactions")

            except Exception as e:
                logger.error(f"Error processing transaction: {e}", exc_info=True)
                results["errors"] += 1
                await self.db_session.rollback()

        # Calculate approval rate
        if results["total"] > 0:
            results["approval_rate"] = round(
                results["approved"] / results["total"] * 100, 2
            )
        else:
            results["approval_rate"] = 0.0

        logger.info(
            f"Simulation completed. Processed {results['total']} transactions. "
            f"Approval rate: {results['approval_rate']}%"
        )

        return results

    def _generate_transaction(self, merchants: List[Merchant]) -> AuthorizationRequest:
        """
        Generate a random transaction request.

        Args:
            merchants: List of available merchants

        Returns:
            Random authorization request
        """
        merchant = random.choice(merchants)

        # Generate random amount
        amount = Decimal(
            str(
                round(
                    random.uniform(
                        float(self.config.min_amount),
                        float(self.config.max_amount),
                    ),
                    2,
                )
            )
        )

        # Random currency and country
        currency = random.choice(self.config.currencies)
        country = random.choice(self.config.countries)

        # Generate card details
        # First digit determines network: 4=Visa, 5=MC, 3=Amex, 6=Discover
        first_digit = random.choice(["4", "5", "3", "6"])
        card_bin = first_digit + "".join([str(random.randint(0, 9)) for _ in range(5)])
        card_last4 = "".join([str(random.randint(0, 9)) for _ in range(4)])

        return AuthorizationRequest(
            transaction_id=uuid.uuid4(),
            trace_id=uuid.uuid4(),
            merchant_id=merchant.id,
            card_bin=card_bin,
            card_last4=card_last4,
            amount=amount,
            currency=currency,
            customer_country=country,
            mcc=merchant.mcc,
        )

    async def _get_merchants(self) -> List[Merchant]:
        """Get all merchants from database."""
        result = await self.db_session.execute(select(Merchant))
        merchants = result.scalars().all()
        for merchant in merchants:
            self.db_session.expunge(merchant)
        return merchants

    async def _get_issuers(self) -> List[Issuer]:
        """Get all issuers from database."""
        result = await self.db_session.execute(select(Issuer))
        issuers = result.scalars().all()
        for issuer in issuers:
            self.db_session.expunge(issuer)
        return issuers

    async def _get_acquirers(self) -> List[Acquirer]:
        """Get all acquirers from database."""
        result = await self.db_session.execute(select(Acquirer))
        acquirers = result.scalars().all()
        for acquirer in acquirers:
            self.db_session.expunge(acquirer)
        return acquirers
