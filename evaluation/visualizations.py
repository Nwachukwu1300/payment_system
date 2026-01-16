"""
Simple visualizations for evaluation results.

Generates text-based charts and data exports for visualization tools.
"""

from decimal import Decimal
from typing import Optional

from evaluation.metrics import EvaluationMetrics


class TextChartGenerator:
    """
    Generates simple text-based charts for terminal display.

    Uses ASCII characters to create bar charts and sparklines.
    """

    @staticmethod
    def authorization_rate_comparison(metrics: EvaluationMetrics) -> str:
        """
        Create a text-based bar chart comparing authorization rates.

        Args:
            metrics: Evaluation metrics

        Returns:
            ASCII bar chart
        """
        lines = []
        lines.append("Authorization Rate Comparison")
        lines.append("=" * 60)
        lines.append("")

        baseline_rate = float(metrics.baseline_auth_rate)
        treatment_rate = float(metrics.treatment_auth_rate)

        # Scale to 50 characters max
        max_rate = max(baseline_rate, treatment_rate)
        scale = 50.0 / max_rate if max_rate > 0 else 1.0

        baseline_bar_len = int(baseline_rate * scale)
        treatment_bar_len = int(treatment_rate * scale)

        lines.append(
            f"Baseline:   {'█' * baseline_bar_len} {baseline_rate:.2f}%"
        )
        lines.append(
            f"Treatment:  {'█' * treatment_bar_len} {treatment_rate:.2f}%"
        )
        lines.append("")

        # Show lift
        lift = float(metrics.auth_rate_lift_pp)
        lift_indicator = "↑" if lift > 0 else "↓" if lift < 0 else "→"
        lines.append(
            f"Lift: {lift_indicator} {abs(lift):.2f} percentage points"
        )
        lines.append("")

        return "\n".join(lines)

    @staticmethod
    def retry_rate_comparison(metrics: EvaluationMetrics) -> str:
        """
        Create a text-based bar chart comparing retry rates.

        Args:
            metrics: Evaluation metrics

        Returns:
            ASCII bar chart
        """
        lines = []
        lines.append("Retry Rate Comparison")
        lines.append("=" * 60)
        lines.append("")

        baseline_rate = float(metrics.baseline_retry_rate)
        treatment_rate = float(metrics.treatment_retry_rate)

        # Scale to 50 characters max
        max_rate = max(baseline_rate, treatment_rate, 1.0)
        scale = 50.0 / max_rate

        baseline_bar_len = int(baseline_rate * scale)
        treatment_bar_len = int(treatment_rate * scale)

        lines.append(
            f"Baseline:   {'█' * baseline_bar_len} {baseline_rate:.2f}%"
        )
        lines.append(
            f"Treatment:  {'█' * treatment_bar_len} {treatment_rate:.2f}%"
        )
        lines.append("")

        # Show change
        change = float(metrics.retry_rate_change_pp)
        change_indicator = "↑" if change > 0 else "↓" if change < 0 else "→"
        lines.append(
            f"Change: {change_indicator} {abs(change):.2f} percentage points"
        )
        lines.append("")

        return "\n".join(lines)

    @staticmethod
    def wasted_retry_comparison(metrics: EvaluationMetrics) -> str:
        """
        Create a text-based bar chart comparing wasted retry rates.

        Args:
            metrics: Evaluation metrics

        Returns:
            ASCII bar chart
        """
        lines = []
        lines.append("Wasted Retry Rate Comparison")
        lines.append("=" * 60)
        lines.append("")

        baseline_rate = float(metrics.baseline_wasted_retry_rate)
        treatment_rate = float(metrics.treatment_wasted_retry_rate)

        # Scale to 50 characters max
        max_rate = max(baseline_rate, treatment_rate, 1.0)
        scale = 50.0 / max_rate

        baseline_bar_len = int(baseline_rate * scale)
        treatment_bar_len = int(treatment_rate * scale)

        lines.append(
            f"Baseline:   {'█' * baseline_bar_len} {baseline_rate:.2f}%"
        )
        lines.append(
            f"Treatment:  {'█' * treatment_bar_len} {treatment_rate:.2f}%"
        )
        lines.append("")

        # Show reduction
        reduction = float(metrics.wasted_retry_reduction_pp)
        reduction_indicator = "↓" if reduction > 0 else "↑" if reduction < 0 else "→"
        lines.append(
            f"Reduction: {reduction_indicator} {abs(reduction):.2f} percentage points"
        )
        lines.append("")

        return "\n".join(lines)

    @staticmethod
    def latency_comparison(metrics: EvaluationMetrics) -> str:
        """
        Create a text-based bar chart comparing latency.

        Args:
            metrics: Evaluation metrics

        Returns:
            ASCII bar chart
        """
        lines = []
        lines.append("Average Latency Comparison")
        lines.append("=" * 60)
        lines.append("")

        baseline_latency = metrics.baseline_avg_latency_ms
        treatment_latency = metrics.treatment_avg_latency_ms

        # Scale to 50 characters max
        max_latency = max(baseline_latency, treatment_latency, 1)
        scale = 50.0 / max_latency

        baseline_bar_len = int(baseline_latency * scale)
        treatment_bar_len = int(treatment_latency * scale)

        lines.append(
            f"Baseline:   {'█' * baseline_bar_len} {baseline_latency}ms"
        )
        lines.append(
            f"Treatment:  {'█' * treatment_bar_len} {treatment_latency}ms"
        )
        lines.append("")

        # Show change
        change = metrics.latency_change_ms
        change_indicator = "↑" if change > 0 else "↓" if change < 0 else "→"
        lines.append(
            f"Change: {change_indicator} {abs(change)}ms"
        )
        lines.append("")

        return "\n".join(lines)

    @staticmethod
    def financial_impact_summary(metrics: EvaluationMetrics) -> str:
        """
        Create a summary of financial impact.

        Args:
            metrics: Evaluation metrics

        Returns:
            Formatted financial summary
        """
        lines = []
        lines.append("Financial Impact Summary")
        lines.append("=" * 60)
        lines.append("")

        if metrics.estimated_revenue_lift is not None:
            revenue = float(metrics.estimated_revenue_lift)
            lines.append(f"Revenue Lift:      ${revenue:>12,.2f}")

        if metrics.estimated_cost_savings is not None:
            cost_savings = float(metrics.estimated_cost_savings)
            lines.append(f"Cost Savings:      ${cost_savings:>12,.2f}")

        if metrics.estimated_net_benefit is not None:
            net_benefit = float(metrics.estimated_net_benefit)
            lines.append("-" * 60)
            benefit_indicator = "+" if net_benefit >= 0 else "-"
            lines.append(
                f"Net Benefit:       {benefit_indicator}${abs(net_benefit):>12,.2f}"
            )

        lines.append("")

        return "\n".join(lines)

    @staticmethod
    def metrics_summary_table(metrics: EvaluationMetrics) -> str:
        """
        Create a summary table of all key metrics.

        Args:
            metrics: Evaluation metrics

        Returns:
            Formatted table
        """
        lines = []
        lines.append("Metrics Summary")
        lines.append("=" * 80)
        lines.append("")
        lines.append(
            f"{'Metric':<30} {'Baseline':<15} {'Treatment':<15} {'Change':<15}"
        )
        lines.append("-" * 80)

        # Authorization rate
        lines.append(
            f"{'Authorization Rate':<30} "
            f"{float(metrics.baseline_auth_rate):<15.2f}% "
            f"{float(metrics.treatment_auth_rate):<15.2f}% "
            f"{float(metrics.auth_rate_lift_pp):+<15.2f}pp"
        )

        # Retry rate
        lines.append(
            f"{'Retry Rate':<30} "
            f"{float(metrics.baseline_retry_rate):<15.2f}% "
            f"{float(metrics.treatment_retry_rate):<15.2f}% "
            f"{float(metrics.retry_rate_change_pp):+<15.2f}pp"
        )

        # Wasted retry rate
        lines.append(
            f"{'Wasted Retry Rate':<30} "
            f"{float(metrics.baseline_wasted_retry_rate):<15.2f}% "
            f"{float(metrics.treatment_wasted_retry_rate):<15.2f}% "
            f"{float(metrics.wasted_retry_reduction_pp):+<15.2f}pp"
        )

        # Latency
        lines.append(
            f"{'Avg Latency (ms)':<30} "
            f"{metrics.baseline_avg_latency_ms:<15} "
            f"{metrics.treatment_avg_latency_ms:<15} "
            f"{metrics.latency_change_ms:+<15}"
        )

        lines.append("")
        lines.append(
            f"{'Sample Size (txns)':<30} "
            f"{metrics.baseline_transactions:<15,} "
            f"{metrics.treatment_transactions:<15,}"
        )

        lines.append("")

        return "\n".join(lines)


class ChartDataExporter:
    """
    Exports chart data in formats suitable for external visualization tools.

    Generates JSON/CSV data that can be used with matplotlib, plotly, etc.
    """

    @staticmethod
    def export_time_series_data(metrics: EvaluationMetrics) -> dict:
        """
        Export time series data for charting.

        Args:
            metrics: Evaluation metrics

        Returns:
            Dictionary with time series data
        """
        return {
            "authorization_rate": {
                "baseline": float(metrics.baseline_auth_rate),
                "treatment": float(metrics.treatment_auth_rate),
            },
            "retry_rate": {
                "baseline": float(metrics.baseline_retry_rate),
                "treatment": float(metrics.treatment_retry_rate),
            },
            "wasted_retry_rate": {
                "baseline": float(metrics.baseline_wasted_retry_rate),
                "treatment": float(metrics.treatment_wasted_retry_rate),
            },
            "avg_latency_ms": {
                "baseline": metrics.baseline_avg_latency_ms,
                "treatment": metrics.treatment_avg_latency_ms,
            },
        }

    @staticmethod
    def export_lift_data(metrics: EvaluationMetrics) -> dict:
        """
        Export lift/change data for charting.

        Args:
            metrics: Evaluation metrics

        Returns:
            Dictionary with lift data
        """
        return {
            "auth_rate_lift_pp": float(metrics.auth_rate_lift_pp),
            "net_approval_uplift_count": metrics.net_approval_uplift_count,
            "net_approval_uplift_pct": float(metrics.net_approval_uplift_pct),
            "retry_rate_change_pp": float(metrics.retry_rate_change_pp),
            "wasted_retry_reduction_pp": float(
                metrics.wasted_retry_reduction_pp
            ),
            "latency_change_ms": metrics.latency_change_ms,
        }

    @staticmethod
    def export_financial_data(metrics: EvaluationMetrics) -> dict:
        """
        Export financial impact data for charting.

        Args:
            metrics: Evaluation metrics

        Returns:
            Dictionary with financial data
        """
        return {
            "estimated_revenue_lift": float(metrics.estimated_revenue_lift)
            if metrics.estimated_revenue_lift
            else None,
            "estimated_cost_savings": float(metrics.estimated_cost_savings)
            if metrics.estimated_cost_savings
            else None,
            "estimated_net_benefit": float(metrics.estimated_net_benefit)
            if metrics.estimated_net_benefit
            else None,
        }

    @staticmethod
    def export_csv_data(metrics: EvaluationMetrics) -> str:
        """
        Export metrics as CSV format.

        Args:
            metrics: Evaluation metrics

        Returns:
            CSV string
        """
        lines = []
        lines.append("metric,baseline,treatment,change")

        # Authorization rate
        lines.append(
            f"authorization_rate,{metrics.baseline_auth_rate},{metrics.treatment_auth_rate},{metrics.auth_rate_lift_pp}"
        )

        # Retry rate
        lines.append(
            f"retry_rate,{metrics.baseline_retry_rate},{metrics.treatment_retry_rate},{metrics.retry_rate_change_pp}"
        )

        # Wasted retry rate
        lines.append(
            f"wasted_retry_rate,{metrics.baseline_wasted_retry_rate},{metrics.treatment_wasted_retry_rate},{metrics.wasted_retry_reduction_pp}"
        )

        # Latency
        lines.append(
            f"avg_latency_ms,{metrics.baseline_avg_latency_ms},{metrics.treatment_avg_latency_ms},{metrics.latency_change_ms}"
        )

        return "\n".join(lines)


def generate_all_charts(metrics: EvaluationMetrics) -> str:
    """
    Generate all text-based charts.

    Args:
        metrics: Evaluation metrics

    Returns:
        Combined chart output
    """
    generator = TextChartGenerator()

    charts = []
    charts.append(generator.metrics_summary_table(metrics))
    charts.append(generator.authorization_rate_comparison(metrics))
    charts.append(generator.retry_rate_comparison(metrics))
    charts.append(generator.wasted_retry_comparison(metrics))
    charts.append(generator.latency_comparison(metrics))
    charts.append(generator.financial_impact_summary(metrics))

    return "\n".join(charts)
