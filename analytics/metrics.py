"""
Core payment metrics definitions and calculations.

This module defines canonical metrics used across the payment authorization platform.
These metrics are designed for operational investigation, not vanity dashboards.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Dict, List, Optional

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass
class AuthorizationMetrics:
    """
    Core authorization metrics.

    These are the fundamental metrics that payment teams monitor.
    """

    # Volume
    total_transactions: int
    total_attempts: int

    # Approval
    approved_transactions: int
    approval_rate: Decimal  # Percentage

    # Declines
    declined_transactions: int
    soft_declines: int
    hard_declines: int

    # Retries
    transactions_with_retries: int
    total_retries: int
    retry_rate: Decimal  # Percentage of transactions that retry

    # Retry effectiveness
    recovered_by_retry: int  # Declined on first attempt, approved on retry
    retry_recovery_rate: Decimal  # Percentage of declined txns recovered by retry
    wasted_retries: int  # Retries that still resulted in decline
    wasted_retry_rate: Decimal  # Percentage of retries that were wasted

    # Latency
    avg_latency_ms: int
    p50_latency_ms: Optional[int] = None
    p95_latency_ms: Optional[int] = None
    p99_latency_ms: Optional[int] = None


@dataclass
class IssuerMetrics:
    """Metrics broken down by issuer."""

    issuer_id: str
    issuer_code: str
    issuer_name: str

    total_attempts: int
    approved: int
    declined: int
    approval_rate: Decimal

    avg_latency_ms: int
    timeout_count: int
    unavailable_count: int


@dataclass
class ResponseCodeMetrics:
    """Metrics by response code."""

    response_code: str
    decline_type: str
    count: int
    percentage: Decimal

    # Retry outcomes for this response code
    retried_count: int
    retry_success_count: int
    retry_success_rate: Optional[Decimal] = None


class MetricsCalculator:
    """
    Calculates canonical payment metrics from database.

    All metrics are calculated using consistent, tested SQL queries.
    """

    def __init__(self, db_session: AsyncSession):
        self.db_session = db_session

    async def get_authorization_metrics(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> AuthorizationMetrics:
        """
        Calculate overall authorization metrics.

        Args:
            start_date: Optional start date filter
            end_date: Optional end date filter

        Returns:
            AuthorizationMetrics with all core metrics
        """
        # Build time filter
        time_filter = ""
        params = {}
        if start_date:
            time_filter += " AND t.created_at >= :start_date"
            params["start_date"] = start_date
        if end_date:
            time_filter += " AND t.created_at < :end_date"
            params["end_date"] = end_date

        # Calculate core metrics
        query = text(f"""
            WITH transaction_summary AS (
                SELECT
                    t.id as transaction_id,
                    COUNT(a.id) as attempt_count,
                    BOOL_OR(r.approved) as eventually_approved,
                    MAX(CASE WHEN a.attempt_number = 1 AND r.approved THEN 1 ELSE 0 END) as first_approved,
                    SUM(CASE WHEN a.is_retry THEN 1 ELSE 0 END) as retry_count,
                    AVG(r.latency_ms) as avg_latency
                FROM transaction t
                JOIN authorization_attempt a ON a.transaction_id = t.id
                JOIN authorization_result r ON r.authorization_attempt_id = a.id
                WHERE 1=1 {time_filter}
                GROUP BY t.id
            ),
            decline_summary AS (
                SELECT
                    SUM(CASE WHEN r.decline_type::text = 'soft_decline' THEN 1 ELSE 0 END) as soft_declines,
                    SUM(CASE WHEN r.decline_type::text = 'hard_decline' THEN 1 ELSE 0 END) as hard_declines
                FROM transaction t
                JOIN authorization_attempt a ON a.transaction_id = t.id
                JOIN authorization_result r ON r.authorization_attempt_id = a.id
                WHERE NOT r.approved {time_filter}
            )
            SELECT
                COUNT(*) as total_transactions,
                SUM(attempt_count) as total_attempts,
                SUM(CASE WHEN eventually_approved THEN 1 ELSE 0 END) as approved_transactions,
                SUM(CASE WHEN NOT eventually_approved THEN 1 ELSE 0 END) as declined_transactions,
                SUM(CASE WHEN attempt_count > 1 THEN 1 ELSE 0 END) as transactions_with_retries,
                SUM(retry_count) as total_retries,
                SUM(CASE WHEN first_approved = 0 AND eventually_approved THEN 1 ELSE 0 END) as recovered_by_retry,
                SUM(CASE WHEN retry_count > 0 AND NOT eventually_approved THEN retry_count ELSE 0 END) as wasted_retries,
                ROUND(AVG(avg_latency), 0) as avg_latency_ms,
                (SELECT soft_declines FROM decline_summary) as soft_declines,
                (SELECT hard_declines FROM decline_summary) as hard_declines
            FROM transaction_summary
        """)

        result = await self.db_session.execute(query, params)
        row = result.fetchone()

        if not row or row.total_transactions == 0:
            # Return zeros if no data
            return AuthorizationMetrics(
                total_transactions=0,
                total_attempts=0,
                approved_transactions=0,
                approval_rate=Decimal("0.0"),
                declined_transactions=0,
                soft_declines=0,
                hard_declines=0,
                transactions_with_retries=0,
                total_retries=0,
                retry_rate=Decimal("0.0"),
                recovered_by_retry=0,
                retry_recovery_rate=Decimal("0.0"),
                wasted_retries=0,
                wasted_retry_rate=Decimal("0.0"),
                avg_latency_ms=0,
            )

        # Calculate derived metrics
        approval_rate = Decimal(row.approved_transactions) / Decimal(row.total_transactions) * 100
        retry_rate = Decimal(row.transactions_with_retries) / Decimal(row.total_transactions) * 100

        # Recovery rate: % of initially declined txns that were recovered
        initially_declined = row.total_transactions - (row.approved_transactions - row.recovered_by_retry)
        retry_recovery_rate = (
            Decimal(row.recovered_by_retry) / Decimal(initially_declined) * 100
            if initially_declined > 0 else Decimal("0.0")
        )

        # Wasted retry rate: % of retries that still resulted in decline
        wasted_retry_rate = (
            Decimal(row.wasted_retries) / Decimal(row.total_retries) * 100
            if row.total_retries > 0 else Decimal("0.0")
        )

        return AuthorizationMetrics(
            total_transactions=row.total_transactions,
            total_attempts=row.total_attempts,
            approved_transactions=row.approved_transactions,
            approval_rate=round(approval_rate, 2),
            declined_transactions=row.declined_transactions,
            soft_declines=row.soft_declines or 0,
            hard_declines=row.hard_declines or 0,
            transactions_with_retries=row.transactions_with_retries,
            total_retries=row.total_retries,
            retry_rate=round(retry_rate, 2),
            recovered_by_retry=row.recovered_by_retry,
            retry_recovery_rate=round(retry_recovery_rate, 2),
            wasted_retries=row.wasted_retries,
            wasted_retry_rate=round(wasted_retry_rate, 2),
            avg_latency_ms=int(row.avg_latency_ms or 0),
        )

    async def get_issuer_metrics(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> List[IssuerMetrics]:
        """
        Calculate metrics broken down by issuer.

        Returns:
            List of IssuerMetrics sorted by approval rate descending
        """
        time_filter = ""
        params = {}
        if start_date:
            time_filter += " AND a.created_at >= :start_date"
            params["start_date"] = start_date
        if end_date:
            time_filter += " AND a.created_at < :end_date"
            params["end_date"] = end_date

        query = text(f"""
            SELECT
                i.id as issuer_id,
                i.issuer_code,
                i.name as issuer_name,
                COUNT(*) as total_attempts,
                SUM(CASE WHEN r.approved THEN 1 ELSE 0 END) as approved,
                SUM(CASE WHEN NOT r.approved THEN 1 ELSE 0 END) as declined,
                ROUND(100.0 * SUM(CASE WHEN r.approved THEN 1 ELSE 0 END) / COUNT(*), 2) as approval_rate,
                ROUND(AVG(r.latency_ms), 0) as avg_latency_ms,
                SUM(CASE WHEN r.response_code = '68' THEN 1 ELSE 0 END) as timeout_count,
                SUM(CASE WHEN r.response_code = '91' THEN 1 ELSE 0 END) as unavailable_count
            FROM authorization_attempt a
            JOIN authorization_result r ON r.authorization_attempt_id = a.id
            JOIN issuer i ON i.id = a.issuer_id
            WHERE 1=1 {time_filter}
            GROUP BY i.id, i.issuer_code, i.name
            ORDER BY approval_rate DESC
        """)

        result = await self.db_session.execute(query, params)
        rows = result.fetchall()

        return [
            IssuerMetrics(
                issuer_id=str(row.issuer_id),
                issuer_code=row.issuer_code,
                issuer_name=row.issuer_name,
                total_attempts=row.total_attempts,
                approved=row.approved,
                declined=row.declined,
                approval_rate=Decimal(str(row.approval_rate)),
                avg_latency_ms=int(row.avg_latency_ms),
                timeout_count=row.timeout_count,
                unavailable_count=row.unavailable_count,
            )
            for row in rows
        ]

    async def get_response_code_metrics(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> List[ResponseCodeMetrics]:
        """
        Calculate metrics by response code with retry outcomes.

        Returns:
            List of ResponseCodeMetrics sorted by count descending
        """
        time_filter = ""
        params = {}
        if start_date:
            time_filter += " AND a.created_at >= :start_date"
            params["start_date"] = start_date
        if end_date:
            time_filter += " AND a.created_at < :end_date"
            params["end_date"] = end_date

        query = text(f"""
            WITH response_counts AS (
                SELECT
                    r.response_code,
                    r.decline_type,
                    COUNT(*) as count
                FROM authorization_attempt a
                JOIN authorization_result r ON r.authorization_attempt_id = a.id
                WHERE 1=1 {time_filter}
                GROUP BY r.response_code, r.decline_type
            ),
            retry_outcomes AS (
                SELECT
                    r1.response_code,
                    COUNT(*) as retried_count,
                    SUM(CASE WHEN r2.approved THEN 1 ELSE 0 END) as retry_success_count
                FROM authorization_attempt a1
                JOIN authorization_result r1 ON r1.authorization_attempt_id = a1.id
                LEFT JOIN authorization_attempt a2 ON a2.previous_attempt_id = a1.id
                LEFT JOIN authorization_result r2 ON r2.authorization_attempt_id = a2.id
                WHERE a1.attempt_number = 1 AND NOT r1.approved {time_filter}
                GROUP BY r1.response_code
            )
            SELECT
                rc.response_code,
                rc.decline_type,
                rc.count,
                ROUND(100.0 * rc.count / SUM(rc.count) OVER (), 2) as percentage,
                COALESCE(ro.retried_count, 0) as retried_count,
                COALESCE(ro.retry_success_count, 0) as retry_success_count
            FROM response_counts rc
            LEFT JOIN retry_outcomes ro ON ro.response_code = rc.response_code
            ORDER BY rc.count DESC
        """)

        result = await self.db_session.execute(query, params)
        rows = result.fetchall()

        return [
            ResponseCodeMetrics(
                response_code=row.response_code,
                decline_type=row.decline_type,
                count=row.count,
                percentage=Decimal(str(row.percentage)),
                retried_count=row.retried_count,
                retry_success_count=row.retry_success_count,
                retry_success_rate=(
                    round(Decimal(row.retry_success_count) / Decimal(row.retried_count) * 100, 2)
                    if row.retried_count > 0 else None
                ),
            )
            for row in rows
        ]
