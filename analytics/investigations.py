"""
Investigation views for operational analysis.

These views answer "what is broken" questions that payment ops teams ask daily.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import List, Optional

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass
class IssuerApprovalDrop:
    """Issuer with significant approval rate drop."""

    issuer_code: str
    issuer_name: str

    current_approval_rate: Decimal
    previous_approval_rate: Decimal
    drop_percentage_points: Decimal

    current_attempts: int
    previous_attempts: int


@dataclass
class ProblematicResponseCode:
    """Response code driving declines."""

    response_code: str
    decline_reason: str
    decline_type: str

    count: int
    percentage_of_declines: Decimal

    # Impact
    transactions_affected: int
    revenue_impact: Optional[Decimal] = None  # If we had amount data


@dataclass
class WastedRetryPattern:
    """Pattern of retries that never recover."""

    initial_response_code: str
    initial_decline_reason: str

    retry_count: int
    recovery_count: int
    recovery_rate: Decimal

    # Why wasted
    is_hard_decline: bool
    avg_attempts_before_giving_up: Decimal


@dataclass
class IssuerLatencyAnomaly:
    """Issuer with abnormal latency."""

    issuer_code: str
    issuer_name: str

    current_p95_latency_ms: int
    baseline_p95_latency_ms: int
    latency_increase_pct: Decimal

    timeout_rate: Decimal
    affected_attempts: int


class InvestigationQueries:
    """
    Operational investigation queries.

    These are the queries that payment ops use to debug authorization issues.
    """

    def __init__(self, db_session: AsyncSession):
        self.db_session = db_session

    async def find_issuers_with_approval_drops(
        self,
        hours_back: int = 24,
        comparison_hours: int = 168,  # 7 days
        min_drop_percentage_points: Decimal = Decimal("5.0"),
    ) -> List[IssuerApprovalDrop]:
        """
        Find issuers with significant approval rate drops.

        This answers: "Which issuers are suddenly declining more?"

        Args:
            hours_back: Hours to look back for current period
            comparison_hours: Hours to look back for comparison period
            min_drop_percentage_points: Minimum drop to report (percentage points)

        Returns:
            List of issuers with approval drops, sorted by drop magnitude
        """
        current_start = datetime.utcnow() - timedelta(hours=hours_back)
        comparison_start = datetime.utcnow() - timedelta(hours=comparison_hours)
        comparison_end = current_start

        query = text("""
            WITH current_period AS (
                SELECT
                    i.id as issuer_id,
                    i.issuer_code,
                    i.name as issuer_name,
                    COUNT(*) as attempts,
                    ROUND(100.0 * SUM(CASE WHEN r.approved THEN 1 ELSE 0 END) / COUNT(*), 2) as approval_rate
                FROM authorization_attempt a
                JOIN authorization_result r ON r.authorization_attempt_id = a.id
                JOIN issuer i ON i.id = a.issuer_id
                WHERE a.created_at >= :current_start
                GROUP BY i.id, i.issuer_code, i.name
                HAVING COUNT(*) >= 10  -- Minimum attempts for statistical significance
            ),
            previous_period AS (
                SELECT
                    i.id as issuer_id,
                    COUNT(*) as attempts,
                    ROUND(100.0 * SUM(CASE WHEN r.approved THEN 1 ELSE 0 END) / COUNT(*), 2) as approval_rate
                FROM authorization_attempt a
                JOIN authorization_result r ON r.authorization_attempt_id = a.id
                JOIN issuer i ON i.id = a.issuer_id
                WHERE a.created_at >= :comparison_start AND a.created_at < :comparison_end
                GROUP BY i.id
                HAVING COUNT(*) >= 10
            )
            SELECT
                cp.issuer_code,
                cp.issuer_name,
                cp.approval_rate as current_approval_rate,
                pp.approval_rate as previous_approval_rate,
                pp.approval_rate - cp.approval_rate as drop_percentage_points,
                cp.attempts as current_attempts,
                pp.attempts as previous_attempts
            FROM current_period cp
            JOIN previous_period pp ON pp.issuer_id = cp.issuer_id
            WHERE (pp.approval_rate - cp.approval_rate) >= :min_drop
            ORDER BY drop_percentage_points DESC
        """)

        result = await self.db_session.execute(
            query,
            {
                "current_start": current_start,
                "comparison_start": comparison_start,
                "comparison_end": comparison_end,
                "min_drop": float(min_drop_percentage_points),
            },
        )
        rows = result.fetchall()

        return [
            IssuerApprovalDrop(
                issuer_code=row.issuer_code,
                issuer_name=row.issuer_name,
                current_approval_rate=Decimal(str(row.current_approval_rate)),
                previous_approval_rate=Decimal(str(row.previous_approval_rate)),
                drop_percentage_points=Decimal(str(row.drop_percentage_points)),
                current_attempts=row.current_attempts,
                previous_attempts=row.previous_attempts,
            )
            for row in rows
        ]

    async def find_problematic_response_codes(
        self,
        hours_back: int = 24,
        min_percentage: Decimal = Decimal("2.0"),
    ) -> List[ProblematicResponseCode]:
        """
        Find response codes driving the most declines.

        This answers: "Why are transactions being declined?"

        Args:
            hours_back: Hours to look back
            min_percentage: Minimum percentage of declines to report

        Returns:
            List of problematic response codes, sorted by impact
        """
        start_time = datetime.utcnow() - timedelta(hours=hours_back)

        query = text("""
            WITH decline_counts AS (
                SELECT
                    r.response_code,
                    r.decline_type::text as decline_type,
                    COUNT(*) as count,
                    COUNT(DISTINCT a.transaction_id) as transactions_affected
                FROM authorization_attempt a
                JOIN authorization_result r ON r.authorization_attempt_id = a.id
                WHERE NOT r.approved
                  AND a.created_at >= :start_time
                GROUP BY r.response_code, r.decline_type
            ),
            total_declines AS (
                SELECT COUNT(*) as total
                FROM authorization_attempt a
                JOIN authorization_result r ON r.authorization_attempt_id = a.id
                WHERE NOT r.approved
                  AND a.created_at >= :start_time
            )
            SELECT
                dc.response_code,
                dc.decline_type,
                dc.count,
                dc.transactions_affected,
                ROUND(100.0 * dc.count / td.total, 2) as percentage_of_declines
            FROM decline_counts dc, total_declines td
            WHERE (100.0 * dc.count / td.total) >= :min_percentage
            ORDER BY dc.count DESC
        """)

        result = await self.db_session.execute(
            query,
            {
                "start_time": start_time,
                "min_percentage": float(min_percentage),
            },
        )
        rows = result.fetchall()

        # Map response codes to human-readable reasons
        response_code_map = {
            "51": "Insufficient Funds",
            "59": "Fraud Suspected",
            "61": "Exceeds Limit",
            "68": "Timeout",
            "91": "Issuer Unavailable",
            "14": "Invalid Card",
            "54": "Expired Card",
            "43": "Stolen Card",
            "41": "Lost Card",
            "19": "Contact Issuer",
        }

        return [
            ProblematicResponseCode(
                response_code=row.response_code,
                decline_reason=response_code_map.get(row.response_code, "Unknown"),
                decline_type=row.decline_type,
                count=row.count,
                percentage_of_declines=Decimal(str(row.percentage_of_declines)),
                transactions_affected=row.transactions_affected,
            )
            for row in rows
        ]

    async def find_wasted_retry_patterns(
        self,
        hours_back: int = 24,
        min_retry_count: int = 5,
    ) -> List[WastedRetryPattern]:
        """
        Find retry patterns that never recover.

        This answers: "Which retries are we wasting effort on?"

        Args:
            hours_back: Hours to look back
            min_retry_count: Minimum retries to consider

        Returns:
            List of wasted retry patterns, sorted by waste magnitude
        """
        start_time = datetime.utcnow() - timedelta(hours=hours_back)

        query = text("""
            WITH retry_analysis AS (
                SELECT
                    r1.response_code as initial_response_code,
                    r1.decline_type::text as decline_type,
                    COUNT(*) as retry_count,
                    SUM(CASE WHEN r2.approved THEN 1 ELSE 0 END) as recovery_count,
                    AVG(a2.attempt_number) as avg_attempts
                FROM authorization_attempt a1
                JOIN authorization_result r1 ON r1.authorization_attempt_id = a1.id
                JOIN authorization_attempt a2 ON a2.previous_attempt_id = a1.id
                JOIN authorization_result r2 ON r2.authorization_attempt_id = a2.id
                WHERE a1.attempt_number = 1
                  AND NOT r1.approved
                  AND a1.created_at >= :start_time
                GROUP BY r1.response_code, r1.decline_type
                HAVING COUNT(*) >= :min_retry_count
            )
            SELECT
                initial_response_code,
                decline_type,
                retry_count,
                recovery_count,
                ROUND(100.0 * recovery_count / retry_count, 2) as recovery_rate,
                CASE WHEN decline_type = 'hard_decline' THEN true ELSE false END as is_hard_decline,
                ROUND(avg_attempts, 1) as avg_attempts_before_giving_up
            FROM retry_analysis
            WHERE recovery_rate < 20  -- Less than 20% recovery is wasteful
            ORDER BY retry_count DESC
        """)

        result = await self.db_session.execute(
            query,
            {
                "start_time": start_time,
                "min_retry_count": min_retry_count,
            },
        )
        rows = result.fetchall()

        response_code_map = {
            "51": "Insufficient Funds",
            "59": "Fraud Suspected",
            "61": "Exceeds Limit",
            "68": "Timeout",
            "91": "Issuer Unavailable",
        }

        return [
            WastedRetryPattern(
                initial_response_code=row.initial_response_code,
                initial_decline_reason=response_code_map.get(row.initial_response_code, "Unknown"),
                retry_count=row.retry_count,
                recovery_count=row.recovery_count,
                recovery_rate=Decimal(str(row.recovery_rate)),
                is_hard_decline=row.is_hard_decline,
                avg_attempts_before_giving_up=Decimal(str(row.avg_attempts_before_giving_up)),
            )
            for row in rows
        ]

    async def find_issuer_latency_anomalies(
        self,
        hours_back: int = 24,
        comparison_hours: int = 168,
        min_increase_pct: Decimal = Decimal("50.0"),
    ) -> List[IssuerLatencyAnomaly]:
        """
        Find issuers with abnormal latency increases.

        This answers: "Which issuers are suddenly slow?"

        Args:
            hours_back: Hours to look back for current period
            comparison_hours: Hours to look back for baseline
            min_increase_pct: Minimum percentage increase to report

        Returns:
            List of issuers with latency anomalies
        """
        current_start = datetime.utcnow() - timedelta(hours=hours_back)
        baseline_start = datetime.utcnow() - timedelta(hours=comparison_hours)
        baseline_end = current_start

        query = text("""
            WITH current_latency AS (
                SELECT
                    i.id as issuer_id,
                    i.issuer_code,
                    i.name as issuer_name,
                    PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY r.latency_ms) as p95_latency,
                    COUNT(*) as attempts,
                    SUM(CASE WHEN r.response_code = '68' THEN 1 ELSE 0 END) as timeout_count
                FROM authorization_attempt a
                JOIN authorization_result r ON r.authorization_attempt_id = a.id
                JOIN issuer i ON i.id = a.issuer_id
                WHERE a.created_at >= :current_start
                GROUP BY i.id, i.issuer_code, i.name
                HAVING COUNT(*) >= 10
            ),
            baseline_latency AS (
                SELECT
                    i.id as issuer_id,
                    PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY r.latency_ms) as p95_latency
                FROM authorization_attempt a
                JOIN authorization_result r ON r.authorization_attempt_id = a.id
                JOIN issuer i ON i.id = a.issuer_id
                WHERE a.created_at >= :baseline_start AND a.created_at < :baseline_end
                GROUP BY i.id
                HAVING COUNT(*) >= 10
            )
            SELECT
                cl.issuer_code,
                cl.issuer_name,
                ROUND(cl.p95_latency, 0) as current_p95_latency,
                ROUND(bl.p95_latency, 0) as baseline_p95_latency,
                ROUND(100.0 * (cl.p95_latency - bl.p95_latency) / bl.p95_latency, 2) as latency_increase_pct,
                ROUND(100.0 * cl.timeout_count / cl.attempts, 2) as timeout_rate,
                cl.attempts as affected_attempts
            FROM current_latency cl
            JOIN baseline_latency bl ON bl.issuer_id = cl.issuer_id
            WHERE (100.0 * (cl.p95_latency - bl.p95_latency) / bl.p95_latency) >= :min_increase_pct
            ORDER BY latency_increase_pct DESC
        """)

        result = await self.db_session.execute(
            query,
            {
                "current_start": current_start,
                "baseline_start": baseline_start,
                "baseline_end": baseline_end,
                "min_increase_pct": float(min_increase_pct),
            },
        )
        rows = result.fetchall()

        return [
            IssuerLatencyAnomaly(
                issuer_code=row.issuer_code,
                issuer_name=row.issuer_name,
                current_p95_latency_ms=int(row.current_p95_latency),
                baseline_p95_latency_ms=int(row.baseline_p95_latency),
                latency_increase_pct=Decimal(str(row.latency_increase_pct)),
                timeout_rate=Decimal(str(row.timeout_rate)),
                affected_attempts=row.affected_attempts,
            )
            for row in rows
        ]
