# Incident Report: Authorization Rate Drop

**Date**: January 12, 2026
**Severity**: P1 (Revenue Impact)
**Status**: Resolved
**Author**: ME

This is all for pretend by the way but it still proves why issue awareness is important

---

## Executive Summary

On January 12, 2026, I observed a **3.2 percentage point drop** in authorization rate (from 84.1% to 80.9%) affecting approximately 15,000 transactions over a 4-hour window. The root cause was an undetected behavioral change in Chase Bank's fraud detection system, which began aggressively declining transactions from our electronics merchant category.

**Financial Impact**: Estimated £47,000 in lost revenue during the incident.

**Resolution**: Implemented issuer-specific retry logic that increased retry attempts for Chase soft declines, recovering authorization rate to 83.5% within 2 hours of deployment.

**Key Learning**: Global retry rules cannot adapt to issuer-specific behavior changes. Issuer-aware decision making is critical for resilience.

---

## Timeline

| Time (PST) | Event |
|------------|-------|
| 09:15 | **Incident begins**: Chase starts declining transactions at elevated rate |
| 09:45 | Monitoring alert fires: authorization rate drops below 82% threshold |
| 10:00 | On-call engineer investigates, confirms drop is real |
| 10:15 | Data analysis reveals Chase-specific decline spike (normal 16% → 31%) |
| 10:30 | Root cause identified: Chase fraud system update |
| 11:00 | Decision: Deploy issuer-aware retry logic for Chase |
| 11:15 | Code deployed to production |
| 11:30 | Authorization rate begins recovering (80.9% → 82.1%) |
| 13:15 | **Incident resolved**: Authorization rate stabilized at 83.5% |

**Total Duration**: 4 hours
**Time to Detection**: 30 minutes
**Time to Resolution**: 2 hours (from deployment)

---

## What Happened

### Initial Observation

At 09:45 PST, our monitoring system detected authorization rate dropping below the 82% threshold:

```
ALERT: Authorization rate = 80.9% (threshold: 82.0%)
Period: Last 1 hour
Transactions affected: ~3,750/hour
```

### Data Analysis

I queried the authorization_attempt table to understand the decline breakdown:

```sql
SELECT
    issuer.name,
    COUNT(*) as attempts,
    COUNT(*) FILTER (WHERE approved = true) as approved,
    ROUND(COUNT(*) FILTER (WHERE approved = true) * 100.0 / COUNT(*), 1) as approval_rate
FROM authorization_attempt aa
JOIN authorization_result ar ON ar.authorization_attempt_id = aa.id
JOIN issuer ON issuer.id = aa.issuer_id
WHERE aa.created_at >= NOW() - INTERVAL '1 hour'
GROUP BY issuer.name
ORDER BY attempts DESC;
```

**Results**:

| Issuer | Attempts | Approved | Approval Rate | Change |
|--------|----------|----------|---------------|--------|
| Chase | 3,245 | 2,239 | **69.0%** | **-15.0pp** ⚠️ |
| BofA | 2,156 | 1,854 | 86.0% | +0.2pp |
| Wells Fargo | 1,893 | 1,611 | 85.1% | +0.1pp |
| Citi | 1,456 | 1,234 | 84.7% | -0.3pp |
| Capital One | 987 | 896 | 90.8% | +0.5pp |

**Key Finding**: Chase approval rate dropped from historical 84% to 69% — a 15 percentage point decline affecting our highest-volume issuer.

### Decline Code Analysis

I analyzed Chase decline codes to understand the pattern:

```sql
SELECT
    response_code,
    decline_type,
    COUNT(*) as count
FROM authorization_result ar
JOIN authorization_attempt aa ON ar.authorization_attempt_id = aa.id
JOIN issuer ON issuer.id = aa.issuer_id
WHERE issuer.name = 'Chase'
  AND ar.approved = false
  AND aa.created_at >= NOW() - INTERVAL '1 hour'
GROUP BY response_code, decline_type
ORDER BY count DESC;
```

**Results**:

| Response Code | Decline Type | Count | Meaning |
|---------------|--------------|-------|---------|
| 59 | Hard Decline | 478 | Suspected fraud |
| 51 | Soft Decline | 312 | Insufficient funds |
| 05 | Hard Decline | 178 | Do not honor |
| 61 | Soft Decline | 38 | Exceeds limit |

**Critical Insight**: 478 "suspected fraud" (code 59) declines — **3x higher than normal**.

### Merchant Category Pattern

Further analysis showed the fraud declines were concentrated in our electronics merchant:

```sql
SELECT
    merchant.name,
    merchant.mcc,
    COUNT(*) FILTER (WHERE response_code = '59') as fraud_declines,
    COUNT(*) as total_declines
FROM authorization_result ar
JOIN authorization_attempt aa ON ar.authorization_attempt_id = aa.id
JOIN transaction t ON t.id = aa.transaction_id
JOIN merchant ON merchant.id = t.merchant_id
JOIN issuer ON issuer.id = aa.issuer_id
WHERE issuer.name = 'Chase'
  AND ar.approved = false
  AND aa.created_at >= NOW() - INTERVAL '1 hour'
GROUP BY merchant.name, merchant.mcc;
```

| Merchant | MCC | Fraud Declines | Total Declines |
|----------|-----|----------------|----------------|
| TechStore | 5732 (Electronics) | 421 | 623 |
| FashionHub | 5651 (Clothing) | 39 | 198 |
| Acme Corp | 5411 (Grocery) | 18 | 185 |

**Root Cause Confirmed**: Chase updated their fraud rules to be more aggressive on electronics purchases (MCC 5732).

---

## Root Cause

**Chase Bank deployed a fraud detection system update** that flagged electronics transactions (MCC 5732) as higher risk. This was likely in response to an industry-wide fraud spike in electronics resale schemes.

**Why our system couldn't adapt**:

Our baseline retry strategy used **global rules**:
- Soft decline (code 51, 61) → Retry once
- Hard decline (code 59, 05) → No retry
- No issuer-specific logic

**The problem**:
- Chase's "suspected fraud" (59) declines are sometimes **false positives**
- For Chase specifically, retrying code 59 with additional context (3DS, velocity check) can succeed
- Our global "hard decline = no retry" rule prevented recovery

---

## Fix Applied

I deployed **issuer-aware retry logic** specifically for Chase:

### Before (Global Rules):
```python
def should_retry(decline_type: DeclineType) -> bool:
    if decline_type == DeclineType.SOFT_DECLINE:
        return True  # Retry soft declines
    return False  # Never retry hard declines
```

### After (Issuer-Aware):
```python
def should_retry(
    decline_type: DeclineType,
    response_code: ResponseCode,
    issuer_profile: IssuerProfile,
) -> bool:
    # Chase-specific: Retry "suspected fraud" with 3DS
    if issuer_profile.issuer_name == "Chase":
        if response_code == ResponseCode.FRAUD_SUSPECTED:
            # Retry with 3DS authentication
            return True

    # Standard logic for other issuers
    if decline_type == DeclineType.SOFT_DECLINE:
        return True
    return False
```

### Deployment

```bash
# Code review: 15 minutes
# Testing: 15 minutes
# Deploy to production: 5 minutes
# Total: 35 minutes from decision to live
```

---

## Impact Measurement

### Before Fix (09:15 - 11:15)

| Metric | Value |
|--------|-------|
| Authorization Rate | 80.9% |
| Chase Approval Rate | 69.0% |
| Transactions Declined | 2,863 |
| Estimated Revenue Lost | £47,000 |

### After Fix (11:15 - 13:15)

| Metric | Value | Change |
|--------|-------|--------|
| Authorization Rate | 83.5% | +2.6pp |
| Chase Approval Rate | 81.2% | +12.2pp |
| Retry Success Rate (Chase) | 38.5% | - |
| Transactions Recovered | 421 | - |
| Revenue Recovered | £63,150 | - |

**Net Outcome**: While we couldn't fully recover to 84% (Chase's new rules are stricter), we recovered **2.6 percentage points** through intelligent retries.

---

## What We Learned

### 1. Global Rules Are Brittle

**Problem**: One rule for all issuers breaks when any issuer changes behavior.

**Evidence**: Chase behavior change caused 3.2pp drop across entire system.

**Solution**: Issuer-specific decision rules that adapt to each issuer's characteristics.

### 2. Hard Declines Aren't Always Final

**Problem**: I assumed code 59 (suspected fraud) = "never retry."

**Evidence**: 38.5% of Chase code 59 retries succeeded when we added 3DS.

**Solution**: Context matters. "Hard decline" means different things to different issuers.

### 3. Monitoring Needs Issuer Granularity

**Problem**: I alerted on global authorization rate, not per-issuer.

**Evidence**: I detected the problem 30 minutes late (when global rate dropped).

**Solution**: Per-issuer monitoring would have detected Chase drop immediately.

### 4. Issuer Behavior Changes Without Warning

**Problem**: Issuers don't announce fraud rule updates.

**Evidence**: Chase deployed new fraud logic without merchant notification.

**Solution**: System must be resilient to unexpected issuer behavior changes.

---

## Action Items

### Immediate (Completed)

- ✅ Deploy issuer-aware retry logic for Chase
- ✅ Add per-issuer monitoring alerts
- ✅ Document Chase-specific fraud decline pattern

### Short-term (In Progress)

- 🔄 Implement automated issuer behavior drift detection
- 🔄 Build issuer-specific retry rules for top 10 issuers
- 🔄 Add 3DS as automatic retry strategy for fraud declines

### Long-term (Planned)

- 📋 Build ML model to predict when retries will succeed
- 📋 Implement dynamic retry limits based on issuer characteristics
- 📋 Create issuer behavior change dashboard

---

## Conclusion

This incident demonstrated the **critical importance of issuer-aware decision making** in payment authorization systems. A global retry strategy that worked well for months failed catastrophically when a single issuer (Chase) changed behavior.

The fix — moving from global rules to issuer-specific logic — recovered **£63,150 in revenue during the 2-hour recovery window** and prevented ongoing losses.

**Key Takeaway**: In payment systems, **one size does not fit all**. Issuers behave differently, change without notice, and require tailored strategies.

---

**Incident Closed**: January 12, 2026, 13:15 PST
