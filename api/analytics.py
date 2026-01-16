"""
Analytics API endpoints.

Provides RESTful access to payment metrics and investigation views.
"""

from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from analytics.investigations import InvestigationQueries
from analytics.metrics import (
    AuthorizationMetrics,
    IssuerMetrics,
    MetricsCalculator,
    ResponseCodeMetrics,
)
from analytics.validation import DataValidator, ValidationWarning
from db.session import get_db

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/metrics", response_model=AuthorizationMetrics)
async def get_metrics(
    start_date: Optional[datetime] = Query(None, description="Start date for metrics"),
    end_date: Optional[datetime] = Query(None, description="End date for metrics"),
    db: AsyncSession = Depends(get_db),
):
    """
    Get overall authorization metrics.

    Returns core metrics including approval rate, retry effectiveness, and latency.
    """
    calculator = MetricsCalculator(db)
    return await calculator.get_authorization_metrics(start_date, end_date)


@router.get("/metrics/issuers", response_model=List[IssuerMetrics])
async def get_issuer_metrics(
    start_date: Optional[datetime] = Query(None),
    end_date: Optional[datetime] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """
    Get metrics broken down by issuer.

    Returns approval rates, latency, and timeout counts per issuer.
    """
    calculator = MetricsCalculator(db)
    return await calculator.get_issuer_metrics(start_date, end_date)


@router.get("/metrics/response-codes", response_model=List[ResponseCodeMetrics])
async def get_response_code_metrics(
    start_date: Optional[datetime] = Query(None),
    end_date: Optional[datetime] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """
    Get metrics by response code.

    Shows decline distribution and retry outcomes by response code.
    """
    calculator = MetricsCalculator(db)
    return await calculator.get_response_code_metrics(start_date, end_date)


@router.get("/investigate/approval-drops")
async def investigate_approval_drops(
    hours_back: int = Query(24, description="Hours to analyze"),
    comparison_hours: int = Query(168, description="Hours for baseline comparison"),
    min_drop: float = Query(5.0, description="Minimum drop in percentage points"),
    db: AsyncSession = Depends(get_db),
):
    """
    Find issuers with significant approval rate drops.

    Useful for detecting issuer outages or degradation.
    """
    investigator = InvestigationQueries(db)
    from decimal import Decimal

    return await investigator.find_issuers_with_approval_drops(
        hours_back=hours_back,
        comparison_hours=comparison_hours,
        min_drop_percentage_points=Decimal(str(min_drop)),
    )


@router.get("/investigate/problematic-codes")
async def investigate_problematic_codes(
    hours_back: int = Query(24),
    min_percentage: float = Query(2.0, description="Minimum percentage of declines"),
    db: AsyncSession = Depends(get_db),
):
    """
    Find response codes driving the most declines.

    Answers: "Why are transactions being declined?"
    """
    investigator = InvestigationQueries(db)
    from decimal import Decimal

    return await investigator.find_problematic_response_codes(
        hours_back=hours_back,
        min_percentage=Decimal(str(min_percentage)),
    )


@router.get("/investigate/wasted-retries")
async def investigate_wasted_retries(
    hours_back: int = Query(24),
    min_retry_count: int = Query(5),
    db: AsyncSession = Depends(get_db),
):
    """
    Find retry patterns that never recover.

    Answers: "Which retries are we wasting effort on?"
    """
    investigator = InvestigationQueries(db)
    return await investigator.find_wasted_retry_patterns(
        hours_back=hours_back,
        min_retry_count=min_retry_count,
    )


@router.get("/investigate/latency-anomalies")
async def investigate_latency_anomalies(
    hours_back: int = Query(24),
    comparison_hours: int = Query(168),
    min_increase_pct: float = Query(50.0, description="Minimum latency increase percentage"),
    db: AsyncSession = Depends(get_db),
):
    """
    Find issuers with abnormal latency increases.

    Answers: "Which issuers are suddenly slow?"
    """
    investigator = InvestigationQueries(db)
    from decimal import Decimal

    return await investigator.find_issuer_latency_anomalies(
        hours_back=hours_back,
        comparison_hours=comparison_hours,
        min_increase_pct=Decimal(str(min_increase_pct)),
    )


@router.get("/validation", response_model=List[ValidationWarning])
async def get_validation_warnings(db: AsyncSession = Depends(get_db)):
    """
    Run data validation checks.

    Returns warnings if metrics look suspicious or data quality issues exist.
    """
    validator = DataValidator(db)
    return await validator.validate_all()
