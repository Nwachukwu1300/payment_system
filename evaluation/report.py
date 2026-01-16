"""
Automated impact report generation.

Generates structured markdown reports showing strategy impact.
"""

from datetime import datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from evaluation.framework import EvaluationConfig, EvaluationMode
from evaluation.metrics import EvaluationMetrics, MetricsCalculator
from src.core.logging import get_logger

logger = get_logger(__name__)


class ReportGenerator:
    """
    Generates impact reports.

    Output format: Markdown (can be converted to PDF)
    """

    def __init__(
        self,
        session: AsyncSession,
        config: EvaluationConfig,
        metrics: EvaluationMetrics,
    ):
        """
        Initialize generator.

        Args:
            session: Database session
            config: Evaluation configuration
            metrics: Calculated metrics
        """
        self.session = session
        self.config = config
        self.metrics = metrics

    async def generate_report(
        self,
        report_title: str = "Issuer-Aware Decision Engine: Impact Analysis",
        assumptions: Optional[dict] = None,
    ) -> str:
        """
        Generate full impact report.

        Args:
            report_title: Title for report
            assumptions: Revenue/cost model assumptions

        Returns:
            Markdown formatted report
        """
        logger.info("Generating impact report...")

        lines = []

        # Header
        lines.append(f"# {report_title}")
        lines.append("")
        lines.append(f"**Generated:** {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}")
        lines.append(f"**Evaluation Mode:** {self.config.mode.value}")
        lines.append("")

        # Executive Summary
        lines.append("## Executive Summary")
        lines.append("")
        lines.extend(await self._generate_executive_summary())
        lines.append("")

        # Methodology
        lines.append("## Methodology")
        lines.append("")
        lines.extend(self._generate_methodology())
        lines.append("")

        # Primary Metrics
        lines.append("## Primary Metrics: Authorization Performance")
        lines.append("")
        lines.extend(self._generate_primary_metrics())
        lines.append("")

        # Secondary Metrics
        lines.append("## Secondary Metrics: Operational Efficiency")
        lines.append("")
        lines.extend(self._generate_secondary_metrics())
        lines.append("")

        # Financial Impact
        lines.append("## Financial Impact (Estimated)")
        lines.append("")
        lines.extend(self._generate_financial_impact(assumptions))
        lines.append("")

        # Issuer Breakdown
        lines.append("## Issuer-Level Analysis")
        lines.append("")
        lines.extend(await self._generate_issuer_breakdown())
        lines.append("")

        # What Improved
        lines.append("## What Improved")
        lines.append("")
        lines.extend(self._generate_improvements())
        lines.append("")

        # What Got Worse
        lines.append("## What Got Worse / Risks")
        lines.append("")
        lines.extend(self._generate_risks())
        lines.append("")

        # Recommendations
        lines.append("## Recommendations")
        lines.append("")
        lines.extend(self._generate_recommendations())
        lines.append("")

        # Appendix
        lines.append("## Appendix: Model Assumptions")
        lines.append("")
        lines.extend(self._generate_assumptions(assumptions))
        lines.append("")

        report = "\n".join(lines)

        logger.info("Report generated successfully")

        return report

    async def _generate_executive_summary(self) -> list[str]:
        """Generate executive summary section."""
        lines = []

        # Key finding
        auth_lift = self.metrics.auth_rate_lift_pp
        net_benefit = self.metrics.estimated_net_benefit or Decimal("0")

        if auth_lift > 0:
            lines.append(f"**Key Finding:** Issuer-aware decision engine improved authorization rate by **{auth_lift:.2f} percentage points**, with estimated net benefit of **${net_benefit:,.2f}**.")
        else:
            lines.append(f"**Key Finding:** Issuer-aware decision engine showed **{abs(auth_lift):.2f}pp decline** in authorization rate. Further investigation recommended.")

        lines.append("")

        # Quick stats
        lines.append("### At a Glance")
        lines.append("")
        lines.append("| Metric | Baseline | Treatment | Change |")
        lines.append("|--------|----------|-----------|--------|")
        lines.append(
            f"| **Authorization Rate** | {self.metrics.baseline_auth_rate:.2f}% | {self.metrics.treatment_auth_rate:.2f}% | {self.metrics.auth_rate_lift_pp:+.2f}pp |"
        )
        lines.append(
            f"| **Retry Rate** | {self.metrics.baseline_retry_rate:.2f}% | {self.metrics.treatment_retry_rate:.2f}% | {self.metrics.retry_rate_change_pp:+.2f}pp |"
        )
        lines.append(
            f"| **Wasted Retry Rate** | {self.metrics.baseline_wasted_retry_rate:.2f}% | {self.metrics.treatment_wasted_retry_rate:.2f}% | {self.metrics.wasted_retry_reduction_pp:+.2f}pp |"
        )
        lines.append(
            f"| **Avg Latency** | {self.metrics.baseline_avg_latency_ms}ms | {self.metrics.treatment_avg_latency_ms}ms | {self.metrics.latency_change_ms:+d}ms |"
        )
        lines.append("")

        # Sample sizes
        lines.append("### Sample Sizes")
        lines.append("")
        lines.append(f"- **Baseline:** {self.metrics.baseline_transactions:,} transactions ({self.metrics.baseline_attempts:,} attempts)")
        lines.append(f"- **Treatment:** {self.metrics.treatment_transactions:,} transactions ({self.metrics.treatment_attempts:,} attempts)")
        lines.append(f"- **Statistical Significance:** {self.metrics.statistical_significance or 'N/A'}")
        lines.append("")

        return lines

    def _generate_methodology(self) -> list[str]:
        """Generate methodology section."""
        lines = []

        if self.config.mode == EvaluationMode.TIME_BASED:
            lines.append("**Evaluation Design:** Time-based comparison")
            lines.append("")
            lines.append("- **Baseline Period:** Global rules applied")
            lines.append(f"  - Dates: {self.config.baseline_start.strftime('%Y-%m-%d')} to {self.config.baseline_end.strftime('%Y-%m-%d')}")
            lines.append("  - Strategy: Baseline (global retry/routing rules)")
            lines.append("")
            lines.append("- **Treatment Period:** Issuer-aware rules applied")
            lines.append(f"  - Dates: {self.config.treatment_start.strftime('%Y-%m-%d')} to {self.config.treatment_end.strftime('%Y-%m-%d')}")
            lines.append("  - Strategy: Issuer-aware (profile-based decisions)")
            lines.append("")
            lines.append("**Validity:**")
            lines.append("- Same issuers, different time periods")
            lines.append("- Assumes no major external changes between periods")
            lines.append("- Seasonal/temporal effects may influence results")
        else:
            lines.append("**Evaluation Design:** Holdout comparison")
            lines.append("")
            lines.append("- **Control Group:** Global rules applied")
            lines.append(f"  - Issuers: {len(self.config.control_issuer_ids)} issuers")
            lines.append("  - Strategy: Baseline (global retry/routing rules)")
            lines.append("")
            lines.append("- **Treatment Group:** Issuer-aware rules applied")
            lines.append(f"  - Issuers: {len(self.config.treatment_issuer_ids)} issuers")
            lines.append("  - Strategy: Issuer-aware (profile-based decisions)")
            lines.append("")
            lines.append("**Validity:**")
            lines.append("- Same time period, different issuers")
            lines.append("- Randomized assignment reduces selection bias")
            lines.append("- Issuer characteristics may still differ between groups")

        return lines

    def _generate_primary_metrics(self) -> list[str]:
        """Generate primary metrics section."""
        lines = []

        # Authorization rate
        lines.append("### Authorization Rate")
        lines.append("")
        lines.append("**Definition:** Percentage of transactions ultimately approved (after all retry attempts)")
        lines.append("")
        lines.append(f"- **Baseline:** {self.metrics.baseline_auth_rate:.2f}%")
        lines.append(f"- **Treatment:** {self.metrics.treatment_auth_rate:.2f}%")
        lines.append(f"- **Lift:** {self.metrics.auth_rate_lift_pp:+.2f} percentage points")
        lines.append("")

        # Net approval uplift
        lines.append("### Net Approval Uplift")
        lines.append("")
        lines.append("**Definition:** Additional transactions approved compared to baseline rate")
        lines.append("")
        lines.append(f"- **Additional Approvals:** {self.metrics.net_approval_uplift_count:,} transactions")
        lines.append(f"- **Uplift:** {self.metrics.net_approval_uplift_pct:+.2f}%")
        lines.append("")

        # Interpretation
        if self.metrics.auth_rate_lift_pp > 0:
            lines.append("**Interpretation:** Issuer-aware decisions improved approval rate. This is the primary success metric.")
        elif self.metrics.auth_rate_lift_pp < -0.5:
            lines.append("**Interpretation:** Issuer-aware decisions decreased approval rate. This suggests the strategy may need adjustment.")
        else:
            lines.append("**Interpretation:** Authorization rate remained roughly flat. Look to secondary metrics for efficiency gains.")

        return lines

    def _generate_secondary_metrics(self) -> list[str]:
        """Generate secondary metrics section."""
        lines = []

        # Retry volume
        lines.append("### Retry Volume")
        lines.append("")
        lines.append("**Definition:** Percentage of transactions that required retry attempts")
        lines.append("")
        lines.append(f"- **Baseline:** {self.metrics.baseline_retry_rate:.2f}%")
        lines.append(f"- **Treatment:** {self.metrics.treatment_retry_rate:.2f}%")
        lines.append(f"- **Change:** {self.metrics.retry_rate_change_pp:+.2f}pp")
        lines.append("")

        # Wasted retries
        lines.append("### Wasted Retries")
        lines.append("")
        lines.append("**Definition:** Percentage of retries that still resulted in decline")
        lines.append("")
        lines.append(f"- **Baseline:** {self.metrics.baseline_wasted_retry_rate:.2f}%")
        lines.append(f"- **Treatment:** {self.metrics.treatment_wasted_retry_rate:.2f}%")
        lines.append(f"- **Reduction:** {self.metrics.wasted_retry_reduction_pp:+.2f}pp")
        lines.append("")

        # Latency
        lines.append("### Latency")
        lines.append("")
        lines.append("**Definition:** Average response time per authorization attempt")
        lines.append("")
        lines.append(f"- **Baseline:** {self.metrics.baseline_avg_latency_ms}ms")
        lines.append(f"- **Treatment:** {self.metrics.treatment_avg_latency_ms}ms")
        lines.append(f"- **Change:** {self.metrics.latency_change_ms:+d}ms")
        lines.append("")

        return lines

    def _generate_financial_impact(self, assumptions: Optional[dict]) -> list[str]:
        """Generate financial impact section."""
        lines = []

        assumptions = assumptions or {}
        avg_txn_value = assumptions.get("avg_transaction_value", Decimal("150.00"))
        interchange_rate = assumptions.get("interchange_rate", Decimal("0.025"))
        retry_cost = assumptions.get("retry_cost", Decimal("0.10"))

        lines.append("### Revenue Impact")
        lines.append("")
        lines.append("**Formula:** Additional approvals × Average transaction value × Interchange rate")
        lines.append("")
        lines.append(f"- **Additional Approvals:** {self.metrics.net_approval_uplift_count:,}")
        lines.append(f"- **Average Transaction Value:** ${avg_txn_value}")
        lines.append(f"- **Interchange Rate:** {interchange_rate * 100}%")
        lines.append(f"- **Estimated Revenue Lift:** ${self.metrics.estimated_revenue_lift:,.2f}")
        lines.append("")

        lines.append("### Cost Impact")
        lines.append("")
        lines.append("**Formula:** Retries avoided × Operational cost per retry")
        lines.append("")
        lines.append(f"- **Retry Cost per Attempt:** ${retry_cost}")
        lines.append(f"- **Estimated Cost Savings:** ${self.metrics.estimated_cost_savings:,.2f}")
        lines.append("")

        lines.append("### Net Benefit")
        lines.append("")
        lines.append(f"**Total Estimated Impact:** ${self.metrics.estimated_net_benefit:,.2f}")
        lines.append("")
        lines.append("*Note: These are estimates based on model assumptions (see Appendix)*")

        return lines

    async def _generate_issuer_breakdown(self) -> list[str]:
        """Generate issuer-level analysis."""
        lines = []

        # Get top issuers by volume
        if self.config.mode == EvaluationMode.TIME_BASED:
            where_clause = f"""
                t.created_at >= '{self.config.treatment_start}'
                AND t.created_at < '{self.config.treatment_end}'
            """
        else:
            issuer_ids_str = ", ".join(
                f"'{str(id)}'" for id in self.config.treatment_issuer_ids
            )
            where_clause = f"a.issuer_id IN ({issuer_ids_str})"

        query = text(
            f"""
            SELECT
                i.issuer_code,
                i.name,
                ip.behavior_segment,
                COUNT(DISTINCT t.id) as transaction_count,
                ROUND(100.0 * SUM(CASE WHEN r.approved THEN 1 ELSE 0 END) / COUNT(DISTINCT t.id), 2) as auth_rate
            FROM transaction t
            JOIN authorization_attempt a ON a.transaction_id = t.id
            JOIN authorization_result r ON r.authorization_attempt_id = a.id
            JOIN issuer i ON i.id = a.issuer_id
            LEFT JOIN issuer_profile ip ON ip.issuer_id = i.id
                AND ip.snapshot_timestamp = (
                    SELECT MAX(snapshot_timestamp)
                    FROM issuer_profile
                    WHERE issuer_id = i.id
                )
            WHERE {where_clause}
            GROUP BY i.issuer_code, i.name, ip.behavior_segment
            HAVING COUNT(DISTINCT t.id) >= 10
            ORDER BY transaction_count DESC
            LIMIT 10
        """
        )

        result = await self.session.execute(query)
        issuers = result.fetchall()

        lines.append("**Top Issuers by Volume (Treatment Period)**")
        lines.append("")
        lines.append("| Issuer | Segment | Transactions | Auth Rate |")
        lines.append("|--------|---------|--------------|-----------|")

        for issuer in issuers:
            segment = issuer.behavior_segment or "N/A"
            lines.append(
                f"| {issuer.issuer_code} | {segment} | {issuer.transaction_count:,} | {issuer.auth_rate}% |"
            )

        lines.append("")
        lines.append("*Note: Segment-specific performance analysis requires deeper investigation*")

        return lines

    def _generate_improvements(self) -> list[str]:
        """Generate improvements section."""
        lines = []

        improvements = []

        if self.metrics.auth_rate_lift_pp > 0.5:
            improvements.append(
                f"✅ **Authorization rate increased by {self.metrics.auth_rate_lift_pp:.2f}pp** - Primary success metric improved"
            )

        if self.metrics.wasted_retry_reduction_pp > 1.0:
            improvements.append(
                f"✅ **Wasted retry rate reduced by {self.metrics.wasted_retry_reduction_pp:.2f}pp** - More efficient retry strategy"
            )

        if self.metrics.retry_rate_change_pp < -0.5:
            improvements.append(
                f"✅ **Retry rate decreased by {abs(self.metrics.retry_rate_change_pp):.2f}pp** - Reduced unnecessary retries"
            )

        if self.metrics.estimated_net_benefit and self.metrics.estimated_net_benefit > 0:
            improvements.append(
                f"✅ **Positive financial impact** - Estimated net benefit of ${self.metrics.estimated_net_benefit:,.2f}"
            )

        if improvements:
            lines.extend(improvements)
        else:
            lines.append("*No significant improvements detected in key metrics*")

        return lines

    def _generate_risks(self) -> list[str]:
        """Generate risks/concerns section."""
        lines = []

        risks = []

        if self.metrics.auth_rate_lift_pp < -0.5:
            risks.append(
                f"⚠️  **Authorization rate decreased by {abs(self.metrics.auth_rate_lift_pp):.2f}pp** - Strategy may be too conservative"
            )

        if self.metrics.retry_rate_change_pp > 2.0:
            risks.append(
                f"⚠️  **Retry rate increased by {self.metrics.retry_rate_change_pp:.2f}pp** - May indicate over-retrying"
            )

        if self.metrics.latency_change_ms > 50:
            risks.append(
                f"⚠️  **Latency increased by {self.metrics.latency_change_ms}ms** - Delayed retries impacting response time"
            )

        if self.metrics.statistical_significance == "low":
            risks.append(
                "⚠️  **Low statistical significance** - Results may not be reliable due to small sample size"
            )

        if risks:
            lines.extend(risks)
        else:
            lines.append("*No major risks or concerns identified*")

        return lines

    def _generate_recommendations(self) -> list[str]:
        """Generate recommendations section."""
        lines = []

        if self.metrics.auth_rate_lift_pp > 1.0:
            lines.append("1. **Proceed with full rollout** - Strong positive impact on authorization rate")
            lines.append("2. **Monitor issuer-level performance** - Ensure gains are distributed across issuers")
            lines.append("3. **Continue A/B testing** - Maintain baseline comparison to detect degradation")

        elif self.metrics.auth_rate_lift_pp > 0:
            lines.append("1. **Gradual rollout recommended** - Modest but positive impact")
            lines.append("2. **Investigate segment-specific performance** - Some segments may benefit more than others")
            lines.append("3. **Tune decision rules** - Small improvements may yield larger gains")

        else:
            lines.append("1. **Do not rollout** - Authorization rate did not improve")
            lines.append("2. **Investigate root causes** - Why did issuer-aware decisions underperform?")
            lines.append("3. **Review decision logic** - May be too conservative or using stale profiles")

        return lines

    def _generate_assumptions(self, assumptions: Optional[dict]) -> list[str]:
        """Generate assumptions appendix."""
        lines = []

        assumptions = assumptions or {}

        lines.append("### Revenue Model Assumptions")
        lines.append("")
        lines.append(f"- **Average Transaction Value:** ${assumptions.get('avg_transaction_value', Decimal('150.00'))}")
        lines.append(f"- **Interchange Rate:** {assumptions.get('interchange_rate', Decimal('0.025')) * 100}%")
        lines.append("  - *Proxy for merchant revenue per approved transaction*")
        lines.append("")

        lines.append("### Cost Model Assumptions")
        lines.append("")
        lines.append(f"- **Operational Cost per Retry:** ${assumptions.get('retry_cost', Decimal('0.10'))}")
        lines.append("  - *Includes API calls, logging, compute resources*")
        lines.append("")

        lines.append("### Known Limitations")
        lines.append("")
        lines.append("- Revenue estimates assume constant transaction values (actual distribution varies)")
        lines.append("- Cost model does not include chargeback or fraud costs")
        lines.append("- Statistical significance is estimated, not rigorously tested")
        lines.append("- Results may not generalize beyond evaluation period/issuers")

        return lines


async def generate_impact_report(
    session: AsyncSession,
    config: EvaluationConfig,
    output_path: Optional[str] = None,
) -> str:
    """
    Generate impact report (convenience function).

    Args:
        session: Database session
        config: Evaluation configuration
        output_path: Optional file path to save report

    Returns:
        Generated report markdown
    """
    # Calculate metrics
    calculator = MetricsCalculator(session, config)
    metrics = await calculator.calculate_metrics()

    # Generate report
    generator = ReportGenerator(session, config, metrics)
    report = await generator.generate_report()

    # Save if path provided
    if output_path:
        with open(output_path, "w") as f:
            f.write(report)
        logger.info(f"Report saved to {output_path}")

    return report
