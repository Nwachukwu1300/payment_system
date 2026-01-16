"""
Seed data for reference entities.

Creates merchants, issuers, card networks, and acquirers for simulation.
"""

import uuid
from typing import List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Acquirer, CardNetwork, Issuer, Merchant, NetworkCode
from src.authorization.routing import AcquirerCharacteristics, create_default_acquirer_profiles
from src.core.logging import get_logger

logger = get_logger(__name__)


async def seed_reference_data(db_session: AsyncSession) -> dict:
    """
    Seed reference data for simulation.

    Creates:
    - Card networks (Visa, Mastercard, Amex, Discover)
    - Issuers (various banks with different approval rates)
    - Merchants (various business types)
    - Acquirers (payment processors)

    Args:
        db_session: Database session

    Returns:
        Dictionary with created entity IDs
    """
    logger.info("Seeding reference data...")

    # Check if data already exists
    existing_networks = await db_session.execute(select(CardNetwork))
    if existing_networks.scalars().first():
        logger.info("Reference data already exists, skipping seed")
        return await _get_existing_references(db_session)

    # Create card networks
    networks = await _create_networks(db_session)

    # Create issuers
    issuers = await _create_issuers(db_session)

    # Create merchants
    merchants = await _create_merchants(db_session)

    # Create acquirers
    acquirers = await _create_acquirers(db_session)

    await db_session.commit()

    logger.info(
        f"Seeded {len(networks)} networks, {len(issuers)} issuers, "
        f"{len(merchants)} merchants, {len(acquirers)} acquirers"
    )

    return {
        "networks": networks,
        "issuers": issuers,
        "merchants": merchants,
        "acquirers": acquirers,
    }


async def _create_networks(db_session: AsyncSession) -> list[CardNetwork]:
    """Create card networks."""
    networks = [
        CardNetwork(
            id=uuid.uuid4(),
            network_code=NetworkCode.VISA,
            name="Visa Inc.",
        ),
        CardNetwork(
            id=uuid.uuid4(),
            network_code=NetworkCode.MASTERCARD,
            name="Mastercard",
        ),
        CardNetwork(
            id=uuid.uuid4(),
            network_code=NetworkCode.AMEX,
            name="American Express",
        ),
        CardNetwork(
            id=uuid.uuid4(),
            network_code=NetworkCode.DISCOVER,
            name="Discover Financial Services",
        ),
    ]

    for network in networks:
        db_session.add(network)

    await db_session.flush()
    return networks


async def _create_issuers(db_session: AsyncSession) -> list[Issuer]:
    """Create issuers with various approval rate profiles."""
    issuers = [
        # High approval rate issuers
        Issuer(
            id=uuid.uuid4(),
            issuer_code="CHASE_US",
            name="Chase Bank USA",
            country="US",
            bin_ranges=["400000-499999"],
            notes="High approval rate (85%), US market leader",
        ),
        Issuer(
            id=uuid.uuid4(),
            issuer_code="BOA_US",
            name="Bank of America",
            country="US",
            bin_ranges=["510000-559999"],
            notes="High approval rate (82%), strict fraud controls",
        ),
        # Medium approval rate issuers
        Issuer(
            id=uuid.uuid4(),
            issuer_code="WELLS_US",
            name="Wells Fargo",
            country="US",
            bin_ranges=["520000-529999"],
            notes="Medium approval rate (75%), conservative",
        ),
        Issuer(
            id=uuid.uuid4(),
            issuer_code="CITI_US",
            name="Citibank",
            country="US",
            bin_ranges=["530000-539999"],
            notes="Medium approval rate (78%)",
        ),
        # Lower approval rate issuers
        Issuer(
            id=uuid.uuid4(),
            issuer_code="CAPITAL_ONE_US",
            name="Capital One",
            country="US",
            bin_ranges=["540000-549999"],
            notes="Lower approval rate (68%), aggressive fraud detection",
        ),
        # International issuers
        Issuer(
            id=uuid.uuid4(),
            issuer_code="BARCLAYS_UK",
            name="Barclays Bank UK",
            country="GB",
            bin_ranges=["450000-459999"],
            notes="Medium approval rate (72%), UK based",
        ),
        Issuer(
            id=uuid.uuid4(),
            issuer_code="HSBC_GB",
            name="HSBC UK",
            country="GB",
            bin_ranges=["460000-469999"],
            notes="High approval rate (80%), international",
        ),
    ]

    for issuer in issuers:
        db_session.add(issuer)

    await db_session.flush()
    return issuers


async def _create_merchants(db_session: AsyncSession) -> list[Merchant]:
    """Create merchants across various categories."""
    merchants = [
        Merchant(
            id=uuid.uuid4(),
            merchant_code="MERCHANT_001",
            name="Global E-commerce Store",
            country="US",
            mcc="5999",  # Miscellaneous retail
        ),
        Merchant(
            id=uuid.uuid4(),
            merchant_code="MERCHANT_002",
            name="Premium Fashion Boutique",
            country="US",
            mcc="5651",  # Family clothing stores
        ),
        Merchant(
            id=uuid.uuid4(),
            merchant_code="MERCHANT_003",
            name="Tech Gadgets Online",
            country="US",
            mcc="5732",  # Electronics stores
        ),
        Merchant(
            id=uuid.uuid4(),
            merchant_code="MERCHANT_004",
            name="Grocery Supermarket",
            country="US",
            mcc="5411",  # Grocery stores
        ),
        Merchant(
            id=uuid.uuid4(),
            merchant_code="MERCHANT_005",
            name="Restaurant Chain",
            country="US",
            mcc="5812",  # Restaurants
        ),
    ]

    for merchant in merchants:
        db_session.add(merchant)

    await db_session.flush()
    return merchants


async def _create_acquirers(db_session: AsyncSession) -> list[Acquirer]:
    """Create acquirers (payment processors)."""
    acquirers = [
        Acquirer(
            id=uuid.uuid4(),
            acquirer_code="ACQ_STRIPE",
            name="Stripe Payments",
            country="US",
        ),
        Acquirer(
            id=uuid.uuid4(),
            acquirer_code="ACQ_ADYEN",
            name="Adyen",
            country="NL",
        ),
        Acquirer(
            id=uuid.uuid4(),
            acquirer_code="ACQ_WORLDPAY",
            name="Worldpay",
            country="US",
        ),
    ]

    for acquirer in acquirers:
        db_session.add(acquirer)

    await db_session.flush()
    return acquirers


async def _get_existing_references(db_session: AsyncSession) -> dict:
    """Get existing reference data IDs."""
    networks = (await db_session.execute(select(CardNetwork))).scalars().all()
    issuers = (await db_session.execute(select(Issuer))).scalars().all()
    merchants = (await db_session.execute(select(Merchant))).scalars().all()
    acquirers = (await db_session.execute(select(Acquirer))).scalars().all()

    return {
        "networks": list(networks),
        "issuers": list(issuers),
        "merchants": list(merchants),
        "acquirers": list(acquirers),
    }


def get_acquirer_profiles(acquirers: List[Acquirer]) -> List[AcquirerCharacteristics]:
    """
    Create acquirer performance profiles for routing.

    Stage 4: Creates baseline acquirer characteristics for routing decisions.

    Args:
        acquirers: List of Acquirer entities

    Returns:
        List of AcquirerCharacteristics with performance profiles
    """
    # Build list of (acquirer_id, acquirer_code, country) tuples
    acquirer_list = [(acq.id, acq.acquirer_code, acq.country) for acq in acquirers]

    # Use default profile creator from routing module
    profiles = create_default_acquirer_profiles(acquirer_list)

    logger.info(
        f"Created {len(profiles)} acquirer profiles",
        extra={
            "primary": profiles[0].acquirer_code if profiles else None,
            "fallbacks": [p.acquirer_code for p in profiles[1:]] if len(profiles) > 1 else [],
        },
    )

    return profiles
