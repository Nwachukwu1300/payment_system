"""
Payment Authorization Dashboard.

Simple Streamlit dashboard for operational investigation.
Focus: insight over visualization.
"""

import asyncio
from datetime import datetime, timedelta

import streamlit as st
from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from analytics.investigations import InvestigationQueries
from analytics.metrics import MetricsCalculator
from analytics.validation import DataValidator
from src.core.config import get_settings

# Page config
st.set_page_config(
    page_title="Payment Authorization Analytics",
    page_icon="💳",
    layout="wide",
)

# Get database connection
settings = get_settings()
engine = create_async_engine(settings.database_url, echo=False)
async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def get_session():
    """Get database session."""
    async with async_session() as session:
        yield session


async def load_metrics():
    """Load core metrics."""
    async for session in get_session():
        calculator = MetricsCalculator(session)
        return await calculator.get_authorization_metrics()


async def load_issuer_metrics():
    """Load issuer metrics."""
    async for session in get_session():
        calculator = MetricsCalculator(session)
        return await calculator.get_issuer_metrics()


async def load_response_code_metrics():
    """Load response code metrics."""
    async for session in get_session():
        calculator = MetricsCalculator(session)
        return await calculator.get_response_code_metrics()


async def load_validation_warnings():
    """Load validation warnings."""
    async for session in get_session():
        validator = DataValidator(session)
        return await validator.validate_all()


async def load_approval_drops():
    """Load issuers with approval drops."""
    async for session in get_session():
        investigator = InvestigationQueries(session)
        return await investigator.find_issuers_with_approval_drops()


async def load_problematic_codes():
    """Load problematic response codes."""
    async for session in get_session():
        investigator = InvestigationQueries(session)
        from decimal import Decimal

        return await investigator.find_problematic_response_codes(
            hours_back=24, min_percentage=Decimal("1.0")
        )


async def load_wasted_retries():
    """Load wasted retry patterns."""
    async for session in get_session():
        investigator = InvestigationQueries(session)
        return await investigator.find_wasted_retry_patterns()


async def load_latency_anomalies():
    """Load latency anomalies."""
    async for session in get_session():
        investigator = InvestigationQueries(session)
        return await investigator.find_issuer_latency_anomalies()


# Title
st.title("💳 Payment Authorization Analytics")

# Tabs
tab1, tab2 = st.tabs(["📊 Executive View", "🔍 Investigation View"])

# Executive View
with tab1:
    st.header("Executive Summary")

    # Load metrics
    metrics = asyncio.run(load_metrics())

    # Key metrics
    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.metric(
            "Approval Rate",
            f"{metrics.approval_rate}%",
            help="Percentage of transactions ultimately approved",
        )

    with col2:
        st.metric(
            "Total Transactions",
            f"{metrics.total_transactions:,}",
            help="Total transactions processed",
        )

    with col3:
        st.metric(
            "Retry Recovery Rate",
            f"{metrics.retry_recovery_rate}%",
            help="Percentage of declined txns recovered by retry",
        )

    with col4:
        st.metric(
            "Wasted Retry Rate",
            f"{metrics.wasted_retry_rate}%",
            help="Percentage of retries that still failed",
        )

    st.divider()

    # Validation warnings
    st.subheader("⚠️ Data Validation")
    warnings = asyncio.run(load_validation_warnings())

    if not warnings:
        st.success("✅ All validation checks passed")
    else:
        for warning in warnings:
            if warning.severity == "error":
                st.error(f"**{warning.category}**: {warning.message}")
                st.caption(warning.details)
            elif warning.severity == "warning":
                st.warning(f"**{warning.category}**: {warning.message}")
                st.caption(warning.details)
            else:
                st.info(f"**{warning.category}**: {warning.message}")
                st.caption(warning.details)

    st.divider()

    # Top movers
    st.subheader("📉 Approval Rate Drops (Last 24h)")
    approval_drops = asyncio.run(load_approval_drops())

    if not approval_drops:
        st.info("No significant approval drops detected")
    else:
        for drop in approval_drops[:5]:  # Top 5
            col1, col2, col3 = st.columns([2, 1, 1])
            with col1:
                st.write(f"**{drop.issuer_name}** ({drop.issuer_code})")
            with col2:
                st.write(
                    f"{drop.previous_approval_rate}% → {drop.current_approval_rate}%"
                )
            with col3:
                st.error(f"↓ {drop.drop_percentage_points} pp")

    st.divider()

    # Breakdown
    col1, col2 = st.columns(2)

    with col1:
        st.subheader("📊 Approval Breakdown")
        st.write(f"**Approved:** {metrics.approved_transactions:,}")
        st.write(f"**Declined:** {metrics.declined_transactions:,}")
        st.write(f"  - Soft: {metrics.soft_declines:,}")
        st.write(f"  - Hard: {metrics.hard_declines:,}")

    with col2:
        st.subheader("🔄 Retry Performance")
        st.write(f"**Transactions with Retries:** {metrics.transactions_with_retries:,}")
        st.write(f"**Total Retries:** {metrics.total_retries:,}")
        st.write(f"**Recovered by Retry:** {metrics.recovered_by_retry:,}")
        st.write(f"**Wasted Retries:** {metrics.wasted_retries:,}")

# Investigation View
with tab2:
    st.header("Operational Investigation")

    # Issuer Performance
    st.subheader("🏦 Issuer Performance")
    issuer_metrics = asyncio.run(load_issuer_metrics())

    if issuer_metrics:
        # Create table
        issuer_data = []
        for issuer in issuer_metrics:
            issuer_data.append(
                {
                    "Issuer": issuer.issuer_name,
                    "Code": issuer.issuer_code,
                    "Attempts": issuer.total_attempts,
                    "Approval Rate": f"{issuer.approval_rate}%",
                    "Avg Latency": f"{issuer.avg_latency_ms}ms",
                    "Timeouts": issuer.timeout_count,
                    "Unavailable": issuer.unavailable_count,
                }
            )

        st.dataframe(issuer_data, use_container_width=True)
    else:
        st.info("No issuer data available")

    st.divider()

    # Response Code Analysis
    st.subheader("📋 Response Code Analysis")
    response_metrics = asyncio.run(load_response_code_metrics())

    if response_metrics:
        # Top response codes
        top_codes = response_metrics[:10]
        code_data = []
        for code in top_codes:
            retry_info = (
                f"{code.retry_success_rate}%"
                if code.retry_success_rate is not None
                else "N/A"
            )
            code_data.append(
                {
                    "Code": code.response_code,
                    "Type": code.decline_type,
                    "Count": code.count,
                    "% of Total": f"{code.percentage}%",
                    "Retried": code.retried_count,
                    "Retry Success": retry_info,
                }
            )

        st.dataframe(code_data, use_container_width=True)
    else:
        st.info("No response code data available")

    st.divider()

    # Problematic Response Codes
    st.subheader("⚠️ Problematic Response Codes (Last 24h)")
    problematic = asyncio.run(load_problematic_codes())

    if problematic:
        for code in problematic[:5]:
            col1, col2, col3 = st.columns([2, 1, 1])
            with col1:
                st.write(f"**{code.response_code}**: {code.decline_reason}")
            with col2:
                st.write(f"{code.count:,} declines")
            with col3:
                st.write(f"{code.percentage_of_declines}% of declines")
    else:
        st.info("No problematic response codes found")

    st.divider()

    # Wasted Retries
    st.subheader("❌ Wasted Retry Patterns")
    wasted = asyncio.run(load_wasted_retries())

    if wasted:
        for pattern in wasted[:5]:
            col1, col2, col3 = st.columns([2, 1, 1])
            with col1:
                st.write(
                    f"**{pattern.initial_response_code}**: {pattern.initial_decline_reason}"
                )
            with col2:
                st.write(f"{pattern.retry_count} retries")
            with col3:
                st.error(f"{pattern.recovery_rate}% recovery")
    else:
        st.info("No wasted retry patterns found")

    st.divider()

    # Latency Anomalies
    st.subheader("🐌 Latency Anomalies")
    anomalies = asyncio.run(load_latency_anomalies())

    if anomalies:
        for anomaly in anomalies:
            col1, col2, col3 = st.columns([2, 1, 1])
            with col1:
                st.write(f"**{anomaly.issuer_name}**")
            with col2:
                st.write(
                    f"{anomaly.baseline_p95_latency_ms}ms → {anomaly.current_p95_latency_ms}ms"
                )
            with col3:
                st.error(f"+{anomaly.latency_increase_pct}%")
    else:
        st.info("No latency anomalies detected")

# Footer
st.divider()
st.caption("Payment Authorization Simulator - Stage 7 Analytics")
