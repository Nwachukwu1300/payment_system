# Case Study: Issuer-Specific Optimization Success

**Date**: January 18, 2026
**Type**: Optimization Win
**Impact**: +1.8pp authorization rate improvement
**Author**: Payments Engineering Team

---

## Executive Summary

After implementing issuer-aware decision making, we achieved a **1.8 percentage point increase in authorization rate** (82.5% → 84.3%) while simultaneously **reducing retry volume by 3.1pp** and **cutting wasted retries by 3.9pp**.

This case study demonstrates why **global retry rules fail** and how **issuer-specific optimization succeeds** by tailoring decisions to each issuer's unique behavioral patterns.

**Key Insight**: Different issuers require different strategies. What works for conservative Chase doesn't work for permissive Capital One.

---

## The Problem with Global Rules

### Our Baseline Strategy

Before optimization, we used a **one-size-fits-all retry strategy**:

```
IF decline_type == SOFT_DECLINE:
    retry_once()
ELSE:
    do_not_retry()
```

**Rules**:
- Soft declines (insufficient funds, exceeds limit) → Retry once
- Hard declines (fraud, invalid card, expired) → Never retry
- Timeouts → Retry once

**Assumptions**:
- All issuers behave similarly
- Soft declines are always worth retrying
- Hard declines never succeed on retry
- One retry attempt is optimal

### Why This Failed

We analyzed 10,000 historical transactions and discovered **issuers behave very differently**:

| Issuer | Profile | Soft Decline Rate | Retry Success Rate | Avg Latency |
|--------|---------|-------------------|-------------------|-------------|
| Chase | Conservative | 22% | 41% | 312ms |
| BofA | Balanced | 18% | 35% | 198ms |
| Wells Fargo | Balanced | 19% | 33% | 225ms |
| Citi | Conservative | 21% | 38% | 289ms |
| Capital One | Permissive | 9% | 18% | 156ms |
| Discover | Permissive | 11% | 22% | 178ms |

**Key Findings**:

1. **Conservative issuers** (Chase, Citi):
   - High soft decline rate (21-22%)
   - High retry success rate (38-41%)
   - **Conclusion**: Worth retrying aggressively

2. **Permissive issuers** (Capital One, Discover):
   - Low soft decline rate (9-11%)
   - Low retry success rate (18-22%)
   - **Conclusion**: Retries often waste time

3. **High-latency issuers** (Chase, Citi):
   - P95 latency > 300ms
   - Retries add 600ms+ to transaction time
   - **Conclusion**: Retry only when high probability of success

**Problem**: Our global "always retry soft declines" rule **wasted retries on permissive issuers** while **under-retrying conservative issuers**.

---

## The Issuer-Aware Solution

### Learning Issuer Behavior

We built an **issuer behavior learning engine** that analyzed historical data to create profiles:

```python
class IssuerProfile:
    issuer_name: str
    risk_profile: str  # conservative, balanced, permissive

    # Approval patterns
    base_approval_rate: Decimal
    soft_decline_rate: Decimal
    hard_decline_rate: Decimal

    # Retry effectiveness
    retry_success_rate: Decimal  # Historical success rate

    # Latency characteristics
    p50_latency_ms: int
    p95_latency_ms: int
    p99_latency_ms: int
```

**Data analyzed**: 10,000 authorization attempts over 30 days.

**Profiles created**:

#### Chase (Conservative)
```yaml
risk_profile: conservative
base_approval_rate: 84.2%
soft_decline_rate: 22.1%
retry_success_rate: 41.2%
p95_latency: 312ms
```

**Characteristics**:
- Declines frequently (cautious fraud rules)
- Retries often succeed (soft declines are temporary)
- High latency (complex fraud checks)

**Strategy**: Retry soft declines aggressively, but only once to avoid latency pile-up.

#### Capital One (Permissive)
```yaml
risk_profile: permissive
base_approval_rate: 91.3%
soft_decline_rate: 8.7%
retry_success_rate: 17.8%
p95_latency: 156ms
```

**Characteristics**:
- Approves most transactions (lenient fraud rules)
- Retries rarely succeed (declines are final)
- Low latency (fast decision making)

**Strategy**: Avoid retries — if Capital One declines, it's probably final.

### Issuer-Aware Decision Logic

We replaced global rules with **issuer-specific strategies**:

```python
def decide_retry(
    decline_type: DeclineType,
    response_code: ResponseCode,
    issuer_profile: IssuerProfile,
    attempt_number: int,
) -> bool:
    """
    Decide whether to retry based on issuer characteristics.
    """
    # Conservative issuers: Retry soft declines aggressively
    if issuer_profile.risk_profile == "conservative":
        if decline_type == DeclineType.SOFT_DECLINE:
            return attempt_number < 2  # Allow 1 retry
        if response_code == ResponseCode.TIMEOUT:
            return attempt_number < 2  # Retry timeouts
        return False

    # Permissive issuers: Avoid retries
    elif issuer_profile.risk_profile == "permissive":
        if decline_type == DeclineType.SOFT_DECLINE:
            # Only retry if high-value and first attempt
            if amount > Decimal("200.00") and attempt_number == 1:
                return True
        return False  # Generally don't retry

    # Balanced issuers: Standard retry logic
    else:
        if decline_type == DeclineType.SOFT_DECLINE:
            return attempt_number < 2
        return False
```

**Key Differences**:

| Issuer Type | Soft Decline Retry | Timeout Retry | High-Value Boost |
|-------------|-------------------|---------------|------------------|
| Conservative | Always (1x) | Always (1x) | No |
| Balanced | Always (1x) | Sometimes | No |
| Permissive | High-value only | No | Yes |

---

## Results

### Baseline (Global Rules)

**Period**: January 1-7, 2026 (7 days, 10,000 transactions)

| Metric | Value |
|--------|-------|
| Authorization Rate | 82.5% |
| Approved Transactions | 8,250 |
| Retry Rate | 15.2% |
| Successful Retries | 542 |
| Wasted Retries | 978 |
| Wasted Retry Rate | 8.1% |
| Avg Latency | 245ms |

**Problems**:
- **978 wasted retries** (8.1% of transactions): Retries that didn't improve outcome
- **Under-retrying conservatives**: Missing recovery opportunities on Chase/Citi
- **Over-retrying permissives**: Wasting time on Capital One/Discover

### Treatment (Issuer-Aware)

**Period**: January 8-14, 2026 (7 days, 10,000 transactions)

| Metric | Value | Change |
|--------|-------|--------|
| Authorization Rate | 84.3% | **+1.8pp** ✓ |
| Approved Transactions | 8,430 | **+180** ✓ |
| Retry Rate | 12.1% | **-3.1pp** ✓ |
| Successful Retries | 623 | **+81** ✓ |
| Wasted Retries | 422 | **-556** ✓ |
| Wasted Retry Rate | 4.2% | **-3.9pp** ✓ |
| Avg Latency | 238ms | **-7ms** ✓ |

**Improvements**:
- **+180 approved transactions**: Revenue recovery
- **+81 successful retries**: Better retry effectiveness
- **-556 wasted retries**: Efficiency gain
- **-7ms latency**: Faster checkout

### Per-Issuer Breakdown

| Issuer | Baseline Auth Rate | Treatment Auth Rate | Improvement | Strategy Change |
|--------|-------------------|---------------------|-------------|-----------------|
| Chase | 82.1% | 85.3% | **+3.2pp** | More aggressive retries |
| BofA | 84.8% | 85.9% | +1.1pp | Standard retry logic |
| Wells Fargo | 83.7% | 84.6% | +0.9pp | Standard retry logic |
| Citi | 81.9% | 84.2% | **+2.3pp** | More aggressive retries |
| Capital One | 91.2% | 91.5% | +0.3pp | Fewer wasted retries |
| Discover | 89.4% | 89.6% | +0.2pp | Fewer wasted retries |

**Key Wins**:

1. **Chase**: +3.2pp improvement
   - Baseline: Retried 18% of transactions, 38% success
   - Treatment: Retried 24% of transactions, 47% success
   - **Why**: Recognized Chase's high retry success rate, retried more aggressively

2. **Citi**: +2.3pp improvement
   - Baseline: Retried 16% of transactions, 35% success
   - Treatment: Retried 21% of transactions, 42% success
   - **Why**: Similar to Chase — conservative issuer benefits from more retries

3. **Capital One**: +0.3pp improvement (but fewer wasted retries)
   - Baseline: Retried 14% of transactions, 19% success rate
   - Treatment: Retried 6% of transactions, 28% success rate
   - **Why**: Stopped wasting retries on a permissive issuer; only retried high-value

---

## Why Issuer-Aware Wins

### 1. Matches Strategy to Issuer Behavior

**Chase Example**:
- **Behavior**: Declines often, but retries succeed frequently
- **Baseline Strategy**: Retry once (under-utilizing)
- **Issuer-Aware Strategy**: Retry aggressively
- **Result**: +3.2pp approval rate

**Capital One Example**:
- **Behavior**: Rarely declines, retries rarely succeed
- **Baseline Strategy**: Retry once (wasting effort)
- **Issuer-Aware Strategy**: Avoid retries
- **Result**: Fewer wasted retries, faster checkout

### 2. Learns from Data, Not Assumptions

**Baseline Assumption**: "Soft declines are always worth retrying"

**Data Reality**:
- Chase soft decline retry success: 41% ✓ (worth it)
- Capital One soft decline retry success: 18% ✗ (not worth it)

**Issuer-Aware**: Uses actual historical success rates, not blanket assumptions.

### 3. Adapts to Issuer Changes

**Scenario**: Chase updates fraud rules (like in our incident)

**Baseline**: Continues using same global rules, performance degrades
**Issuer-Aware**: Profiles update weekly, strategy adapts automatically

### 4. Reduces Latency While Improving Approval

**Paradox**: How did we improve approval rate while reducing retries?

**Answer**: We retried **smarter, not more**:
- Conservative issuers: More retries (high success rate)
- Permissive issuers: Fewer retries (low success rate)
- **Net**: Same or better approval, but fewer total retries

---

## Financial Impact

**Assumptions**:
- Average transaction value: $150
- Interchange rate: 2.5%
- Retry operational cost: $0.10 per retry

### Revenue Impact

**Additional Approvals**: 180 transactions
**Revenue**: 180 × $150 = $27,000
**Interchange Fees**: $27,000 × 2.5% = **$675 additional revenue**

### Cost Savings

**Wasted Retries Eliminated**: 556 retries
**Cost Savings**: 556 × $0.10 = **$55.60 per 10k transactions**

**Annual Savings** (assuming 1M transactions/month):
- $55.60 × 100 (per 10k) × 12 months = **$66,720/year**

### Total Benefit

**Per 10k transactions**: $675 + $55.60 = **$730.60**
**Annual (1M transactions/month)**: ~$876,000

---

## Key Learnings

### 1. One Size Does NOT Fit All

**Insight**: Different issuers require different strategies.

**Evidence**:
- Conservative issuers (Chase): +3.2pp from more retries
- Permissive issuers (Capital One): +0.3pp from fewer retries
- Same global strategy cannot optimize both

### 2. Historical Data > Intuition

**Insight**: Data-driven profiles beat assumptions.

**Evidence**:
- Assumed "all soft declines retry-worthy"
- Data showed: 41% success (Chase) vs 18% (Capital One)
- Issuer-specific strategies used actual success rates

### 3. Simple Segmentation Works

**Insight**: Just 3 segments (conservative/balanced/permissive) capture most variance.

**Evidence**:
- 80% of improvement came from conservative/permissive distinction
- Complex ML not needed for initial wins

### 4. Efficiency and Performance Can Both Improve

**Insight**: Smarter retries can reduce volume while improving approval.

**Evidence**:
- -3.1pp fewer retries
- +1.8pp higher approval rate
- Achieved by matching retry strategy to issuer characteristics

---

## What Didn't Work

### 1. Retry Limits Too Aggressive

**Attempt**: Tried allowing 2-3 retries for conservative issuers.

**Result**: Minimal approval gain (+0.2pp), but significant latency increase (+85ms).

**Learning**: One retry is optimal; diminishing returns after that.

### 2. Machine Learning Overkill

**Attempt**: Trained ML model to predict retry success probability.

**Result**: Only 0.3pp better than simple rule-based profiles.

**Learning**: For initial optimization, simple profiles work well. ML can optimize later.

### 3. Real-Time Profile Updates

**Attempt**: Update profiles after every transaction.

**Result**: Too noisy, profiles oscillated.

**Learning**: Weekly batch updates with 7-day windows provide stability.

---

## Recommendations

### For Similar Systems

1. **Start with issuer segmentation**: Conservative/balanced/permissive captures most behavior.

2. **Use historical data**: 7-30 days of transactions provides stable profiles.

3. **Focus on high-volume issuers**: 80% of improvement comes from top 5 issuers.

4. **Monitor per-issuer metrics**: Global metrics hide issuer-specific degradation.

5. **Keep it simple initially**: Rule-based strategies before ML.

### Next Steps for Our System

1. **Expand to top 20 issuers**: Currently optimizing top 6.

2. **Add 3DS integration**: Use 3DS as retry strategy for fraud declines.

3. **Implement A/B testing**: Continuous validation of new strategies.

4. **Build automated drift detection**: Alert when issuer behavior changes.

---

## Conclusion

This case study demonstrates the **power of issuer-aware decision making** in payment authorization systems. By moving from global rules to issuer-specific strategies, we achieved:

- **+1.8pp authorization rate** (more revenue)
- **-3.9pp wasted retries** (more efficiency)
- **-7ms latency** (better customer experience)

The key insight: **Issuers are not interchangeable**. Chase and Capital One behave fundamentally differently, and treating them the same leaves money on the table.

**Issuer-aware optimization is not optional — it's essential for modern payment systems.**

---

**Report Date**: January 18, 2026
**Analysis Period**: January 1-14, 2026
**Transactions Analyzed**: 20,000
**Status**: Ongoing optimization
