"""
Evaluation framework for comparing baseline vs issuer-aware strategies.

Supports two evaluation modes:
1. Time-based split - Compare before/after periods
2. Holdout groups - Compare treatment vs control issuers
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from typing import Optional
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from db.models.issuer import Issuer
from src.core.logging import get_logger

logger = get_logger(__name__)


class EvaluationMode(str, Enum):
    """Evaluation methodology."""

    TIME_BASED = "time_based"  # Before/after comparison
    HOLDOUT = "holdout"  # Treatment vs control groups


@dataclass
class EvaluationConfig:
    """
    Configuration for evaluation.

    Defines how to split data for comparison.
    """

    mode: EvaluationMode

    # Time-based split parameters
    baseline_start: Optional[datetime] = None
    baseline_end: Optional[datetime] = None
    treatment_start: Optional[datetime] = None
    treatment_end: Optional[datetime] = None

    # Holdout parameters
    treatment_issuer_ids: Optional[list[UUID]] = None
    control_issuer_ids: Optional[list[UUID]] = None

    # Filters
    min_transaction_count: int = 100  # Minimum transactions for inclusion

    def validate(self) -> None:
        """Validate configuration."""
        if self.mode == EvaluationMode.TIME_BASED:
            if not all(
                [
                    self.baseline_start,
                    self.baseline_end,
                    self.treatment_start,
                    self.treatment_end,
                ]
            ):
                raise ValueError(
                    "Time-based mode requires all date parameters"
                )

            # Ensure no overlap
            if self.baseline_end >= self.treatment_start:
                raise ValueError(
                    "Baseline and treatment periods must not overlap"
                )

        elif self.mode == EvaluationMode.HOLDOUT:
            if not self.treatment_issuer_ids or not self.control_issuer_ids:
                raise ValueError(
                    "Holdout mode requires treatment and control issuer IDs"
                )

            # Ensure no overlap
            treatment_set = set(self.treatment_issuer_ids)
            control_set = set(self.control_issuer_ids)
            if treatment_set & control_set:
                raise ValueError(
                    "Treatment and control groups must not overlap"
                )


class EvaluationFramework:
    """
    Framework for evaluating strategy impact.

    Compares baseline (global rules) vs issuer-aware (profile-based) strategies.
    """

    def __init__(self, session: AsyncSession, config: EvaluationConfig):
        """
        Initialize framework.

        Args:
            session: Database session
            config: Evaluation configuration
        """
        self.session = session
        self.config = config
        self.config.validate()

    async def get_baseline_data(self) -> dict:
        """
        Get baseline (control) data.

        Returns:
            Dict with transaction counts and metadata
        """
        if self.config.mode == EvaluationMode.TIME_BASED:
            return await self._get_time_based_baseline()
        else:
            return await self._get_holdout_baseline()

    async def get_treatment_data(self) -> dict:
        """
        Get treatment (issuer-aware) data.

        Returns:
            Dict with transaction counts and metadata
        """
        if self.config.mode == EvaluationMode.TIME_BASED:
            return await self._get_time_based_treatment()
        else:
            return await self._get_holdout_treatment()

    async def _get_time_based_baseline(self) -> dict:
        """
        Get baseline period data.

        Time-based evaluation:
        - Baseline period: Uses global rules
        - Treatment period: Uses issuer-aware rules
        - Same issuers, different time periods
        """
        query = text(
            """
            SELECT
                COUNT(DISTINCT t.id) as transaction_count,
                COUNT(DISTINCT a.id) as attempt_count,
                COUNT(DISTINCT CASE WHEN r.approved THEN t.id END) as approved_count,
                COUNT(DISTINCT a.issuer_id) as issuer_count,
                MIN(t.created_at) as period_start,
                MAX(t.created_at) as period_end
            FROM transaction t
            JOIN authorization_attempt a ON a.transaction_id = t.id
            JOIN authorization_result r ON r.authorization_attempt_id = a.id
            WHERE t.created_at >= :start_date
              AND t.created_at < :end_date
        """
        )

        result = await self.session.execute(
            query,
            {
                "start_date": self.config.baseline_start,
                "end_date": self.config.baseline_end,
            },
        )
        row = result.fetchone()

        return {
            "transaction_count": row.transaction_count,
            "attempt_count": row.attempt_count,
            "approved_count": row.approved_count,
            "issuer_count": row.issuer_count,
            "period_start": row.period_start,
            "period_end": row.period_end,
            "mode": "time_based_baseline",
        }

    async def _get_time_based_treatment(self) -> dict:
        """Get treatment period data."""
        query = text(
            """
            SELECT
                COUNT(DISTINCT t.id) as transaction_count,
                COUNT(DISTINCT a.id) as attempt_count,
                COUNT(DISTINCT CASE WHEN r.approved THEN t.id END) as approved_count,
                COUNT(DISTINCT a.issuer_id) as issuer_count,
                MIN(t.created_at) as period_start,
                MAX(t.created_at) as period_end
            FROM transaction t
            JOIN authorization_attempt a ON a.transaction_id = t.id
            JOIN authorization_result r ON r.authorization_attempt_id = a.id
            WHERE t.created_at >= :start_date
              AND t.created_at < :end_date
        """
        )

        result = await self.session.execute(
            query,
            {
                "start_date": self.config.treatment_start,
                "end_date": self.config.treatment_end,
            },
        )
        row = result.fetchone()

        return {
            "transaction_count": row.transaction_count,
            "attempt_count": row.attempt_count,
            "approved_count": row.approved_count,
            "issuer_count": row.issuer_count,
            "period_start": row.period_start,
            "period_end": row.period_end,
            "mode": "time_based_treatment",
        }

    async def _get_holdout_baseline(self) -> dict:
        """
        Get control group data.

        Holdout evaluation:
        - Control issuers: Use global rules
        - Treatment issuers: Use issuer-aware rules
        - Same time period, different issuers
        """
        issuer_ids_str = ", ".join(
            f"'{str(id)}'" for id in self.config.control_issuer_ids
        )

        query = text(
            f"""
            SELECT
                COUNT(DISTINCT t.id) as transaction_count,
                COUNT(DISTINCT a.id) as attempt_count,
                COUNT(DISTINCT CASE WHEN r.approved THEN t.id END) as approved_count,
                COUNT(DISTINCT a.issuer_id) as issuer_count,
                MIN(t.created_at) as period_start,
                MAX(t.created_at) as period_end
            FROM transaction t
            JOIN authorization_attempt a ON a.transaction_id = t.id
            JOIN authorization_result r ON r.authorization_attempt_id = a.id
            WHERE a.issuer_id IN ({issuer_ids_str})
        """
        )

        result = await self.session.execute(query)
        row = result.fetchone()

        return {
            "transaction_count": row.transaction_count,
            "attempt_count": row.attempt_count,
            "approved_count": row.approved_count,
            "issuer_count": row.issuer_count,
            "issuer_ids": self.config.control_issuer_ids,
            "period_start": row.period_start,
            "period_end": row.period_end,
            "mode": "holdout_control",
        }

    async def _get_holdout_treatment(self) -> dict:
        """Get treatment group data."""
        issuer_ids_str = ", ".join(
            f"'{str(id)}'" for id in self.config.treatment_issuer_ids
        )

        query = text(
            f"""
            SELECT
                COUNT(DISTINCT t.id) as transaction_count,
                COUNT(DISTINCT a.id) as attempt_count,
                COUNT(DISTINCT CASE WHEN r.approved THEN t.id END) as approved_count,
                COUNT(DISTINCT a.issuer_id) as issuer_count,
                MIN(t.created_at) as period_start,
                MAX(t.created_at) as period_end
            FROM transaction t
            JOIN authorization_attempt a ON a.transaction_id = t.id
            JOIN authorization_result r ON r.authorization_attempt_id = a.id
            WHERE a.issuer_id IN ({issuer_ids_str})
        """
        )

        result = await self.session.execute(query)
        row = result.fetchone()

        return {
            "transaction_count": row.transaction_count,
            "attempt_count": row.attempt_count,
            "approved_count": row.approved_count,
            "issuer_count": row.issuer_count,
            "issuer_ids": self.config.treatment_issuer_ids,
            "period_start": row.period_start,
            "period_end": row.period_end,
            "mode": "holdout_treatment",
        }

    async def create_time_based_config(
        self,
        baseline_days: int = 30,
        treatment_days: int = 30,
        gap_days: int = 1,
    ) -> EvaluationConfig:
        """
        Create time-based evaluation config from database data.

        Args:
            baseline_days: Days for baseline period
            treatment_days: Days for treatment period
            gap_days: Gap between periods (avoid boundary effects)

        Returns:
            EvaluationConfig
        """
        # Get earliest and latest transaction dates
        query = text(
            """
            SELECT
                MIN(created_at) as earliest,
                MAX(created_at) as latest
            FROM transaction
        """
        )

        result = await self.session.execute(query)
        row = result.fetchone()

        if not row or not row.earliest:
            raise ValueError("No transactions found in database")

        # Calculate dates
        latest = row.latest
        treatment_end = latest
        treatment_start = treatment_end - timedelta(days=treatment_days)
        baseline_end = treatment_start - timedelta(days=gap_days)
        baseline_start = baseline_end - timedelta(days=baseline_days)

        logger.info(
            f"Created time-based config: "
            f"baseline={baseline_start} to {baseline_end}, "
            f"treatment={treatment_start} to {treatment_end}"
        )

        return EvaluationConfig(
            mode=EvaluationMode.TIME_BASED,
            baseline_start=baseline_start,
            baseline_end=baseline_end,
            treatment_start=treatment_start,
            treatment_end=treatment_end,
        )

    async def create_holdout_config(
        self, treatment_pct: float = 0.5
    ) -> EvaluationConfig:
        """
        Create holdout evaluation config by splitting issuers.

        Args:
            treatment_pct: Percentage of issuers in treatment group (0-1)

        Returns:
            EvaluationConfig
        """
        # Get all issuers with sufficient volume
        query = text(
            """
            SELECT
                a.issuer_id,
                COUNT(DISTINCT t.id) as transaction_count
            FROM transaction t
            JOIN authorization_attempt a ON a.transaction_id = t.id
            GROUP BY a.issuer_id
            HAVING COUNT(DISTINCT t.id) >= :min_count
            ORDER BY a.issuer_id
        """
        )

        result = await self.session.execute(
            query, {"min_count": self.config.min_transaction_count}
        )
        issuers = [row.issuer_id for row in result]

        if len(issuers) < 2:
            raise ValueError(
                f"Need at least 2 issuers with >{self.config.min_transaction_count} transactions"
            )

        # Split into treatment and control
        split_point = int(len(issuers) * treatment_pct)
        treatment_issuers = issuers[:split_point]
        control_issuers = issuers[split_point:]

        logger.info(
            f"Created holdout config: "
            f"{len(treatment_issuers)} treatment, {len(control_issuers)} control"
        )

        return EvaluationConfig(
            mode=EvaluationMode.HOLDOUT,
            treatment_issuer_ids=treatment_issuers,
            control_issuer_ids=control_issuers,
            min_transaction_count=self.config.min_transaction_count,
        )
