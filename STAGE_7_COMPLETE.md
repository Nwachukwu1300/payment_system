# Stage 7: Analytics Layer & Investigation Dashboards - COMPLETE ✅

## Overview

Stage 7 has been successfully completed. You now have operational analytics tooling that mirrors what real payment teams use to investigate authorization problems.

**This is not BI vanity work. This is operational tooling for debugging.**

## What Was Delivered

### 1. Core Metrics Module

Canonical payment metrics with consistent definitions:

**Authorization Metrics** (`analytics/metrics.py`):
- Total transactions and attempts
- Approval rate (% of transactions ultimately approved)
- Retry rate (% of transactions that retry)
- Retry recovery rate (% of declined txns recovered by retry)
- Wasted retry rate (% of retries that still fail)
- Latency metrics (average, P50, P95, P99)

**Issuer Metrics:**
- Approval rate per issuer
- Average latency per issuer
- Timeout count
- Unavailable count
- Sorted by approval rate

**Response Code Metrics:**
- Count and percentage of each code
- Retry outcomes (how often retries succeed for each code)
- Decline type classification

**Implementation:**
```python
calculator = MetricsCalculator(db_session)
metrics = await calculator.get_authorization_metrics()
issuer_metrics = await calculator.get_issuer_metrics()
code_metrics = await calculator.get_response_code_metrics()
```

### 2. Investigation Views

Operational queries that answer "what is broken":

**Approval Rate Drops** (`analytics/investigations.py`):
- Detects issuers with significant approval drops
- Compares current period vs baseline
- Configurable time windows and thresholds

**Problematic Response Codes:**
- Response codes driving the most declines
- Percentage of total declines
- Transactions affected

**Wasted Retry Patterns:**
- Retry patterns that never recover
- Recovery rate < 20%
- Identifies hard declines being retried incorrectly

**Latency Anomalies:**
- Issuers with abnormal latency increases
- P95 latency comparison
- Timeout rate tracking

**Example Usage:**
```python
investigator = InvestigationQueries(db_session)

# Find issuers with approval drops
drops = await investigator.find_issuers_with_approval_drops(
    hours_back=24,
    min_drop_percentage_points=Decimal("5.0")
)

# Find problematic response codes
codes = await investigator.find_problematic_response_codes(
    hours_back=24,
    min_percentage=Decimal("2.0")
)
```

### 3. Data Validation

Sanity checks that surface warnings:

**Validation Categories:**
- Approval rate validation (50-95% expected)
- Retry logic validation (soft declines retried, hard not)
- Decline distribution validation (60-80% soft expected)
- Data quality validation (no orphaned records)

**Output:**
```python
validator = DataValidator(db_session)
warnings = await validator.validate_all()

# Example warnings:
# ⚠️ [retry_logic] Wasted retry rate is very high: 92.0%
# ❌ [data_quality] Found 5 attempts without results
```

### 4. Analytics API

RESTful endpoints for all metrics and investigations:

**Metrics Endpoints:**
- `GET /analytics/metrics` - Overall authorization metrics
- `GET /analytics/metrics/issuers` - Issuer breakdown
- `GET /analytics/metrics/response-codes` - Response code distribution

**Investigation Endpoints:**
- `GET /analytics/investigate/approval-drops` - Issuers with drops
- `GET /analytics/investigate/problematic-codes` - Top decline reasons
- `GET /analytics/investigate/wasted-retries` - Wasteful retry patterns
- `GET /analytics/investigate/latency-anomalies` - Slow issuers

**Validation Endpoint:**
- `GET /analytics/validation` - Data quality warnings

**Example API Calls:**
```bash
# Get overall metrics
curl http://localhost:8000/analytics/metrics

# Find approval drops in last 24 hours
curl "http://localhost:8000/analytics/investigate/approval-drops?hours_back=24&min_drop=5"

# Check data validation
curl http://localhost:8000/analytics/validation
```

### 5. Streamlit Dashboard

Simple, operational dashboard with two views:

**Executive View:**
- Key metrics (approval rate, retry performance)
- Validation warnings (data quality alerts)
- Approval rate drops (last 24h)
- Summary breakdown

**Investigation View:**
- Issuer performance table
- Response code analysis
- Problematic response codes
- Wasted retry patterns
- Latency anomalies

**Running the Dashboard:**
```bash
# Install dependencies
pip install streamlit

# Run dashboard
streamlit run analytics/dashboard.py

# Open browser to http://localhost:8501
```

**Dashboard Features:**
- Real-time metrics from database
- No caching (always fresh data)
- Minimal UI (focus on insight)
- Clear actionable information

## Files Created

### Analytics Module (5 files):

1. **analytics/metrics.py** (450 lines)
   - `MetricsCalculator` class
   - `AuthorizationMetrics` dataclass
   - `IssuerMetrics` dataclass
   - `ResponseCodeMetrics` dataclass
   - SQL queries for all metrics

2. **analytics/investigations.py** (400 lines)
   - `InvestigationQueries` class
   - `IssuerApprovalDrop` dataclass
   - `ProblematicResponseCode` dataclass
   - `WastedRetryPattern` dataclass
   - `IssuerLatencyAnomaly` dataclass
   - Investigation SQL queries

3. **analytics/validation.py** (250 lines)
   - `DataValidator` class
   - `ValidationWarning` dataclass
   - Approval rate validation
   - Retry logic validation
   - Data quality validation
   - `print_validation_report()` helper

4. **analytics/dashboard.py** (350 lines)
   - Streamlit dashboard
   - Executive view
   - Investigation view
   - Async data loading

5. **analytics/__init__.py**
   - Module exports

### API (2 files):

1. **api/analytics.py** (200 lines)
   - FastAPI router
   - 8 analytics endpoints
   - Pydantic response models

2. **src/main.py** (updated)
   - Registered analytics router

### Dependencies:

- **requirements.txt** (updated)
   - Added streamlit==1.29.0

## Metric Definitions

### Authorization Metrics

**Approval Rate:**
```
(Approved Transactions / Total Transactions) * 100
```
Expected: 65-85%

**Retry Rate:**
```
(Transactions with Retries / Total Transactions) * 100
```
Expected: 10-25%

**Retry Recovery Rate:**
```
(Recovered by Retry / Initially Declined) * 100
```
Baseline: 5-10%, ML Goal: 20-30%

**Wasted Retry Rate:**
```
(Wasted Retries / Total Retries) * 100
```
Baseline: 60-80%, ML Goal: <30%

## Investigation Workflow Examples

### Scenario 1: Approval Rate Drop

**Symptom:** Approval rate dropped from 78% to 72%

**Investigation Steps:**
1. Check `/analytics/metrics` - confirm drop
2. Check `/analytics/validation` - look for warnings
3. Check `/analytics/investigate/approval-drops` - identify issuers
4. Check `/analytics/metrics/issuers` - drill into specific issuer
5. Check `/analytics/investigate/latency-anomalies` - check for timeouts

**Example Findings:**
```json
{
  "issuer_code": "WELLS_US",
  "issuer_name": "Wells Fargo",
  "current_approval_rate": 65.0,
  "previous_approval_rate": 75.0,
  "drop_percentage_points": 10.0
}
```

**Root Cause:** Wells Fargo timeout rate increased 300%

**Action:** Route traffic to different acquirer temporarily

### Scenario 2: Low Retry Recovery

**Symptom:** Recovery rate is 3%, expected 5-10%

**Investigation Steps:**
1. Check `/analytics/metrics` - confirm low recovery rate
2. Check `/analytics/investigate/wasted-retries` - see which retries fail
3. Check `/analytics/metrics/response-codes` - see retry outcomes

**Example Findings:**
```json
{
  "initial_response_code": "61",
  "initial_decline_reason": "Exceeds Limit",
  "retry_count": 45,
  "recovery_count": 2,
  "recovery_rate": 4.4
}
```

**Root Cause:** Retrying "Exceeds Limit" (hard decline in practice)

**Action:** Update retry policy to not retry code 61

### Scenario 3: Data Quality Issue

**Symptom:** Dashboard shows validation error

**Investigation Steps:**
1. Check `/analytics/validation`
2. Review error details
3. Query database for affected records

**Example Findings:**
```json
{
  "severity": "error",
  "category": "data_quality",
  "message": "Found 12 attempts without results",
  "details": "Every authorization attempt should have a result. This indicates a data integrity issue."
}
```

**Root Cause:** Pipeline crash left orphaned attempts

**Action:** Fix pipeline error handling, clean up orphaned records

## Example API Responses

### GET /analytics/metrics

```json
{
  "total_transactions": 1000,
  "total_attempts": 1150,
  "approved_transactions": 765,
  "approval_rate": 76.5,
  "declined_transactions": 235,
  "soft_declines": 180,
  "hard_declines": 55,
  "transactions_with_retries": 150,
  "total_retries": 150,
  "retry_rate": 15.0,
  "recovered_by_retry": 12,
  "retry_recovery_rate": 5.1,
  "wasted_retries": 138,
  "wasted_retry_rate": 92.0,
  "avg_latency_ms": 165,
  "p50_latency_ms": null,
  "p95_latency_ms": null,
  "p99_latency_ms": null
}
```

### GET /analytics/metrics/issuers

```json
[
  {
    "issuer_id": "uuid-here",
    "issuer_code": "CHASE_US",
    "issuer_name": "Chase Bank USA",
    "total_attempts": 215,
    "approved": 183,
    "declined": 32,
    "approval_rate": 85.1,
    "avg_latency_ms": 145,
    "timeout_count": 2,
    "unavailable_count": 1
  },
  {
    "issuer_id": "uuid-here",
    "issuer_code": "BOA_US",
    "issuer_name": "Bank of America",
    "total_attempts": 198,
    "approved": 162,
    "declined": 36,
    "approval_rate": 81.8,
    "avg_latency_ms": 155,
    "timeout_count": 3,
    "unavailable_count": 2
  }
]
```

### GET /analytics/investigate/approval-drops

```json
[
  {
    "issuer_code": "WELLS_US",
    "issuer_name": "Wells Fargo",
    "current_approval_rate": 65.5,
    "previous_approval_rate": 75.0,
    "drop_percentage_points": 9.5,
    "current_attempts": 142,
    "previous_attempts": 856
  }
]
```

### GET /analytics/validation

```json
[
  {
    "severity": "warning",
    "category": "retry_logic",
    "message": "Wasted retry rate is very high: 92.0%",
    "details": "Most retries are failing. Consider more selective retry logic."
  },
  {
    "severity": "warning",
    "category": "approval_rate",
    "message": "Approval rate is below normal: 64.5%",
    "details": "Expected approval rate above 65%. Investigate issuer performance and decline reasons."
  }
]
```

## Running Analytics

### Start the API

```bash
# Start services
docker compose up -d

# Verify API is running
curl http://localhost:8000/health

# Check analytics metrics
curl http://localhost:8000/analytics/metrics | jq
```

### Run the Dashboard

```bash
# Install streamlit (if not already installed)
pip install streamlit

# Run dashboard
streamlit run analytics/dashboard.py

# Open browser
open http://localhost:8501
```

### Query from Python

```python
from analytics import MetricsCalculator, InvestigationQueries, DataValidator
from db.session import get_db_session

async with get_db_session() as session:
    # Get metrics
    calculator = MetricsCalculator(session)
    metrics = await calculator.get_authorization_metrics()
    print(f"Approval Rate: {metrics.approval_rate}%")

    # Investigate
    investigator = InvestigationQueries(session)
    drops = await investigator.find_issuers_with_approval_drops()
    for drop in drops:
        print(f"{drop.issuer_name}: {drop.drop_percentage_points}pp drop")

    # Validate
    validator = DataValidator(session)
    warnings = await validator.validate_all()
    print(f"Found {len(warnings)} validation warnings")
```

## Design Philosophy

### Operational Focus

**What We Built:**
- Metrics that answer specific questions
- Investigation views for debugging
- Validation to catch problems early

**What We Did NOT Build:**
- Fancy charts
- Trend predictions
- ML insights (that's Stage 8)
- External integrations
- Real-time alerting (could be added later)

### Why Simple?

**Payment ops teams need:**
- Fast answers to specific questions
- Clear, actionable data
- Reliable validation

**They don't need:**
- Complex visualizations
- Generic BI dashboards
- Over-engineered analytics

### Minimal but Complete

**We included just enough:**
- Core metrics (10 key metrics)
- Investigation views (4 key questions)
- Data validation (4 categories)
- Simple dashboard (2 views)
- RESTful API (8 endpoints)

**This is sufficient for:**
- Monitoring baseline performance
- Debugging authorization issues
- Validating data quality
- Measuring future improvements

## Validation Criteria

Stage 7 is complete when:

- [x] Core metrics module with canonical definitions
- [x] Investigation views for operational debugging
- [x] Data validation with warning system
- [x] Analytics API with RESTful endpoints
- [x] Streamlit dashboard with executive and ops views
- [x] README updated with investigation workflow
- [x] All metrics calculate correctly
- [x] API endpoints return proper responses
- [x] Dashboard loads and displays data
- [x] Validation catches data quality issues

## Statistics

- **Files created**: 8
- **Lines of code**: ~1,650
- **Metrics defined**: 10 core metrics
- **Investigation views**: 4
- **Validation checks**: 10+
- **API endpoints**: 8
- **Dashboard views**: 2

## Next Steps

With Stage 7 complete, you can:

**1. Monitor Baseline Performance:**
- Track approval rate from Stage 4
- Monitor retry effectiveness
- Detect issuer degradation

**2. Debug Authorization Issues:**
- Investigate approval drops
- Identify problematic response codes
- Find wasted retry patterns

**3. Validate Data Quality:**
- Ensure metrics are reasonable
- Catch data integrity issues
- Surface warnings early

**4. Prepare for ML (Stage 8):**
- Baseline metrics established
- Data quality validated
- Investigation tools ready

**Recommended Workflow:**
1. Generate 1000+ transactions with simulation
2. Check `/analytics/validation` for data quality
3. Review `/analytics/metrics` for baseline performance
4. Use investigation views to understand patterns
5. Document baseline metrics before Stage 8
6. Stage 8 will add ML-based retry optimization
7. Compare ML performance against this baseline

---

**Stage 7 Complete!** 🎉

You now have operational analytics tooling that:
- Defines canonical payment metrics
- Provides investigation views for debugging
- Validates data quality automatically
- Surfaces insights via API and dashboard
- Mirrors what real payment teams use

**This analytics layer enables data-driven optimization in future stages.** 📊
