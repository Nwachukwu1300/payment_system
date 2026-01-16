# Stage 4: Retry and Routing Metrics

## Overview

This document provides SQL queries for measuring the effectiveness of the global retry and routing baseline implemented in Stage 4.

**These metrics establish the baseline performance that future ML-based optimization should beat.**

## Core Metrics

### 1. Overall Retry Statistics

```sql
-- Total transactions and retry statistics
SELECT
  COUNT(DISTINCT t.id) as total_transactions,
  COUNT(a.id) as total_attempts,
  SUM(CASE WHEN a.is_retry THEN 1 ELSE 0 END) as retry_attempts,
  ROUND(1.0 * SUM(CASE WHEN a.is_retry THEN 1 ELSE 0 END) / COUNT(DISTINCT t.id), 2) as avg_retries_per_transaction
FROM transaction t
JOIN authorization_attempt a ON a.transaction_id = t.id;
```

### 2. Approval Rate by Attempt Number

```sql
-- Approval rate for each attempt (1st, 2nd, 3rd)
SELECT
  a.attempt_number,
  COUNT(*) as total_attempts,
  SUM(CASE WHEN r.approved THEN 1 ELSE 0 END) as approved,
  ROUND(100.0 * SUM(CASE WHEN r.approved THEN 1 ELSE 0 END) / COUNT(*), 2) as approval_rate
FROM authorization_attempt a
JOIN authorization_result r ON r.authorization_attempt_id = a.id
GROUP BY a.attempt_number
ORDER BY a.attempt_number;
```

**Expected baseline:**
- Attempt 1: ~76% approval (varies by issuer mix)
- Attempt 2: Lower (retries are for declined transactions)
- Attempt 3: Even lower

### 3. Retry Recovery Rate

**Key Metric:** How many transactions were declined on first attempt but approved on retry?

```sql
-- Retry recovery: transactions that failed initially but succeeded on retry
WITH first_attempt AS (
  SELECT
    a.transaction_id,
    r.approved as first_approved
  FROM authorization_attempt a
  JOIN authorization_result r ON r.authorization_attempt_id = a.id
  WHERE a.attempt_number = 1
),
final_result AS (
  SELECT
    a.transaction_id,
    MAX(a.attempt_number) as max_attempts,
    BOOL_OR(r.approved) as eventually_approved
  FROM authorization_attempt a
  JOIN authorization_result r ON r.authorization_attempt_id = a.id
  GROUP BY a.transaction_id
)
SELECT
  COUNT(*) as total_transactions,
  SUM(CASE WHEN NOT fa.first_approved AND fr.eventually_approved THEN 1 ELSE 0 END) as recovered_by_retry,
  ROUND(100.0 * SUM(CASE WHEN NOT fa.first_approved AND fr.eventually_approved THEN 1 ELSE 0 END) /
        SUM(CASE WHEN NOT fa.first_approved THEN 1 ELSE 0 END), 2) as recovery_rate_pct
FROM first_attempt fa
JOIN final_result fr ON fr.transaction_id = fa.transaction_id
WHERE NOT fa.first_approved;
```

**Baseline target:**
- Recovery rate: 5-10% (global rules are naive)
- This is the metric ML should improve dramatically

### 4. Approval Uplift from Retries

```sql
-- Compare approval rate with and without retries
WITH first_attempt_only AS (
  SELECT
    COUNT(*) as total,
    SUM(CASE WHEN r.approved THEN 1 ELSE 0 END) as approved
  FROM authorization_attempt a
  JOIN authorization_result r ON r.authorization_attempt_id = a.id
  WHERE a.attempt_number = 1
),
with_retries AS (
  SELECT
    COUNT(DISTINCT a.transaction_id) as total,
    COUNT(DISTINCT CASE WHEN r.approved THEN a.transaction_id END) as approved
  FROM authorization_attempt a
  JOIN authorization_result r ON r.authorization_attempt_id = a.id
)
SELECT
  ROUND(100.0 * fao.approved / fao.total, 2) as first_attempt_approval_rate,
  ROUND(100.0 * wr.approved / wr.total, 2) as with_retries_approval_rate,
  ROUND(100.0 * wr.approved / wr.total - 100.0 * fao.approved / fao.total, 2) as uplift_percentage_points
FROM first_attempt_only fao, with_retries wr;
```

**Baseline expectation:**
- Uplift: 2-4 percentage points
- ML optimization target: 8-12 percentage points

### 5. Retry Reason Distribution

```sql
-- Why are we retrying?
SELECT
  retry_reason,
  COUNT(*) as retry_count,
  ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) as percentage
FROM authorization_attempt
WHERE is_retry = true
GROUP BY retry_reason
ORDER BY retry_count DESC;
```

**Expected distribution:**
- TIMEOUT: Most common (always retry)
- ISSUER_UNAVAILABLE: Second most common (always retry)
- SOFT_DECLINE: Less common (selective retry)
- NETWORK_ERROR: Rare

### 6. Wasted Retries

**Key Efficiency Metric:** Retries that didn't result in approval

```sql
-- Transactions that were retried but still declined
WITH transaction_attempts AS (
  SELECT
    a.transaction_id,
    MAX(a.attempt_number) as total_attempts,
    BOOL_OR(r.approved) as eventually_approved
  FROM authorization_attempt a
  JOIN authorization_result r ON r.authorization_attempt_id = a.id
  GROUP BY a.transaction_id
)
SELECT
  COUNT(*) as transactions_with_retries,
  SUM(CASE WHEN NOT eventually_approved THEN 1 ELSE 0 END) as failed_after_retries,
  ROUND(100.0 * SUM(CASE WHEN NOT eventually_approved THEN 1 ELSE 0 END) / COUNT(*), 2) as wasted_retry_rate
FROM transaction_attempts
WHERE total_attempts > 1;
```

**Baseline expectation:**
- Wasted retry rate: 60-80% (global rules are naive)
- ML target: <30% (smarter retry decisions)

### 7. Routing Strategy Performance

```sql
-- Approval rate by routing strategy
SELECT
  a.routing_strategy,
  COUNT(*) as total_attempts,
  SUM(CASE WHEN r.approved THEN 1 ELSE 0 END) as approved,
  ROUND(100.0 * SUM(CASE WHEN r.approved THEN 1 ELSE 0 END) / COUNT(*), 2) as approval_rate
FROM authorization_attempt a
JOIN authorization_result r ON r.authorization_attempt_id = a.id
GROUP BY a.routing_strategy
ORDER BY total_attempts DESC;
```

**Expected baseline:**
- "primary": ~76% (first attempt)
- "fallback_attempt_2": Lower (retries for declined transactions)
- "fallback_attempt_3": Even lower

### 8. Acquirer Performance Comparison

```sql
-- Approval rate by acquirer
SELECT
  acq.name,
  acq.acquirer_code,
  COUNT(*) as total_attempts,
  SUM(CASE WHEN r.approved THEN 1 ELSE 0 END) as approved,
  ROUND(100.0 * SUM(CASE WHEN r.approved THEN 1 ELSE 0 END) / COUNT(*), 2) as approval_rate,
  ROUND(AVG(r.latency_ms), 0) as avg_latency_ms
FROM authorization_attempt a
JOIN authorization_result r ON r.authorization_attempt_id = a.id
JOIN acquirer acq ON acq.id = a.acquirer_id
GROUP BY acq.name, acq.acquirer_code
ORDER BY approval_rate DESC;
```

**Baseline:**
- All acquirers should have similar approval rates (naive routing)
- ML can learn which acquirers perform better for specific scenarios

### 9. Retry Chain Analysis

```sql
-- Examine complete retry chains
WITH RECURSIVE retry_chain AS (
  -- Base case: first attempts
  SELECT
    a.id as attempt_id,
    a.transaction_id,
    a.attempt_number,
    a.is_retry,
    a.retry_reason,
    r.approved,
    r.response_code,
    a.routing_strategy
  FROM authorization_attempt a
  JOIN authorization_result r ON r.authorization_attempt_id = a.id
  WHERE a.attempt_number = 1

  UNION ALL

  -- Recursive case: follow retry chain
  SELECT
    a.id,
    a.transaction_id,
    a.attempt_number,
    a.is_retry,
    a.retry_reason,
    r.approved,
    r.response_code,
    a.routing_strategy
  FROM authorization_attempt a
  JOIN authorization_result r ON r.authorization_attempt_id = a.id
  JOIN retry_chain rc ON rc.attempt_id = a.previous_attempt_id
)
SELECT * FROM retry_chain
WHERE transaction_id = 'YOUR-TRANSACTION-ID'  -- Replace with specific ID
ORDER BY attempt_number;
```

### 10. Response Code Analysis for Retries

```sql
-- Which response codes led to retries, and what was the outcome?
SELECT
  r1.response_code as initial_response_code,
  a2.retry_reason,
  COUNT(*) as retry_count,
  SUM(CASE WHEN r2.approved THEN 1 ELSE 0 END) as successful_retries,
  ROUND(100.0 * SUM(CASE WHEN r2.approved THEN 1 ELSE 0 END) / COUNT(*), 2) as retry_success_rate
FROM authorization_attempt a1
JOIN authorization_result r1 ON r1.authorization_attempt_id = a1.id
JOIN authorization_attempt a2 ON a2.previous_attempt_id = a1.id
JOIN authorization_result r2 ON r2.authorization_attempt_id = a2.id
WHERE a1.attempt_number = 1 AND a2.is_retry = true
GROUP BY r1.response_code, a2.retry_reason
ORDER BY retry_count DESC;
```

**Insights:**
- TIMEOUT (68) → retry → should have moderate success
- ISSUER_UNAVAILABLE (91) → retry → should have high success
- INSUFFICIENT_FUNDS (51) → never retried (hard decline)

## Baseline Performance Targets

Based on Stage 4 global rules:

| Metric | Baseline Target | ML Goal |
|--------|----------------|---------|
| Overall Approval Rate | 76-78% | 82-85% |
| Retry Recovery Rate | 5-10% | 20-30% |
| Approval Uplift from Retries | 2-4 pp | 8-12 pp |
| Wasted Retry Rate | 60-80% | <30% |
| Avg Retries per Transaction | 0.15-0.25 | 0.3-0.5 (more selective) |

**pp = percentage points**

## Time-Series Analysis

### Approval Rate Over Time

```sql
-- Approval rate by hour (to see if retry logic helps during peak times)
SELECT
  EXTRACT(HOUR FROM a.created_at) as hour_of_day,
  COUNT(*) as total_attempts,
  SUM(CASE WHEN r.approved THEN 1 ELSE 0 END) as approved,
  ROUND(100.0 * SUM(CASE WHEN r.approved THEN 1 ELSE 0 END) / COUNT(*), 2) as approval_rate
FROM authorization_attempt a
JOIN authorization_result r ON r.authorization_attempt_id = a.id
GROUP BY EXTRACT(HOUR FROM a.created_at)
ORDER BY hour_of_day;
```

## Export Data for ML Training

```sql
-- Complete dataset for ML model training
SELECT
  t.id as transaction_id,
  t.amount,
  t.currency,
  t.customer_country,
  t.mcc,
  a.attempt_number,
  a.is_retry,
  a.retry_reason,
  a.routing_strategy,
  i.issuer_code,
  acq.acquirer_code,
  n.network_code,
  r.approved,
  r.response_code,
  r.decline_type,
  r.latency_ms,
  EXTRACT(HOUR FROM t.created_at) as hour_of_day,
  EXTRACT(DOW FROM t.created_at) as day_of_week
FROM transaction t
JOIN authorization_attempt a ON a.transaction_id = t.id
JOIN authorization_result r ON r.authorization_attempt_id = a.id
JOIN issuer i ON i.id = a.issuer_id
JOIN acquirer acq ON acq.id = a.acquirer_id
JOIN card_network n ON n.id = a.network_id
ORDER BY t.created_at, a.attempt_number;
```

## Dashboard Queries

### Summary Dashboard

```sql
-- Complete summary for dashboard
WITH stats AS (
  SELECT
    COUNT(DISTINCT t.id) as total_transactions,
    COUNT(a.id) as total_attempts,
    SUM(CASE WHEN a.is_retry THEN 1 ELSE 0 END) as total_retries,
    COUNT(DISTINCT CASE WHEN r.approved THEN t.id END) as approved_transactions,
    SUM(CASE WHEN r.approved THEN 1 ELSE 0 END) as approved_attempts,
    ROUND(AVG(r.latency_ms), 0) as avg_latency_ms
  FROM transaction t
  JOIN authorization_attempt a ON a.transaction_id = t.id
  JOIN authorization_result r ON r.authorization_attempt_id = a.id
)
SELECT
  total_transactions,
  total_attempts,
  total_retries,
  ROUND(1.0 * total_retries / total_transactions, 2) as avg_retries_per_txn,
  ROUND(100.0 * approved_transactions / total_transactions, 2) as transaction_approval_rate,
  ROUND(100.0 * approved_attempts / total_attempts, 2) as attempt_approval_rate,
  avg_latency_ms
FROM stats;
```

## Performance Comparison Script

Run this after generating data to compare baseline vs target:

```sql
-- Comprehensive performance report
SELECT
  'Total Transactions' as metric,
  COUNT(DISTINCT transaction_id)::text as value
FROM authorization_attempt
UNION ALL
SELECT
  'Total Authorization Attempts',
  COUNT(*)::text
FROM authorization_attempt
UNION ALL
SELECT
  'Transactions with Retries',
  COUNT(DISTINCT transaction_id)::text
FROM authorization_attempt
WHERE is_retry = true
UNION ALL
SELECT
  'Transaction Approval Rate (%)',
  ROUND(100.0 * COUNT(DISTINCT CASE WHEN r.approved THEN a.transaction_id END) /
        COUNT(DISTINCT a.transaction_id), 2)::text
FROM authorization_attempt a
JOIN authorization_result r ON r.authorization_attempt_id = a.id
UNION ALL
SELECT
  'First Attempt Approval Rate (%)',
  ROUND(100.0 * SUM(CASE WHEN r.approved THEN 1 ELSE 0 END) / COUNT(*), 2)::text
FROM authorization_attempt a
JOIN authorization_result r ON r.authorization_attempt_id = a.id
WHERE a.attempt_number = 1;
```

---

## Usage

1. Run simulation to generate data:
   ```bash
   docker compose exec app python -m src.simulation.cli 1000
   ```

2. Connect to database:
   ```bash
   docker compose exec db psql -U postgres -d payment_sim
   ```

3. Run queries from this document to analyze baseline performance

4. Save results as baseline metrics

5. After implementing ML optimization (Stage 5+), re-run queries to measure improvement

---

**Remember:** These metrics represent the BASELINE. The goal is to beat them with intelligent optimization!
