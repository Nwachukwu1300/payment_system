"""
Metrics for evaluating strategy impact.

Primary metrics: Authorization rate, net approval uplift
Secondary metrics: Retry volume, wasted retries, latency
Optional metrics: Revenue impact, cost impact
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Optional

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from evaluation.framework import EvaluationConfig, EvaluationMode
from src.core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class EvaluationMetrics:
    """
    Complete set of evaluation metrics.

    Compares baseline vs treatment performance.
    """

    # Sample sizes
    baseline_transactions: int
    baseline_attempts: int
    treatment_transactions: int
    treatment_attempts: int

    # PRIMARY METRICS
    # Authorization rate = % of transactions approved (eventually)
    baseline_auth_rate: Decimal
    treatment_auth_rate: Decimal
    auth_rate_lift_pp: Decimal  # Percentage points

    # Net approval uplift = Additional approved transactions
    net_approval_uplift_count: int
    net_approval_uplift_pct: Decimal

    # SECONDARY METRICS
    # Retry volume
    baseline_retry_rate: Decimal
    treatment_retry_rate: Decimal
    retry_rate_change_pp: Decimal

    # Wasted retries
    baseline_wasted_retry_rate: Decimal
    treatment_wasted_retry_rate: Decimal
    wasted_retry_reduction_pp: Decimal

    # Latency
    baseline_avg_latency_ms: int
    treatment_avg_latency_ms: int
    latency_change_ms: int

    # OPTIONAL METRICS
    # Revenue impact (using assumptions)
    estimated_revenue_lift: Optional[Decimal] = None
    estimated_cost_savings: Optional[Decimal] = None
    estimated_net_benefit: Optional[Decimal] = None

    # 3DS METRICS (Stage 5)
    # 3DS application and success rates
    baseline_3ds_rate: Optional[Decimal] = None  # % of attempts using 3DS
    treatment_3ds_rate: Optional[Decimal] = None
    three_ds_rate_change_pp: Optional[Decimal] = None

    # 3DS authentication outcomes
    three_ds_success_rate: Optional[Decimal] = None  # % of 3DS that authenticated
    three_ds_abandonment_rate: Optional[Decimal] = None  # % of 3DS abandoned

    # 3DS impact on approvals
    three_ds_approval_uplift_pp: Optional[Decimal] = None  # Approval rate with 3DS vs without

    # 3DS latency impact
    three_ds_avg_latency_ms: Optional[int] = None  # Average 3DS latency

    # Liability shift coverage
    liability_shift_rate: Optional[Decimal] = None  # % of approved txns with liability shift

    # CHARGEBACK METRICS (Stage 6)
    # Chargeback rates
    baseline_chargeback_rate: Optional[Decimal] = None  # % of approved txns charged back
    treatment_chargeback_rate: Optional[Decimal] = None
    chargeback_rate_change_pp: Optional[Decimal] = None

    # Fraud chargebacks
    baseline_fraud_chargeback_rate: Optional[Decimal] = None  # % of chargebacks that are fraud
    treatment_fraud_chargeback_rate: Optional[Decimal] = None
    fraud_chargeback_rate_change_pp: Optional[Decimal] = None

    # Fraud label availability (delayed signal)
    baseline_fraud_label_rate: Optional[Decimal] = None  # % of txns with fraud label
    treatment_fraud_label_rate: Optional[Decimal] = None
    avg_fraud_label_delay_days: Optional[int] = None  # Days from txn to fraud label

    # Chargeback financial impact
    total_chargeback_losses: Optional[Decimal] = None  # Total merchant losses
    avg_chargeback_amount: Optional[Decimal] = None  # Average chargeback amount
    liability_shift_savings: Optional[Decimal] = None  # Savings from 3DS liability shift

    # Chargeback win/loss rates
    merchant_win_rate: Optional[Decimal] = None  # % of contested chargebacks won
    contestation_rate: Optional[Decimal] = None  # % of chargebacks contested

    # Confidence
    statistical_significance: Optional[str] = None  # "high", "medium", "low"

    def to_dict(self) -> dict:
        """Convert to dict for serialization."""
        return {
            "sample_sizes": {
                "baseline_transactions": self.baseline_transactions,
                "baseline_attempts": self.baseline_attempts,
                "treatment_transactions": self.treatment_transactions,
                "treatment_attempts": self.treatment_attempts,
            },
            "primary_metrics": {
                "baseline_auth_rate": float(self.baseline_auth_rate),
                "treatment_auth_rate": float(self.treatment_auth_rate),
                "auth_rate_lift_pp": float(self.auth_rate_lift_pp),
                "net_approval_uplift_count": self.net_approval_uplift_count,
                "net_approval_uplift_pct": float(self.net_approval_uplift_pct),
            },
            "secondary_metrics": {
                "retry_volume": {
                    "baseline_retry_rate": float(self.baseline_retry_rate),
                    "treatment_retry_rate": float(self.treatment_retry_rate),
                    "retry_rate_change_pp": float(self.retry_rate_change_pp),
                },
                "wasted_retries": {
                    "baseline_wasted_retry_rate": float(
                        self.baseline_wasted_retry_rate
                    ),
                    "treatment_wasted_retry_rate": float(
                        self.treatment_wasted_retry_rate
                    ),
                    "wasted_retry_reduction_pp": float(
                        self.wasted_retry_reduction_pp
                    ),
                },
                "latency": {
                    "baseline_avg_latency_ms": self.baseline_avg_latency_ms,
                    "treatment_avg_latency_ms": self.treatment_avg_latency_ms,
                    "latency_change_ms": self.latency_change_ms,
                },
            },
            "optional_metrics": {
                "estimated_revenue_lift": float(self.estimated_revenue_lift)
                if self.estimated_revenue_lift
                else None,
                "estimated_cost_savings": float(self.estimated_cost_savings)
                if self.estimated_cost_savings
                else None,
                "estimated_net_benefit": float(self.estimated_net_benefit)
                if self.estimated_net_benefit
                else None,
            },
            "three_ds_metrics": {
                "baseline_3ds_rate": float(self.baseline_3ds_rate)
                if self.baseline_3ds_rate
                else None,
                "treatment_3ds_rate": float(self.treatment_3ds_rate)
                if self.treatment_3ds_rate
                else None,
                "three_ds_rate_change_pp": float(self.three_ds_rate_change_pp)
                if self.three_ds_rate_change_pp
                else None,
                "three_ds_success_rate": float(self.three_ds_success_rate)
                if self.three_ds_success_rate
                else None,
                "three_ds_abandonment_rate": float(self.three_ds_abandonment_rate)
                if self.three_ds_abandonment_rate
                else None,
                "three_ds_approval_uplift_pp": float(self.three_ds_approval_uplift_pp)
                if self.three_ds_approval_uplift_pp
                else None,
                "three_ds_avg_latency_ms": self.three_ds_avg_latency_ms,
                "liability_shift_rate": float(self.liability_shift_rate)
                if self.liability_shift_rate
                else None,
            },
            "chargeback_metrics": {
                "chargeback_rates": {
                    "baseline_chargeback_rate": float(self.baseline_chargeback_rate)
                    if self.baseline_chargeback_rate
                    else None,
                    "treatment_chargeback_rate": float(self.treatment_chargeback_rate)
                    if self.treatment_chargeback_rate
                    else None,
                    "chargeback_rate_change_pp": float(self.chargeback_rate_change_pp)
                    if self.chargeback_rate_change_pp
                    else None,
                },
                "fraud_chargebacks": {
                    "baseline_fraud_chargeback_rate": float(self.baseline_fraud_chargeback_rate)
                    if self.baseline_fraud_chargeback_rate
                    else None,
                    "treatment_fraud_chargeback_rate": float(self.treatment_fraud_chargeback_rate)
                    if self.treatment_fraud_chargeback_rate
                    else None,
                    "fraud_chargeback_rate_change_pp": float(self.fraud_chargeback_rate_change_pp)
                    if self.fraud_chargeback_rate_change_pp
                    else None,
                },
                "fraud_labels": {
                    "baseline_fraud_label_rate": float(self.baseline_fraud_label_rate)
                    if self.baseline_fraud_label_rate
                    else None,
                    "treatment_fraud_label_rate": float(self.treatment_fraud_label_rate)
                    if self.treatment_fraud_label_rate
                    else None,
                    "avg_fraud_label_delay_days": self.avg_fraud_label_delay_days,
                },
                "financial_impact": {
                    "total_chargeback_losses": float(self.total_chargeback_losses)
                    if self.total_chargeback_losses
                    else None,
                    "avg_chargeback_amount": float(self.avg_chargeback_amount)
                    if self.avg_chargeback_amount
                    else None,
                    "liability_shift_savings": float(self.liability_shift_savings)
                    if self.liability_shift_savings
                    else None,
                },
                "win_loss": {
                    "merchant_win_rate": float(self.merchant_win_rate)
                    if self.merchant_win_rate
                    else None,
                    "contestation_rate": float(self.contestation_rate)
                    if self.contestation_rate
                    else None,
                },
            },
            "confidence": {
                "statistical_significance": self.statistical_significance,
            },
        }


class MetricsCalculator:
    """
    Calculates evaluation metrics.

    Compares baseline (global rules) vs treatment (issuer-aware) performance.
    """

    def __init__(self, session: AsyncSession, config: EvaluationConfig):
        """
        Initialize calculator.

        Args:
            session: Database session
            config: Evaluation configuration
        """
        self.session = session
        self.config = config

    async def calculate_metrics(
        self,
        avg_transaction_value: Decimal = Decimal("150.00"),
        interchange_rate: Decimal = Decimal("0.025"),
        retry_cost: Decimal = Decimal("0.10"),
    ) -> EvaluationMetrics:
        """
        Calculate all evaluation metrics.

        Args:
            avg_transaction_value: Average transaction value (for revenue calc)
            interchange_rate: Interchange fee rate (for revenue calc)
            retry_cost: Operational cost per retry (for cost calc)

        Returns:
            EvaluationMetrics
        """
        logger.info("Calculating evaluation metrics...")

        # Get baseline metrics
        baseline = await self._get_period_metrics("baseline")

        # Get treatment metrics
        treatment = await self._get_period_metrics("treatment")

        # PRIMARY METRICS
        # Authorization rate = % of transactions approved
        baseline_auth_rate = (
            Decimal(baseline["approved_transactions"])
            / Decimal(baseline["total_transactions"])
            * 100
            if baseline["total_transactions"] > 0
            else Decimal("0")
        )

        treatment_auth_rate = (
            Decimal(treatment["approved_transactions"])
            / Decimal(treatment["total_transactions"])
            * 100
            if treatment["total_transactions"] > 0
            else Decimal("0")
        )

        auth_rate_lift_pp = treatment_auth_rate - baseline_auth_rate

        # Net approval uplift = Additional approved transactions
        # Normalize by sample size
        baseline_approval_rate_decimal = baseline_auth_rate / 100
        treatment_approval_rate_decimal = treatment_auth_rate / 100

        # Project what treatment would have approved at baseline rate
        expected_approvals = int(
            treatment["total_transactions"] * baseline_approval_rate_decimal
        )
        actual_approvals = treatment["approved_transactions"]
        net_approval_uplift_count = actual_approvals - expected_approvals

        net_approval_uplift_pct = (
            Decimal(net_approval_uplift_count)
            / Decimal(expected_approvals)
            * 100
            if expected_approvals > 0
            else Decimal("0")
        )

        # SECONDARY METRICS
        # Retry rate
        baseline_retry_rate = (
            Decimal(baseline["transactions_with_retries"])
            / Decimal(baseline["total_transactions"])
            * 100
            if baseline["total_transactions"] > 0
            else Decimal("0")
        )

        treatment_retry_rate = (
            Decimal(treatment["transactions_with_retries"])
            / Decimal(treatment["total_transactions"])
            * 100
            if treatment["total_transactions"] > 0
            else Decimal("0")
        )

        retry_rate_change_pp = treatment_retry_rate - baseline_retry_rate

        # Wasted retry rate
        baseline_wasted_retry_rate = (
            Decimal(baseline["wasted_retries"])
            / Decimal(baseline["total_retries"])
            * 100
            if baseline["total_retries"] > 0
            else Decimal("0")
        )

        treatment_wasted_retry_rate = (
            Decimal(treatment["wasted_retries"])
            / Decimal(treatment["total_retries"])
            * 100
            if treatment["total_retries"] > 0
            else Decimal("0")
        )

        wasted_retry_reduction_pp = (
            baseline_wasted_retry_rate - treatment_wasted_retry_rate
        )

        # Latency
        baseline_avg_latency_ms = baseline["avg_latency_ms"] or 0
        treatment_avg_latency_ms = treatment["avg_latency_ms"] or 0
        latency_change_ms = treatment_avg_latency_ms - baseline_avg_latency_ms

        # OPTIONAL METRICS
        # Revenue impact
        # Revenue = approved transactions * avg value * interchange rate
        additional_revenue = (
            Decimal(net_approval_uplift_count)
            * avg_transaction_value
            * interchange_rate
        )

        # Cost savings
        # Cost = retries avoided * retry cost
        baseline_retries_projected = (
            int(treatment["total_transactions"] * baseline_retry_rate / 100)
        )
        treatment_retries_actual = treatment["transactions_with_retries"]
        retries_avoided = baseline_retries_projected - treatment_retries_actual
        cost_savings = Decimal(retries_avoided) * retry_cost

        # Net benefit
        net_benefit = additional_revenue + cost_savings

        # Statistical significance (simple heuristic)
        significance = self._estimate_significance(
            baseline["total_transactions"],
            treatment["total_transactions"],
            float(auth_rate_lift_pp),
        )

        # 3DS METRICS (Stage 5)
        # Calculate 3DS-specific metrics if data available
        three_ds_metrics = await self._calculate_3ds_metrics(baseline, treatment)

        # CHARGEBACK METRICS (Stage 6)
        # Calculate chargeback and fraud metrics if data available
        chargeback_metrics = await self._calculate_chargeback_metrics(baseline, treatment)

        metrics = EvaluationMetrics(
            baseline_transactions=baseline["total_transactions"],
            baseline_attempts=baseline["total_attempts"],
            treatment_transactions=treatment["total_transactions"],
            treatment_attempts=treatment["total_attempts"],
            baseline_auth_rate=baseline_auth_rate,
            treatment_auth_rate=treatment_auth_rate,
            auth_rate_lift_pp=auth_rate_lift_pp,
            net_approval_uplift_count=net_approval_uplift_count,
            net_approval_uplift_pct=net_approval_uplift_pct,
            baseline_retry_rate=baseline_retry_rate,
            treatment_retry_rate=treatment_retry_rate,
            retry_rate_change_pp=retry_rate_change_pp,
            baseline_wasted_retry_rate=baseline_wasted_retry_rate,
            treatment_wasted_retry_rate=treatment_wasted_retry_rate,
            wasted_retry_reduction_pp=wasted_retry_reduction_pp,
            baseline_avg_latency_ms=baseline_avg_latency_ms,
            treatment_avg_latency_ms=treatment_avg_latency_ms,
            latency_change_ms=latency_change_ms,
            estimated_revenue_lift=additional_revenue,
            estimated_cost_savings=cost_savings,
            estimated_net_benefit=net_benefit,
            statistical_significance=significance,
            # 3DS metrics
            baseline_3ds_rate=three_ds_metrics.get("baseline_3ds_rate"),
            treatment_3ds_rate=three_ds_metrics.get("treatment_3ds_rate"),
            three_ds_rate_change_pp=three_ds_metrics.get("three_ds_rate_change_pp"),
            three_ds_success_rate=three_ds_metrics.get("three_ds_success_rate"),
            three_ds_abandonment_rate=three_ds_metrics.get("three_ds_abandonment_rate"),
            three_ds_approval_uplift_pp=three_ds_metrics.get("three_ds_approval_uplift_pp"),
            three_ds_avg_latency_ms=three_ds_metrics.get("three_ds_avg_latency_ms"),
            liability_shift_rate=three_ds_metrics.get("liability_shift_rate"),
            # Chargeback metrics
            baseline_chargeback_rate=chargeback_metrics.get("baseline_chargeback_rate"),
            treatment_chargeback_rate=chargeback_metrics.get("treatment_chargeback_rate"),
            chargeback_rate_change_pp=chargeback_metrics.get("chargeback_rate_change_pp"),
            baseline_fraud_chargeback_rate=chargeback_metrics.get("baseline_fraud_chargeback_rate"),
            treatment_fraud_chargeback_rate=chargeback_metrics.get("treatment_fraud_chargeback_rate"),
            fraud_chargeback_rate_change_pp=chargeback_metrics.get("fraud_chargeback_rate_change_pp"),
            baseline_fraud_label_rate=chargeback_metrics.get("baseline_fraud_label_rate"),
            treatment_fraud_label_rate=chargeback_metrics.get("treatment_fraud_label_rate"),
            avg_fraud_label_delay_days=chargeback_metrics.get("avg_fraud_label_delay_days"),
            total_chargeback_losses=chargeback_metrics.get("total_chargeback_losses"),
            avg_chargeback_amount=chargeback_metrics.get("avg_chargeback_amount"),
            liability_shift_savings=chargeback_metrics.get("liability_shift_savings"),
            merchant_win_rate=chargeback_metrics.get("merchant_win_rate"),
            contestation_rate=chargeback_metrics.get("contestation_rate"),
        )

        logger.info(
            f"Metrics calculated: auth_rate_lift={auth_rate_lift_pp:.2f}pp, "
            f"net_benefit=${net_benefit:.2f}"
        )

        return metrics

    async def _get_period_metrics(self, period: str) -> dict:
        """
        Get metrics for a period (baseline or treatment).

        Args:
            period: "baseline" or "treatment"

        Returns:
            Dict with metrics
        """
        # Build WHERE clause based on config
        if self.config.mode == EvaluationMode.TIME_BASED:
            if period == "baseline":
                where_clause = """
                    t.created_at >= :start_date
                    AND t.created_at < :end_date
                """
                params = {
                    "start_date": self.config.baseline_start,
                    "end_date": self.config.baseline_end,
                }
            else:
                where_clause = """
                    t.created_at >= :start_date
                    AND t.created_at < :end_date
                """
                params = {
                    "start_date": self.config.treatment_start,
                    "end_date": self.config.treatment_end,
                }
        else:  # HOLDOUT
            issuer_ids = (
                self.config.control_issuer_ids
                if period == "baseline"
                else self.config.treatment_issuer_ids
            )
            issuer_ids_str = ", ".join(f"'{str(id)}'" for id in issuer_ids)
            where_clause = f"a.issuer_id IN ({issuer_ids_str})"
            params = {}

        query = text(
            f"""
            WITH transaction_summary AS (
                SELECT
                    t.id as transaction_id,
                    COUNT(a.id) as attempt_count,
                    BOOL_OR(r.approved) as eventually_approved,
                    MAX(CASE WHEN a.attempt_number = 1 THEN r.approved END) as first_approved,
                    SUM(CASE WHEN a.is_retry THEN 1 ELSE 0 END) as retry_count,
                    AVG(r.latency_ms) as avg_latency
                FROM transaction t
                JOIN authorization_attempt a ON a.transaction_id = t.id
                JOIN authorization_result r ON r.authorization_attempt_id = a.id
                WHERE {where_clause}
                GROUP BY t.id
            )
            SELECT
                COUNT(*) as total_transactions,
                SUM(attempt_count) as total_attempts,
                SUM(CASE WHEN eventually_approved THEN 1 ELSE 0 END) as approved_transactions,
                SUM(CASE WHEN retry_count > 0 THEN 1 ELSE 0 END) as transactions_with_retries,
                SUM(retry_count) as total_retries,
                SUM(CASE WHEN retry_count > 0 AND NOT eventually_approved THEN retry_count ELSE 0 END) as wasted_retries,
                ROUND(AVG(avg_latency))::INTEGER as avg_latency_ms
            FROM transaction_summary
        """
        )

        result = await self.session.execute(query, params)
        row = result.fetchone()

        return {
            "total_transactions": row.total_transactions or 0,
            "total_attempts": row.total_attempts or 0,
            "approved_transactions": row.approved_transactions or 0,
            "transactions_with_retries": row.transactions_with_retries or 0,
            "total_retries": row.total_retries or 0,
            "wasted_retries": row.wasted_retries or 0,
            "avg_latency_ms": row.avg_latency_ms,
        }

    async def _calculate_3ds_metrics(
        self, baseline: dict, treatment: dict
    ) -> dict:
        """
        Calculate 3DS-specific metrics.

        Args:
            baseline: Baseline period metrics
            treatment: Treatment period metrics

        Returns:
            Dict with 3DS metrics
        """
        # Query 3DS-specific data
        three_ds_data = await self._get_3ds_metrics_data()

        if not three_ds_data:
            # No 3DS data available
            return {}

        # 3DS application rate
        baseline_3ds_rate = (
            Decimal(three_ds_data["baseline_3ds_attempts"])
            / Decimal(baseline["total_attempts"])
            * 100
            if baseline["total_attempts"] > 0
            else Decimal("0")
        )

        treatment_3ds_rate = (
            Decimal(three_ds_data["treatment_3ds_attempts"])
            / Decimal(treatment["total_attempts"])
            * 100
            if treatment["total_attempts"] > 0
            else Decimal("0")
        )

        three_ds_rate_change_pp = treatment_3ds_rate - baseline_3ds_rate

        # 3DS success rate (% of 3DS attempts that authenticated successfully)
        total_3ds_attempts = (
            three_ds_data["baseline_3ds_attempts"]
            + three_ds_data["treatment_3ds_attempts"]
        )
        total_3ds_authenticated = (
            three_ds_data["baseline_3ds_authenticated"]
            + three_ds_data["treatment_3ds_authenticated"]
        )

        three_ds_success_rate = (
            Decimal(total_3ds_authenticated)
            / Decimal(total_3ds_attempts)
            * 100
            if total_3ds_attempts > 0
            else Decimal("0")
        )

        # 3DS abandonment rate
        total_3ds_abandoned = (
            three_ds_data["baseline_3ds_abandoned"]
            + three_ds_data["treatment_3ds_abandoned"]
        )

        three_ds_abandonment_rate = (
            Decimal(total_3ds_abandoned)
            / Decimal(total_3ds_attempts)
            * 100
            if total_3ds_attempts > 0
            else Decimal("0")
        )

        # 3DS approval uplift (compare approval rate with 3DS vs without)
        # Treatment period only (where we use 3DS)
        treatment_3ds_approval_rate = (
            Decimal(three_ds_data["treatment_3ds_approved"])
            / Decimal(three_ds_data["treatment_3ds_attempts"])
            * 100
            if three_ds_data["treatment_3ds_attempts"] > 0
            else Decimal("0")
        )

        treatment_no3ds_attempts = (
            treatment["total_attempts"] - three_ds_data["treatment_3ds_attempts"]
        )
        treatment_no3ds_approved = (
            treatment["approved_transactions"]
            - three_ds_data["treatment_3ds_approved"]
        )

        treatment_no3ds_approval_rate = (
            Decimal(treatment_no3ds_approved)
            / Decimal(treatment_no3ds_attempts)
            * 100
            if treatment_no3ds_attempts > 0
            else Decimal("0")
        )

        three_ds_approval_uplift_pp = (
            treatment_3ds_approval_rate - treatment_no3ds_approval_rate
        )

        # Average 3DS latency
        three_ds_avg_latency_ms = (
            three_ds_data["avg_3ds_latency_ms"]
            if three_ds_data["avg_3ds_latency_ms"]
            else 0
        )

        # Liability shift coverage (% of approved transactions with liability shift)
        total_approved = baseline["approved_transactions"] + treatment[
            "approved_transactions"
        ]
        total_liability_shift = (
            three_ds_data["baseline_liability_shift"]
            + three_ds_data["treatment_liability_shift"]
        )

        liability_shift_rate = (
            Decimal(total_liability_shift)
            / Decimal(total_approved)
            * 100
            if total_approved > 0
            else Decimal("0")
        )

        return {
            "baseline_3ds_rate": baseline_3ds_rate,
            "treatment_3ds_rate": treatment_3ds_rate,
            "three_ds_rate_change_pp": three_ds_rate_change_pp,
            "three_ds_success_rate": three_ds_success_rate,
            "three_ds_abandonment_rate": three_ds_abandonment_rate,
            "three_ds_approval_uplift_pp": three_ds_approval_uplift_pp,
            "three_ds_avg_latency_ms": three_ds_avg_latency_ms,
            "liability_shift_rate": liability_shift_rate,
        }

    async def _get_3ds_metrics_data(self) -> dict:
        """
        Query database for 3DS-specific metrics data.

        Returns:
            Dict with 3DS counts and rates
        """
        # Build WHERE clause based on config (same as _get_period_metrics)
        if self.config.mode == EvaluationMode.TIME_BASED:
            baseline_where = """
                a.created_at >= :baseline_start
                AND a.created_at < :baseline_end
            """
            treatment_where = """
                a.created_at >= :treatment_start
                AND a.created_at < :treatment_end
            """
            params = {
                "baseline_start": self.config.baseline_start,
                "baseline_end": self.config.baseline_end,
                "treatment_start": self.config.treatment_start,
                "treatment_end": self.config.treatment_end,
            }
        else:  # HOLDOUT
            baseline_issuer_ids = self.config.control_issuer_ids
            treatment_issuer_ids = self.config.treatment_issuer_ids
            baseline_ids_str = ", ".join(
                f"'{str(id)}'" for id in baseline_issuer_ids
            )
            treatment_ids_str = ", ".join(
                f"'{str(id)}'" for id in treatment_issuer_ids
            )
            baseline_where = f"a.issuer_id IN ({baseline_ids_str})"
            treatment_where = f"a.issuer_id IN ({treatment_ids_str})"
            params = {}

        query = text(
            f"""
            SELECT
                -- Baseline 3DS metrics
                COUNT(*) FILTER (WHERE {baseline_where} AND a.is_3ds_applied) as baseline_3ds_attempts,
                COUNT(*) FILTER (WHERE {baseline_where} AND a.is_3ds_applied AND a.three_ds_authenticated) as baseline_3ds_authenticated,
                COUNT(*) FILTER (WHERE {baseline_where} AND a.three_ds_status = 'abandoned') as baseline_3ds_abandoned,
                COUNT(*) FILTER (WHERE {baseline_where} AND r.approved AND a.is_3ds_applied) as baseline_3ds_approved,
                COUNT(*) FILTER (WHERE {baseline_where} AND a.liability_shift_applied) as baseline_liability_shift,

                -- Treatment 3DS metrics
                COUNT(*) FILTER (WHERE {treatment_where} AND a.is_3ds_applied) as treatment_3ds_attempts,
                COUNT(*) FILTER (WHERE {treatment_where} AND a.is_3ds_applied AND a.three_ds_authenticated) as treatment_3ds_authenticated,
                COUNT(*) FILTER (WHERE {treatment_where} AND a.three_ds_status = 'abandoned') as treatment_3ds_abandoned,
                COUNT(*) FILTER (WHERE {treatment_where} AND r.approved AND a.is_3ds_applied) as treatment_3ds_approved,
                COUNT(*) FILTER (WHERE {treatment_where} AND a.liability_shift_applied) as treatment_liability_shift,

                -- Average 3DS latency
                AVG(a.three_ds_latency_ms) FILTER (WHERE a.is_3ds_applied AND a.three_ds_latency_ms IS NOT NULL) as avg_3ds_latency_ms

            FROM authorization_attempt a
            JOIN authorization_result r ON r.authorization_attempt_id = a.id
        """
        )

        result = await self.session.execute(query, params)
        row = result.fetchone()

        if not row or row.baseline_3ds_attempts == 0 and row.treatment_3ds_attempts == 0:
            return None

        return {
            "baseline_3ds_attempts": row.baseline_3ds_attempts or 0,
            "baseline_3ds_authenticated": row.baseline_3ds_authenticated or 0,
            "baseline_3ds_abandoned": row.baseline_3ds_abandoned or 0,
            "baseline_3ds_approved": row.baseline_3ds_approved or 0,
            "baseline_liability_shift": row.baseline_liability_shift or 0,
            "treatment_3ds_attempts": row.treatment_3ds_attempts or 0,
            "treatment_3ds_authenticated": row.treatment_3ds_authenticated or 0,
            "treatment_3ds_abandoned": row.treatment_3ds_abandoned or 0,
            "treatment_3ds_approved": row.treatment_3ds_approved or 0,
            "treatment_liability_shift": row.treatment_liability_shift or 0,
            "avg_3ds_latency_ms": int(row.avg_3ds_latency_ms)
            if row.avg_3ds_latency_ms
            else None,
        }

    def _estimate_significance(
        self, baseline_n: int, treatment_n: int, lift_pp: float
    ) -> str:
        """
        Estimate statistical significance (simple heuristic).

        Args:
            baseline_n: Baseline sample size
            treatment_n: Treatment sample size
            lift_pp: Lift in percentage points

        Returns:
            "high", "medium", or "low"
        """
        # Simple rules (not rigorous statistical test)
        min_n = min(baseline_n, treatment_n)
        abs_lift = abs(lift_pp)

        if min_n >= 1000 and abs_lift >= 1.0:
            return "high"
        elif min_n >= 500 and abs_lift >= 0.5:
            return "medium"
        else:
            return "low"

    async def _calculate_chargeback_metrics(
        self, baseline: dict, treatment: dict
    ) -> dict:
        """
        Calculate chargeback and fraud metrics.

        Args:
            baseline: Baseline period metrics
            treatment: Treatment period metrics

        Returns:
            Dict with chargeback metrics
        """
        # Get chargeback data for both periods
        chargeback_data = await self._get_chargeback_metrics_data()

        if not chargeback_data:
            # No chargeback data available
            return {}

        baseline_data = chargeback_data.get("baseline", {})
        treatment_data = chargeback_data.get("treatment", {})

        # Chargeback rates (% of approved transactions)
        baseline_chargeback_rate = None
        treatment_chargeback_rate = None
        chargeback_rate_change_pp = None

        if baseline_data.get("approved_transactions", 0) > 0:
            baseline_chargeback_rate = (
                Decimal(baseline_data.get("total_chargebacks", 0))
                / Decimal(baseline_data["approved_transactions"])
                * 100
            )

        if treatment_data.get("approved_transactions", 0) > 0:
            treatment_chargeback_rate = (
                Decimal(treatment_data.get("total_chargebacks", 0))
                / Decimal(treatment_data["approved_transactions"])
                * 100
            )

        if baseline_chargeback_rate and treatment_chargeback_rate:
            chargeback_rate_change_pp = (
                treatment_chargeback_rate - baseline_chargeback_rate
            )

        # Fraud chargeback rates (% of chargebacks that are fraud)
        baseline_fraud_chargeback_rate = None
        treatment_fraud_chargeback_rate = None
        fraud_chargeback_rate_change_pp = None

        if baseline_data.get("total_chargebacks", 0) > 0:
            baseline_fraud_chargeback_rate = (
                Decimal(baseline_data.get("fraud_chargebacks", 0))
                / Decimal(baseline_data["total_chargebacks"])
                * 100
            )

        if treatment_data.get("total_chargebacks", 0) > 0:
            treatment_fraud_chargeback_rate = (
                Decimal(treatment_data.get("fraud_chargebacks", 0))
                / Decimal(treatment_data["total_chargebacks"])
                * 100
            )

        if baseline_fraud_chargeback_rate and treatment_fraud_chargeback_rate:
            fraud_chargeback_rate_change_pp = (
                treatment_fraud_chargeback_rate - baseline_fraud_chargeback_rate
            )

        # Fraud label rates (% of transactions with fraud labels)
        baseline_fraud_label_rate = None
        treatment_fraud_label_rate = None

        if baseline_data.get("total_transactions", 0) > 0:
            baseline_fraud_label_rate = (
                Decimal(baseline_data.get("fraud_chargebacks", 0))
                / Decimal(baseline_data["total_transactions"])
                * 100
            )

        if treatment_data.get("total_transactions", 0) > 0:
            treatment_fraud_label_rate = (
                Decimal(treatment_data.get("fraud_chargebacks", 0))
                / Decimal(treatment_data["total_transactions"])
                * 100
            )

        # Average fraud label delay
        avg_fraud_label_delay_days = chargeback_data.get("avg_fraud_label_delay_days")

        # Financial impact
        total_chargeback_losses = chargeback_data.get("total_chargeback_losses")
        avg_chargeback_amount = chargeback_data.get("avg_chargeback_amount")
        liability_shift_savings = chargeback_data.get("liability_shift_savings")

        # Win/loss rates
        merchant_win_rate = chargeback_data.get("merchant_win_rate")
        contestation_rate = chargeback_data.get("contestation_rate")

        return {
            "baseline_chargeback_rate": baseline_chargeback_rate,
            "treatment_chargeback_rate": treatment_chargeback_rate,
            "chargeback_rate_change_pp": chargeback_rate_change_pp,
            "baseline_fraud_chargeback_rate": baseline_fraud_chargeback_rate,
            "treatment_fraud_chargeback_rate": treatment_fraud_chargeback_rate,
            "fraud_chargeback_rate_change_pp": fraud_chargeback_rate_change_pp,
            "baseline_fraud_label_rate": baseline_fraud_label_rate,
            "treatment_fraud_label_rate": treatment_fraud_label_rate,
            "avg_fraud_label_delay_days": avg_fraud_label_delay_days,
            "total_chargeback_losses": total_chargeback_losses,
            "avg_chargeback_amount": avg_chargeback_amount,
            "liability_shift_savings": liability_shift_savings,
            "merchant_win_rate": merchant_win_rate,
            "contestation_rate": contestation_rate,
        }

    async def _get_chargeback_metrics_data(self) -> dict:
        """
        Get chargeback data for baseline and treatment periods.

        Returns:
            Dict with chargeback counts and metrics
        """
        if self.config.mode == EvaluationMode.TIME_BASED:
            # Time-based evaluation
            query = text("""
                WITH baseline_chargebacks AS (
                    SELECT
                        COUNT(DISTINCT t.id) as total_transactions,
                        COUNT(DISTINCT CASE WHEN ar.approved = true THEN t.id END) as approved_transactions,
                        COUNT(DISTINCT c.id) as total_chargebacks,
                        COUNT(DISTINCT CASE WHEN c.is_fraud = true THEN c.id END) as fraud_chargebacks,
                        SUM(CASE WHEN c.final_amount_lost IS NOT NULL THEN c.final_amount_lost ELSE 0 END) as total_losses
                    FROM transaction t
                    LEFT JOIN authorization_attempt aa ON aa.transaction_id = t.id
                    LEFT JOIN authorization_result ar ON ar.authorization_attempt_id = aa.id
                    LEFT JOIN chargeback c ON c.transaction_id = t.id
                    WHERE t.created_at >= :baseline_start
                        AND t.created_at < :baseline_end
                ),
                treatment_chargebacks AS (
                    SELECT
                        COUNT(DISTINCT t.id) as total_transactions,
                        COUNT(DISTINCT CASE WHEN ar.approved = true THEN t.id END) as approved_transactions,
                        COUNT(DISTINCT c.id) as total_chargebacks,
                        COUNT(DISTINCT CASE WHEN c.is_fraud = true THEN c.id END) as fraud_chargebacks,
                        SUM(CASE WHEN c.final_amount_lost IS NOT NULL THEN c.final_amount_lost ELSE 0 END) as total_losses
                    FROM transaction t
                    LEFT JOIN authorization_attempt aa ON aa.transaction_id = t.id
                    LEFT JOIN authorization_result ar ON ar.authorization_attempt_id = aa.id
                    LEFT JOIN chargeback c ON c.transaction_id = t.id
                    WHERE t.created_at >= :treatment_start
                        AND t.created_at < :treatment_end
                ),
                fraud_label_delays AS (
                    SELECT
                        AVG(EXTRACT(EPOCH FROM (c.initiated_at - t.created_at)) / 86400) as avg_delay_days
                    FROM chargeback c
                    JOIN transaction t ON c.transaction_id = t.id
                    WHERE c.is_fraud = true
                ),
                win_loss_stats AS (
                    SELECT
                        COUNT(*) FILTER (WHERE merchant_won = true) * 100.0 / NULLIF(COUNT(*) FILTER (WHERE merchant_won IS NOT NULL), 0) as win_rate,
                        COUNT(*) FILTER (WHERE representment_submitted_at IS NOT NULL) * 100.0 / NULLIF(COUNT(*), 0) as contestation_rate,
                        AVG(chargeback_amount) as avg_chargeback_amount,
                        SUM(CASE WHEN aa.liability_shift_applied = true THEN (chargeback_amount - final_amount_lost) ELSE 0 END) as liability_shift_savings
                    FROM chargeback c
                    LEFT JOIN authorization_attempt aa ON c.authorization_attempt_id = aa.id
                )
                SELECT
                    json_build_object(
                        'baseline', json_build_object(
                            'total_transactions', (SELECT total_transactions FROM baseline_chargebacks),
                            'approved_transactions', (SELECT approved_transactions FROM baseline_chargebacks),
                            'total_chargebacks', (SELECT total_chargebacks FROM baseline_chargebacks),
                            'fraud_chargebacks', (SELECT fraud_chargebacks FROM baseline_chargebacks),
                            'total_losses', (SELECT total_losses FROM baseline_chargebacks)
                        ),
                        'treatment', json_build_object(
                            'total_transactions', (SELECT total_transactions FROM treatment_chargebacks),
                            'approved_transactions', (SELECT approved_transactions FROM treatment_chargebacks),
                            'total_chargebacks', (SELECT total_chargebacks FROM treatment_chargebacks),
                            'fraud_chargebacks', (SELECT fraud_chargebacks FROM treatment_chargebacks),
                            'total_losses', (SELECT total_losses FROM treatment_chargebacks)
                        ),
                        'avg_fraud_label_delay_days', (SELECT ROUND(avg_delay_days::numeric, 1) FROM fraud_label_delays),
                        'merchant_win_rate', (SELECT ROUND(win_rate::numeric, 2) FROM win_loss_stats),
                        'contestation_rate', (SELECT ROUND(contestation_rate::numeric, 2) FROM win_loss_stats),
                        'avg_chargeback_amount', (SELECT ROUND(avg_chargeback_amount::numeric, 2) FROM win_loss_stats),
                        'total_chargeback_losses', (SELECT total_losses FROM baseline_chargebacks) + (SELECT total_losses FROM treatment_chargebacks),
                        'liability_shift_savings', (SELECT ROUND(liability_shift_savings::numeric, 2) FROM win_loss_stats)
                    ) as data
            """)

            result = await self.session.execute(
                query,
                {
                    "baseline_start": self.config.baseline_start,
                    "baseline_end": self.config.baseline_end,
                    "treatment_start": self.config.treatment_start,
                    "treatment_end": self.config.treatment_end,
                },
            )
            row = result.first()
            return row.data if row and row.data else {}

        else:
            # Holdout evaluation - not implemented for chargebacks yet
            return {}
