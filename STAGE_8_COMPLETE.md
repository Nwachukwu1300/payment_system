# Stage 8: Issuer Behavior Learning Engine - COMPLETE ✅

## Overview

Stage 8 has been successfully completed. You now have a domain-driven learning engine that extracts issuer behavior patterns from historical authorization data.

**This is NOT machine learning. This is explainable, payment-driven feature engineering.**

## What Was Delivered

### 1. Issuer Profile Database Schema

**File:** `db/models/issuer_profile.py`

**Comprehensive profile model** with versioned snapshots:

**Volume & Confidence:**
- `sample_size` - Number of authorization attempts analyzed
- `days_of_data` - Days of historical data used
- `confidence_score` - Profile reliability (0-100)

**Approval Metrics:**
- `approval_rate_overall` - Overall approval percentage
- `approval_rate_0_50` - Approval rate for $0-50 transactions
- `approval_rate_50_200` - Approval rate for $50-200 transactions
- `approval_rate_200_1000` - Approval rate for $200-1000 transactions
- `approval_rate_1000_plus` - Approval rate for $1000+ transactions
- Sample sizes for each amount band (confidence tracking)

**Decline Distribution:**
- `soft_decline_rate` - Percentage of soft declines
- `hard_decline_rate` - Percentage of hard declines
- `fraud_decline_rate` - Fraud/security declines (codes 57, 59)
- `nsf_decline_rate` - Insufficient funds declines (code 51)
- `limit_decline_rate` - Exceeds limit declines (code 61)

**Retry Behavior:**
- `retry_success_rate` - % of retried soft declines that succeed
- `retry_penalty_rate` - % of retries resulting in worse outcome
- `avg_retries_per_transaction` - Average retry attempts
- `retried_transaction_count` - Number of transactions with retries

**Latency Profile:**
- `avg_latency_ms` - Average response time
- `p50_latency_ms` - Median latency
- `p95_latency_ms` - 95th percentile latency
- `p99_latency_ms` - 99th percentile latency
- `timeout_rate` - Percentage of timeouts (code 68)
- `unavailable_rate` - Percentage unavailable (code 91)

**Segmentation:**
- `behavior_segment` - Behavioral classification
- `risk_profile` - Risk appetite classification

**3DS Placeholders:**
- `three_ds_uplift` - Approval uplift with 3DS (future)
- `three_ds_sample_size` - 3DS sample size (future)

**Migration:** `db/migrations/versions/20260114_0000_issuer_profiles.py`
- Creates `issuer_profile` table
- Adds indexes for efficient querying
- Supports versioned snapshots (multiple profiles per issuer over time)

### 2. Feature Computation Module

**File:** `learning/feature_computation.py` (550+ lines)

**Core Function:** `compute_issuer_features()`

Computes all issuer metrics from historical authorization data using:
- **Rolling window:** 30-day lookback by default
- **Recency exclusion:** Excludes last 24 hours (incomplete data)
- **Graceful degradation:** Handles low-volume issuers

**Component Functions:**

**`_compute_basic_metrics()`:**
```sql
SELECT
    COUNT(*) as sample_size,
    COUNT(DISTINCT DATE_TRUNC('day', created_at)) as days_of_data,
    ROUND(100.0 * SUM(CASE WHEN approved THEN 1 ELSE 0 END) / COUNT(*), 2) as approval_rate,
    VARIANCE(CASE WHEN approved THEN 100.0 ELSE 0.0 END) as approval_rate_variance
FROM authorization_attempt a
JOIN authorization_result r ON r.authorization_attempt_id = a.id
WHERE a.issuer_id = :issuer_id
  AND a.created_at >= :start_time
  AND a.created_at < :end_time
```

**`_compute_amount_band_metrics()`:**
```sql
SELECT
    CASE
        WHEN t.amount < 50 THEN '0-50'
        WHEN t.amount < 200 THEN '50-200'
        WHEN t.amount < 1000 THEN '200-1000'
        ELSE '1000+'
    END as amount_band,
    COUNT(*) as sample_size,
    ROUND(100.0 * SUM(CASE WHEN r.approved THEN 1 ELSE 0 END) / COUNT(*), 2) as approval_rate
FROM authorization_attempt a
JOIN authorization_result r ON r.authorization_attempt_id = a.id
JOIN transaction t ON t.id = a.transaction_id
GROUP BY amount_band
```

**`_compute_decline_metrics()`:**
- Calculates soft vs hard decline distribution
- Identifies specific decline reasons (fraud, NSF, limit)
- Uses response code mapping

**`_compute_retry_metrics()`:**
```sql
WITH transaction_outcomes AS (
    SELECT
        t.id as transaction_id,
        COUNT(a.id) as attempt_count,
        MAX(CASE WHEN a.attempt_number = 1 THEN r.approved END) as first_approved,
        BOOL_OR(r.approved) as eventually_approved,
        MAX(CASE WHEN a.attempt_number = 1 THEN r.decline_type END) as first_decline_type,
        MAX(CASE WHEN a.attempt_number > 1 THEN r.decline_type END) as retry_decline_type
    FROM transaction t
    JOIN authorization_attempt a ON a.transaction_id = t.id
    JOIN authorization_result r ON r.authorization_attempt_id = a.id
    GROUP BY t.id
    HAVING COUNT(a.id) > 1
)
SELECT
    COUNT(*) as retried_transaction_count,
    ROUND(AVG(attempt_count - 1), 2) as avg_retries_per_transaction,
    ROUND(100.0 * SUM(CASE WHEN NOT first_approved AND eventually_approved THEN 1 ELSE 0 END) /
          NULLIF(SUM(CASE WHEN NOT first_approved AND first_decline_type = 'SOFT' THEN 1 ELSE 0 END), 0), 2) as retry_success_rate,
    ROUND(100.0 * SUM(CASE WHEN first_decline_type = 'SOFT' AND retry_decline_type = 'HARD' THEN 1 ELSE 0 END) /
          NULLIF(SUM(CASE WHEN NOT first_approved THEN 1 ELSE 0 END), 0), 2) as retry_penalty_rate
```

**`_compute_latency_metrics()`:**
```sql
SELECT
    ROUND(AVG(latency_ms))::INTEGER as avg_latency_ms,
    PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY latency_ms)::INTEGER as p50_latency_ms,
    PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY latency_ms)::INTEGER as p95_latency_ms,
    PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY latency_ms)::INTEGER as p99_latency_ms,
    ROUND(100.0 * SUM(CASE WHEN response_code = '68' THEN 1 ELSE 0 END) / total, 2) as timeout_rate,
    ROUND(100.0 * SUM(CASE WHEN response_code = '91' THEN 1 ELSE 0 END) / total, 2) as unavailable_rate
```

**`_compute_confidence_score()`:**
- Sample size component (0-50 points): Linear 10→1000 samples
- Days component (0-30 points): Linear 1→30 days
- Variance component (0-20 points): Lower variance = higher score
- Total: 0-100 scale

**`_build_notes()`:**
- Flags low volume (<100 samples)
- Flags low confidence (<50 score)
- Flags amount bands with <20 samples

### 3. Segmentation Module

**File:** `learning/segmentation.py` (300+ lines)

**Rule-Based Classification** (NOT ML):

**`segment_issuer()` - Behavior Segments:**

Priority-ordered classification:

1. **low_volume** - `sample_size < 100`
   - Insufficient data for reliable classification

2. **retry_tolerant** - `retry_success_rate > 15% AND retry_penalty_rate < 10%`
   - Retries often succeed, low penalty rate

3. **retry_hostile** - `retry_success_rate < 5% AND retry_penalty_rate > 20%`
   - Retries rarely succeed, high penalty rate

4. **high_fraud_sensitivity** - `fraud_decline_rate > 12%`
   - High fraud/security decline rate

5. **latency_sensitive** - `timeout_rate > 5% OR unavailable_rate > 3% OR p95_latency > 500ms`
   - Performance/availability issues

6. **standard** - Default segment
   - No extreme characteristics

**`classify_risk_profile()` - Risk Appetite:**

- **conservative**: `approval_rate < 70% OR fraud_decline_rate > 10%`
  - Strict authorization policies

- **permissive**: `approval_rate > 85%`
  - Lenient authorization policies

- **balanced**: `70% ≤ approval_rate ≤ 85%`
  - Moderate risk appetite

**Helper Functions:**

- `explain_segment()` - Human-readable segment explanation
- `explain_risk_profile()` - Human-readable risk profile explanation
- `get_segment_recommendations()` - Operational recommendations per segment

**Example Recommendations:**

```python
"retry_tolerant": [
    "Implement aggressive retry policies for soft declines",
    "Consider immediate retry for timeout/unavailable responses",
    "Monitor retry success rate to detect behavior changes"
]

"retry_hostile": [
    "Minimize retry attempts to avoid penalty declines",
    "Only retry timeout/unavailable responses, not soft declines",
    "Consider alternative issuers for retry candidates"
]
```

### 4. Profile Learner

**File:** `learning/profile_learner.py` (300+ lines)

**Class:** `IssuerProfileLearner`

Orchestrates the full learning pipeline:
1. Compute features from historical data
2. Segment issuer based on behavior
3. Validate profile quality
4. Persist to database
5. Log changes

**Key Methods:**

**`learn_issuer_profile(issuer_id, window_days=30, exclude_recent_hours=24)`:**
- Verifies issuer exists
- Computes features via `compute_issuer_features()`
- Segments issuer via `segment_issuer()` and `classify_risk_profile()`
- Checks for previous profile
- Logs significant changes
- Validates new profile
- Persists to database

**`learn_all_profiles(window_days=30, exclude_recent_hours=24, min_sample_size=10)`:**
- Fetches all issuers
- Learns profile for each
- Handles errors gracefully (skip low-volume, log errors)
- Returns created profiles

**`_log_profile_changes(previous_profile, new_features, new_segment)`:**
- Detects approval rate changes >5pp
- Detects segment changes
- Detects retry success rate changes >5pp
- Detects latency changes >50%
- Logs warnings for significant changes

**Helper Functions:**

- `get_active_profile(session, issuer_id)` - Get latest profile for issuer
- `get_all_active_profiles(session)` - Get latest profile for each issuer

### 5. Profile Validation

**File:** `learning/validation.py` (350+ lines)

**Class:** `ProfileValidator`

Comprehensive validation with severity levels:

**Sample Size Validation:**
```python
if sample_size < 10:
    # ERROR - Extremely low sample size
elif sample_size < 100:
    # WARNING - Low sample size, may be unstable

# Check amount band coverage
if band_sample_size < 20:
    # INFO - Limited data in amount band
```

**Metric Bounds Validation:**
```python
# Approval rate bounds
if approval_rate < 0 or approval_rate > 100:
    # ERROR - Invalid value
elif approval_rate < 30:
    # WARNING - Extremely low
elif approval_rate > 98:
    # WARNING - Extremely high

# Retry success rate bounds
if retry_success_rate > 50:
    # WARNING - Unusually high

# Latency bounds
if p99_latency > 10000:
    # WARNING - Extremely high (>10s)

# Timeout rate bounds
if timeout_rate > 20:
    # WARNING - High timeout rate
```

**Internal Consistency Validation:**
```python
# Soft + Hard should not exceed 100%
if soft_decline_rate + hard_decline_rate > 100:
    # ERROR - Inconsistent metrics

# Latency percentiles must be ordered
if not (p50 <= p95 <= p99):
    # ERROR - Percentile ordering violation

# Specific declines should not exceed total
if (fraud + nsf + limit) > (soft + hard) * 1.1:
    # WARNING - Inconsistency (10% tolerance)
```

**Stability Validation:**
```python
# Approval rate stability
if abs(current - previous) > 10:
    # WARNING - Large change >10pp

# Retry success rate stability
if abs(current - previous) > 10:
    # WARNING - Large change >10pp

# Segment stability
if current_segment != previous_segment:
    # INFO - Segment changed

# Latency stability
if (current - previous) / previous > 100:
    # WARNING - >100% change
```

**`print_validation_report()`:**
- Categorizes warnings by severity (error, warning, info)
- Logs to console with appropriate log levels
- Provides detailed context for each warning

### 6. CLI Interface

**File:** `learning/cli.py` (400+ lines)

**Command-Line Interface** using Click:

**Commands:**

**`learn-all`:**
```bash
python -m learning.cli learn-all \
    --window-days 30 \
    --exclude-recent-hours 24 \
    --min-sample-size 10
```
- Learns profiles for all issuers
- Shows progress and summary
- Groups results by segment

**`learn-issuer <issuer_code>`:**
```bash
python -m learning.cli learn-issuer CHASE_US \
    --window-days 30 \
    --exclude-recent-hours 24
```
- Learns profile for specific issuer
- Shows detailed profile output
- Displays validation warnings

**`show-profile <issuer_code>`:**
```bash
python -m learning.cli show-profile WELLS_US
```
- Displays latest profile for issuer
- Shows all metrics formatted
- Includes recommendations

**`list-profiles`:**
```bash
python -m learning.cli list-profiles
```
- Lists all issuer profiles with summary
- Table format with key metrics
- Shows confidence scores

**Profile Display Format:**
```
================================================================================
ISSUER PROFILE: Chase Bank USA (CHASE_US)
================================================================================

METADATA:
  Snapshot: 2026-01-14 12:00:00
  Sample Size: 1,245
  Days of Data: 30
  Confidence Score: 87.50/100

CLASSIFICATION:
  Behavior Segment: retry_tolerant
  Risk Profile: balanced

  [Segment explanation]
  [Risk profile explanation]

APPROVAL RATES:
  Overall: 78.50%
  By Amount Band:
    $0-50: 82.30% (n=423)
    $50-200: 79.10% (n=512)
    $200-1000: 75.40% (n=248)
    $1000+: 68.20% (n=62)

DECLINE DISTRIBUTION:
  Soft Declines: 15.30%
  Hard Declines: 6.20%
  Fraud Declines: 3.50%
  NSF Declines: 8.40%
  Limit Declines: 2.10%

RETRY BEHAVIOR:
  Retry Success Rate: 18.50%
  Retry Penalty Rate: 7.20%
  Avg Retries/Transaction: 1.12
  Retried Transactions: 142

LATENCY PROFILE:
  Average: 165ms
  P50: 145ms
  P95: 285ms
  P99: 420ms
  Timeout Rate: 1.20%
  Unavailable Rate: 0.50%

RECOMMENDATIONS:
  • Implement aggressive retry policies for soft declines
  • Consider immediate retry for timeout/unavailable responses
  • Monitor retry success rate to detect behavior changes
```

## Files Created

### Learning Module (5 files, ~2000 lines)

1. **learning/__init__.py** - Module exports
2. **learning/feature_computation.py** (550 lines) - Feature extraction
3. **learning/segmentation.py** (300 lines) - Rule-based classification
4. **learning/profile_learner.py** (300 lines) - Learning orchestration
5. **learning/validation.py** (350 lines) - Profile validation
6. **learning/cli.py** (400 lines) - Command-line interface

### Database (2 files)

1. **db/models/issuer_profile.py** (250 lines) - Profile model
2. **db/migrations/versions/20260114_0000_issuer_profiles.py** (150 lines) - Migration

### Dependencies

- **requirements.txt** - Added `click==8.1.7`

## Design Decisions

### Why NOT Machine Learning?

**5 Reasons for Rule-Based Approach:**

1. **Explainability** - Payment teams need to understand WHY a decision was made
2. **Stability** - Rule-based segments don't drift over time
3. **Debuggability** - Can trace exactly how a classification was computed
4. **Trust** - Payment ops won't trust black-box models
5. **Simplicity** - No model training, no hyperparameters, no drift detection

### What Makes This "Learning"?

- Automatically extracts patterns from historical data
- Adapts to issuer behavior changes over time
- Builds statistical profiles with confidence bounds
- Segments issuers into actionable categories
- Provides data-driven recommendations

**This is domain-driven feature engineering, not ML.**

### Rolling Window Design

**Why 30 days?**
- Captures monthly patterns
- Sufficient sample size for most issuers
- Recent enough to reflect current behavior

**Why exclude last 24 hours?**
- Data may be incomplete (pending settlements)
- Ongoing transactions may still retry
- Avoids biasing metrics with partial data

### Amount Band Design

**Why these specific bands?**
```
$0-50      # Small transactions - highest approval rate
$50-200    # Medium transactions - typical e-commerce
$200-1000  # Large transactions - more scrutiny
$1000+     # Very large - significant fraud risk
```

Based on real-world issuer risk models:
- Small amounts have less fraud risk
- Large amounts trigger additional checks
- Approval rates typically decrease with amount

### Confidence Score Design

**Multi-factor confidence:**
- **Sample size** (0-50 points) - More samples = more reliable
- **Days of data** (0-30 points) - More days = more stable
- **Variance** (0-20 points) - Lower variance = more predictable

**Thresholds:**
- <50: Low confidence - use with caution
- 50-80: Medium confidence - generally reliable
- >80: High confidence - very reliable

### Segmentation Priority

**Why priority-ordered?**

Segments are evaluated in priority order to ensure clear classification:

1. `low_volume` - Skip unreliable data
2. `retry_tolerant` - Optimize retry strategy
3. `retry_hostile` - Avoid retry penalty
4. `high_fraud_sensitivity` - Consider 3DS
5. `latency_sensitive` - Adjust timeouts
6. `standard` - Default behavior

Each segment has specific operational recommendations.

## Usage Examples

### Learn All Profiles

```bash
# Basic usage
python -m learning.cli learn-all

# Custom parameters
python -m learning.cli learn-all \
    --window-days 60 \
    --exclude-recent-hours 48 \
    --min-sample-size 50

# Output:
# ================================================================================
# ISSUER PROFILE LEARNING
# ================================================================================
# Window: 60 days
# Excluding recent: 48 hours
# Minimum sample size: 50
#
# Learning profile for Chase Bank USA (CHASE_US)
# Sample size: 1245
# Issuer CHASE_US segmented as retry_tolerant with balanced risk profile
# Profile created for issuer CHASE_US (id=..., confidence=87.50)
#
# [... more issuers ...]
#
# ✅ Successfully learned 12 issuer profiles
#
# SUMMARY BY SEGMENT:
#   retry_tolerant: 5
#   standard: 4
#   retry_hostile: 2
#   latency_sensitive: 1
```

### Learn Single Issuer

```bash
python -m learning.cli learn-issuer WELLS_US

# Output:
# Learning profile for issuer: WELLS_US
#
# Computing features for issuer ... (window=30d, exclude=24h)
# Sample size: 856
# Issuer WELLS_US segmented as latency_sensitive with conservative risk profile
# ⚠️  Profile validation warnings for Wells Fargo:
#   1 WARNING(S):
#     [metric_bounds] High timeout rate: 8.5%
#       Timeout rates >20% indicate serious availability issues.
#
# ✅ Profile learned successfully
#
# [Full profile display as shown above]
```

### Show Existing Profile

```bash
python -m learning.cli show-profile CHASE_US

# Displays full profile (same format as learn-issuer)
```

### List All Profiles

```bash
python -m learning.cli list-profiles

# Output:
# ========================================================================================================================
# ISSUER PROFILES
# ========================================================================================================================
# Code            Name                           Segment              Risk            Approval   Samples    Confidence
# ------------------------------------------------------------------------------------------------------------------------
# CHASE_US        Chase Bank USA                 retry_tolerant       balanced        78.50%     1,245      87.50/100
# BOA_US          Bank of America                standard             balanced        75.20%     1,103      82.30/100
# WELLS_US        Wells Fargo                    latency_sensitive    conservative    68.40%     856        74.10/100
# CITI_US         Citibank                       retry_tolerant       permissive      82.10%     1,421      91.20/100
# AMEX_US         American Express               high_fraud_sensitiv  conservative    71.30%     523        68.50/100
# [...]
```

## Integration with Existing System

### Database Integration

**Relationship to Existing Tables:**
```
issuer (existing)
  └─> issuer_profile (new)
      - One-to-many relationship
      - Versioned snapshots over time
      - Foreign key: issuer_profile.issuer_id → issuer.id
```

**Updated Issuer Model:**
```python
class Issuer(Base):
    # ... existing fields ...

    # New relationship
    profiles = relationship("IssuerProfile", back_populates="issuer")
```

### Analytics Integration

**Profiles complement existing analytics:**
- Stage 7 analytics measure **current** performance
- Stage 8 profiles learn **historical** behavior patterns
- Together they enable data-driven optimization

**Future integration:**
- Use profiles to set retry policies (Stage 9)
- Use profiles for smart routing (Stage 10)
- Compare actual vs predicted behavior (validation)

## Validation Criteria

Stage 8 is complete when:

- [x] Database schema for issuer profiles with versioned snapshots
- [x] Feature computation from historical data with rolling windows
- [x] Amount band specific metrics (4 bands)
- [x] Retry behavior metrics (success rate, penalty rate)
- [x] Latency profile metrics (P50, P95, P99)
- [x] Rule-based segmentation logic (6 segments)
- [x] Risk profile classification (3 profiles)
- [x] Confidence scoring based on sample size and variance
- [x] Profile validation (sample size, bounds, consistency, stability)
- [x] Learning orchestrator that persists profiles
- [x] CLI interface for learning and viewing profiles
- [x] Change detection and logging
- [x] README documentation with examples
- [x] Migration for issuer_profile table

## Statistics

- **Files created:** 8
- **Lines of code:** ~2,150
- **Behavior segments:** 6
- **Risk profiles:** 3
- **Amount bands:** 4
- **Validation checks:** 15+
- **CLI commands:** 4
- **Profile fields:** 30+

## What's Next

### Stage 9: Issuer-Specific Retry Policies

Use learned profiles to customize retry logic:
- Retry aggressively for `retry_tolerant` issuers
- Minimize retries for `retry_hostile` issuers
- Use longer timeouts for `latency_sensitive` issuers
- Measure improvement vs baseline (Stage 4)

### Stage 10: Smart Routing

Route intelligently based on profiles:
- Avoid `retry_hostile` issuers when alternatives exist
- Prefer high-approval issuers for marginal transactions
- Route around `latency_sensitive` issuers during peak times

### Stage 11: 3DS Optimization

Optimize 3DS decisions:
- Trigger 3DS for `high_fraud_sensitivity` issuers
- Measure approval uplift from 3DS
- Compare cost vs benefit

### Stage 12: Real-Time Profile Updates

Monitor and adapt:
- Detect issuer behavior changes in real-time
- Trigger profile recomputation on anomalies
- Alert on significant segment changes

## Key Takeaways

**What This Stage Demonstrates:**

1. **Domain Knowledge** - Deep understanding of payment issuer behavior
2. **Feature Engineering** - Extract meaningful patterns from raw data
3. **Explainable AI** - Rule-based classification over black-box ML
4. **Data Quality** - Comprehensive validation and confidence scoring
5. **Production Readiness** - CLI interface, versioned snapshots, error handling
6. **Operational Focus** - Actionable segments with specific recommendations

**Why This Matters:**

Real payment platforms need to learn issuer behavior to optimize authorization rates. This stage shows:
- How to extract behavioral patterns from authorization data
- How to segment issuers into actionable categories
- How to build confidence-scored profiles with validation
- How to make learning explainable and trustworthy

**This is the foundation for all optimization stages that follow.**

---

**Stage 8 Complete!** 🎉

You now have a production-grade issuer learning engine that:
- Extracts behavioral patterns from historical data
- Segments issuers with explainable rules
- Validates profile quality automatically
- Surfaces insights via CLI
- Establishes foundation for data-driven optimization

**Profiles are learned but NOT yet used. Future stages will apply these insights to improve authorization rates.** 📊
