# Analytics Usage Guide

## Quick Start

### 1. Generate Data

First, generate some transaction data to analyze:

```bash
# Start services
docker compose up -d

# Run migrations
docker compose exec app alembic upgrade head

# Generate 1000 transactions
docker compose exec app python -m src.simulation.cli 1000
```

### 2. Access Analytics

Three ways to access analytics:

**Option A: API Endpoints**
```bash
# Start API server
docker compose exec app uvicorn src.main:app --host 0.0.0.0 --port 8000

# Query metrics
curl http://localhost:8000/analytics/metrics | jq
```

**Option B: Streamlit Dashboard**
```bash
# Install streamlit
pip install streamlit

# Run dashboard
streamlit run analytics/dashboard.py

# Open browser to http://localhost:8501
```

**Option C: Python Code**
```python
from analytics import MetricsCalculator
from db.session import get_db_session

async with get_db_session() as session:
    calculator = MetricsCalculator(session)
    metrics = await calculator.get_authorization_metrics()
    print(f"Approval Rate: {metrics.approval_rate}%")
```

## Common Investigation Scenarios

### Scenario 1: "Why Did Approval Rate Drop?"

**Step 1: Check Overall Metrics**
```bash
curl http://localhost:8000/analytics/metrics | jq '.approval_rate'
# Output: 72.5
```

**Step 2: Find Issuers with Drops**
```bash
curl "http://localhost:8000/analytics/investigate/approval-drops?hours_back=24&min_drop=5" | jq
```

**Step 3: Investigate Specific Issuer**
```bash
curl http://localhost:8000/analytics/metrics/issuers | jq '.[] | select(.issuer_code=="WELLS_US")'
```

**Step 4: Check for Latency Issues**
```bash
curl "http://localhost:8000/analytics/investigate/latency-anomalies" | jq
```

### Scenario 2: "What Are the Main Decline Reasons?"

**Step 1: Get Response Code Distribution**
```bash
curl http://localhost:8000/analytics/metrics/response-codes | jq '[.[] | {code: .response_code, count: .count, percentage: .percentage}] | .[0:10]'
```

**Step 2: Find Problematic Codes**
```bash
curl "http://localhost:8000/analytics/investigate/problematic-codes?min_percentage=2" | jq
```

**Step 3: Check Retry Outcomes**
```bash
curl http://localhost:8000/analytics/metrics/response-codes | jq '.[] | select(.retry_success_rate != null) | {code, retried: .retried_count, success_rate: .retry_success_rate}'
```

### Scenario 3: "Are Our Retries Working?"

**Step 1: Check Retry Metrics**
```bash
curl http://localhost:8000/analytics/metrics | jq '{
  retry_rate: .retry_rate,
  recovery_rate: .retry_recovery_rate,
  wasted_rate: .wasted_retry_rate
}'
```

**Step 2: Find Wasted Patterns**
```bash
curl "http://localhost:8000/analytics/investigate/wasted-retries" | jq
```

**Step 3: Analyze by Response Code**
```bash
curl http://localhost:8000/analytics/metrics/response-codes | jq '.[] | select(.retried_count > 0) | {
  code: .response_code,
  retried: .retried_count,
  success_rate: .retry_success_rate
} | select(.success_rate < 20)'
```

### Scenario 4: "Is Our Data Quality Good?"

**Step 1: Run Validation**
```bash
curl http://localhost:8000/analytics/validation | jq
```

**Step 2: Check for Errors**
```bash
curl http://localhost:8000/analytics/validation | jq '.[] | select(.severity=="error")'
```

**Step 3: Review Warnings**
```bash
curl http://localhost:8000/analytics/validation | jq '.[] | select(.severity=="warning") | {category, message}'
```

## Dashboard Usage

### Executive View

**Use this when:**
- You need a quick health check
- You want to see overall performance
- You're looking for anomalies

**Key Sections:**
1. **Key Metrics** - Approval rate, total transactions, retry performance
2. **Data Validation** - Warnings and errors
3. **Approval Rate Drops** - Issuers with recent degradation
4. **Breakdown** - Approval and retry statistics

### Investigation View

**Use this when:**
- You need to debug a specific issue
- You want detailed breakdowns
- You're investigating issuer performance

**Key Sections:**
1. **Issuer Performance** - Table of all issuers with metrics
2. **Response Code Analysis** - Top codes with retry outcomes
3. **Problematic Response Codes** - Codes driving declines (last 24h)
4. **Wasted Retry Patterns** - Retries with low recovery
5. **Latency Anomalies** - Issuers with performance degradation

## API Endpoint Reference

### Metrics Endpoints

**GET /analytics/metrics**
- Returns: Overall authorization metrics
- Optional params: `start_date`, `end_date`

```bash
curl "http://localhost:8000/analytics/metrics?start_date=2026-01-01T00:00:00"
```

**GET /analytics/metrics/issuers**
- Returns: Metrics by issuer
- Sorted by approval rate descending

**GET /analytics/metrics/response-codes**
- Returns: Metrics by response code
- Includes retry outcomes

### Investigation Endpoints

**GET /analytics/investigate/approval-drops**
- Params:
  - `hours_back` (default: 24)
  - `comparison_hours` (default: 168)
  - `min_drop` (default: 5.0)

```bash
curl "http://localhost:8000/analytics/investigate/approval-drops?hours_back=48&min_drop=3"
```

**GET /analytics/investigate/problematic-codes**
- Params:
  - `hours_back` (default: 24)
  - `min_percentage` (default: 2.0)

**GET /analytics/investigate/wasted-retries**
- Params:
  - `hours_back` (default: 24)
  - `min_retry_count` (default: 5)

**GET /analytics/investigate/latency-anomalies**
- Params:
  - `hours_back` (default: 24)
  - `comparison_hours` (default: 168)
  - `min_increase_pct` (default: 50.0)

### Validation Endpoint

**GET /analytics/validation**
- Returns: List of validation warnings
- Categories: approval_rate, retry_logic, decline_distribution, data_quality

## Python Usage Examples

### Example 1: Daily Report

```python
import asyncio
from analytics import MetricsCalculator, DataValidator
from db.session import get_db_session

async def daily_report():
    async with get_db_session() as session:
        # Get metrics
        calculator = MetricsCalculator(session)
        metrics = await calculator.get_authorization_metrics()

        # Validate
        validator = DataValidator(session)
        warnings = await validator.validate_all()

        # Print report
        print("=" * 60)
        print("DAILY AUTHORIZATION REPORT")
        print("=" * 60)
        print(f"Approval Rate: {metrics.approval_rate}%")
        print(f"Total Transactions: {metrics.total_transactions:,}")
        print(f"Retry Recovery Rate: {metrics.retry_recovery_rate}%")
        print(f"Wasted Retry Rate: {metrics.wasted_retry_rate}%")
        print()

        if warnings:
            print(f"⚠️  {len(warnings)} Validation Warnings:")
            for warning in warnings:
                print(f"  - [{warning.severity}] {warning.message}")
        else:
            print("✅ No validation warnings")

asyncio.run(daily_report())
```

### Example 2: Issuer Performance Report

```python
async def issuer_performance_report():
    async with get_db_session() as session:
        calculator = MetricsCalculator(session)
        issuers = await calculator.get_issuer_metrics()

        print("ISSUER PERFORMANCE REPORT")
        print("-" * 80)
        print(f"{'Issuer':<30} {'Attempts':>10} {'Approval %':>12} {'Latency':>10}")
        print("-" * 80)

        for issuer in issuers:
            print(f"{issuer.issuer_name:<30} {issuer.total_attempts:>10,} "
                  f"{issuer.approval_rate:>11.1f}% {issuer.avg_latency_ms:>9}ms")

asyncio.run(issuer_performance_report())
```

### Example 3: Alert on Approval Drop

```python
async def check_approval_drops():
    async with get_db_session() as session:
        from analytics import InvestigationQueries
        from decimal import Decimal

        investigator = InvestigationQueries(session)
        drops = await investigator.find_issuers_with_approval_drops(
            hours_back=24,
            min_drop_percentage_points=Decimal("5.0")
        )

        if drops:
            print("🚨 APPROVAL RATE ALERT")
            for drop in drops:
                print(f"  - {drop.issuer_name}: {drop.previous_approval_rate}% → "
                      f"{drop.current_approval_rate}% (↓ {drop.drop_percentage_points}pp)")
        else:
            print("✅ No significant approval drops")

asyncio.run(check_approval_drops())
```

## SQL Query Examples

### Query 1: Hourly Approval Rate

```sql
SELECT
    DATE_TRUNC('hour', t.created_at) as hour,
    COUNT(DISTINCT t.id) as transactions,
    COUNT(DISTINCT CASE WHEN r.approved THEN t.id END) as approved,
    ROUND(100.0 * COUNT(DISTINCT CASE WHEN r.approved THEN t.id END) / COUNT(DISTINCT t.id), 2) as approval_rate
FROM transaction t
JOIN authorization_attempt a ON a.transaction_id = t.id
JOIN authorization_result r ON r.authorization_attempt_id = a.id
WHERE t.created_at >= NOW() - INTERVAL '24 hours'
GROUP BY DATE_TRUNC('hour', t.created_at)
ORDER BY hour DESC;
```

### Query 2: Retry Chain Analysis

```sql
WITH RECURSIVE retry_chain AS (
    -- Base case: first attempts
    SELECT
        a.id,
        a.transaction_id,
        a.attempt_number,
        r.approved,
        r.response_code,
        a.retry_reason
    FROM authorization_attempt a
    JOIN authorization_result r ON r.authorization_attempt_id = a.id
    WHERE a.attempt_number = 1

    UNION ALL

    -- Recursive case: follow retries
    SELECT
        a.id,
        a.transaction_id,
        a.attempt_number,
        r.approved,
        r.response_code,
        a.retry_reason
    FROM authorization_attempt a
    JOIN authorization_result r ON r.authorization_attempt_id = a.id
    JOIN retry_chain rc ON rc.id = a.previous_attempt_id
)
SELECT
    transaction_id,
    MAX(attempt_number) as total_attempts,
    BOOL_OR(approved) as eventually_approved,
    STRING_AGG(response_code, ' → ' ORDER BY attempt_number) as response_chain
FROM retry_chain
GROUP BY transaction_id
HAVING MAX(attempt_number) > 1
LIMIT 20;
```

### Query 3: Issuer Comparison

```sql
SELECT
    i.issuer_name,
    COUNT(*) as attempts,
    ROUND(100.0 * SUM(CASE WHEN r.approved THEN 1 ELSE 0 END) / COUNT(*), 2) as approval_rate,
    ROUND(AVG(r.latency_ms), 0) as avg_latency,
    SUM(CASE WHEN r.response_code = '68' THEN 1 ELSE 0 END) as timeouts,
    SUM(CASE WHEN r.response_code = '91' THEN 1 ELSE 0 END) as unavailable
FROM authorization_attempt a
JOIN authorization_result r ON r.authorization_attempt_id = a.id
JOIN issuer i ON i.id = a.issuer_id
WHERE a.created_at >= NOW() - INTERVAL '7 days'
GROUP BY i.issuer_name
ORDER BY approval_rate DESC;
```

## Troubleshooting

### Issue: "No data available"

**Cause:** No transactions in database

**Solution:**
```bash
docker compose exec app python -m src.simulation.cli 100
```

### Issue: "Dashboard won't load"

**Cause:** Missing streamlit dependency

**Solution:**
```bash
pip install streamlit
```

### Issue: "API returns 500 error"

**Cause:** Database connection issue

**Solution:**
```bash
# Check database is running
docker compose ps db

# Check logs
docker compose logs app

# Restart services
docker compose restart
```

### Issue: "Validation shows many errors"

**Cause:** Data quality issues or recent changes

**Solution:**
1. Check `/analytics/validation` for specific errors
2. Review recent code changes
3. Regenerate data with clean simulation
4. Check database integrity

## Best Practices

### 1. Regular Monitoring

Set up a daily check:
```bash
# Add to cron
0 9 * * * curl http://localhost:8000/analytics/validation | mail -s "Analytics Validation" team@example.com
```

### 2. Baseline Establishment

Before making changes, record baseline:
```bash
# Save baseline metrics
curl http://localhost:8000/analytics/metrics > baseline_$(date +%Y%m%d).json
```

### 3. Investigation Documentation

When investigating issues, document:
1. Initial symptom
2. Metrics checked
3. Queries run
4. Root cause found
5. Action taken

### 4. Data Quality First

Always check validation before analyzing:
```bash
# Check data quality first
curl http://localhost:8000/analytics/validation

# Then proceed with analysis
curl http://localhost:8000/analytics/metrics
```

## Next Steps

1. **Generate baseline data** - Run 1000+ transactions
2. **Check validation** - Ensure data quality
3. **Review metrics** - Understand baseline performance
4. **Practice investigations** - Use example scenarios
5. **Monitor regularly** - Set up daily checks
6. **Document findings** - Build investigation playbook

---

**Ready to investigate authorization issues like a payment ops pro!** 🔍
