# Stage 9: Issuer-Aware Decision Engine - COMPLETE ✅

## Overview

Stage 9 has been successfully completed. You now have an intelligent decision engine that applies learned issuer profiles (from Stage 8) to make authorization decisions.

**All decisions are explainable, logged, and deterministic.**

## What Was Delivered

### 1. Decision Strategy Framework

**File:** `decisions/strategy.py` (700+ lines)

**Two strategies with identical interface:**

**BaselineStrategy:**
- Global rules only (Stage 4 logic)
- Always retry timeout/unavailable
- Always retry soft declines
- Never retry hard declines
- No delay, no intelligence
- No 3DS

**IssuerAwareStrategy:**
- Uses learned issuer profiles
- Segment-specific retry logic
- Delay for latency-sensitive issuers
- 3DS recommendations for fraud-sensitive issuers
- Falls back to baseline when no profile available

**Strategy Switching:**
```python
from decisions.strategy import set_active_strategy, StrategyMode

# Global state
set_active_strategy(StrategyMode.BASELINE)       # Use global rules
set_active_strategy(StrategyMode.ISSUER_AWARE)   # Use profiles
```

### 2. Issuer-Aware Retry Logic

**Rules by Segment:**

**1. Retry Hostile (`retry_success_rate < 5%`, `retry_penalty_rate > 20%`):**
```python
# BASELINE: Retry all soft declines
# ISSUER-AWARE: Only retry timeout/unavailable, NOT soft declines

Decision: should_retry = False (for NSF, code 51)
Reason: "Do not retry soft declines for retry_hostile issuer (success_rate=3%, penalty_rate=25%)"
Profile Metrics: {behavior_segment: retry_hostile, retry_success_rate: 3.0, retry_penalty_rate: 25.0}
Confidence: high

IMPACT: Avoids wasted retry that would likely worsen outcome
```

**2. Retry Tolerant (`retry_success_rate > 15%`, `retry_penalty_rate < 10%`):**
```python
# BASELINE: Retry all soft declines
# ISSUER-AWARE: Aggressive retry with high confidence

Decision: should_retry = True
Reason: "Aggressive retry for retry_tolerant issuer (success_rate=18%, penalty_rate=7%)"
Profile Metrics: {behavior_segment: retry_tolerant, retry_success_rate: 18.0}
Confidence: high

IMPACT: Same as baseline but with higher confidence based on data
```

**3. Latency Sensitive (`timeout_rate > 5%` OR `p95 > 500ms`):**
```python
# BASELINE: Retry immediately (delay=0ms)
# ISSUER-AWARE: Add 2-second delay

Decision: should_retry = True, retry_delay_ms = 2000
Reason: "Delayed retry for latency_sensitive issuer (timeout_rate=8%, p95=650ms)"
Profile Metrics: {behavior_segment: latency_sensitive, timeout_rate: 8.0, p95_latency_ms: 650}
Confidence: medium

IMPACT: Gives slow issuer time to recover, reduces repeat timeouts
```

**4. Low Volume (`sample_size < 100`):**
```python
# Fall back to baseline logic (insufficient data)

Decision: Uses baseline rules
Reason: "Retry soft declines per global policy (low_volume - using baseline)"
Confidence: low
```

**5. Standard (no extreme characteristics):**
```python
# Use baseline logic

Decision: Uses baseline rules
Reason: "Retry soft declines per global policy"
```

### 3. Issuer-Aware Routing

**File:** `decisions/strategy.py` - `decide_routing()` method

**Current Implementation:**
- Considers issuer latency profile
- Selects from available acquirers
- Placeholder for future acquirer performance tracking

**Example:**
```python
# For latency_sensitive issuers
Decision: selected_acquirer_id = <first available>
Reason: "Select acquirer considering latency profile (p95=650ms)"
Profile Metrics: {behavior_segment: latency_sensitive, p95_latency_ms: 650}

# Future: Could prefer low-latency acquirers, avoid slow paths, etc.
```

### 4. 3DS Decision Hooks

**File:** `decisions/strategy.py` - `decide_3ds()` method

**Rules:**

**Rule 1: High Fraud Sensitivity Segment:**
```python
# BASELINE: Never use 3DS
# ISSUER-AWARE: Recommend 3DS

if behavior_segment == "high_fraud_sensitivity":
    Decision: use_3ds = True
    Reason: "Recommend 3DS for high_fraud_sensitivity issuer"
    Confidence: high
```

**Rule 2: High-Value with Low Approval Rate:**
```python
# High-value ($1000+) AND approval_rate < 70% for that amount band

if amount > 1000 and approval_rate_for_amount < 70:
    Decision: use_3ds = True
    Reason: "Recommend 3DS for high-value transaction with low approval rate ($1500, approval=65%)"
    Profile Metrics: {approval_rate_for_amount: 65.0}
    Confidence: medium
```

**Rule 3: Default:**
```python
# All other cases

Decision: use_3ds = False
Reason: "No 3DS needed based on issuer profile"
```

### 5. Decision Models

**File:** `decisions/models.py` (200+ lines)

**DecisionContext:**
```python
@dataclass
class DecisionContext:
    # Transaction details
    transaction_id: UUID
    amount: Decimal
    currency: str
    merchant_id: UUID

    # Issuer details
    issuer_id: UUID
    issuer_code: str
    issuer_name: str

    # Authorization context
    attempt_number: int
    previous_response_code: Optional[str]
    previous_decline_type: Optional[str]
    previous_latency_ms: Optional[int]

    # Issuer profile (if available)
    issuer_profile_id: Optional[UUID]
    behavior_segment: Optional[str]
    retry_success_rate: Optional[Decimal]
    retry_penalty_rate: Optional[Decimal]
    approval_rate_overall: Optional[Decimal]
    approval_rate_for_amount: Optional[Decimal]
    timeout_rate: Optional[Decimal]
    p95_latency_ms: Optional[int]

    # Routing context
    available_acquirers: list[UUID]
    current_acquirer_id: Optional[UUID]
```

**DecisionResult:**
```python
@dataclass
class DecisionResult:
    decision_type: DecisionType  # RETRY, ROUTING, THREE_DS
    strategy_mode: StrategyMode  # BASELINE, ISSUER_AWARE

    # Decision outcomes
    should_retry: Optional[bool]
    retry_delay_ms: Optional[int]
    selected_acquirer_id: Optional[UUID]
    use_3ds: Optional[bool]

    # Explanation
    reason: DecisionReason

    # Metadata
    decision_timestamp: datetime
    processing_time_ms: Optional[int]
```

**DecisionReason:**
```python
@dataclass
class DecisionReason:
    reason_code: str
    reason_message: str

    # Profile metrics used
    profile_metrics: dict[str, any]

    # Rule applied
    rule_name: Optional[str]
    rule_description: Optional[str]

    # Confidence
    confidence: Optional[str]  # "high", "medium", "low"
```

### 6. Decision Logging & Explainability

**File:** `decisions/logger.py` (250+ lines)

**DecisionLogger class:**

```python
class DecisionLogger:
    @staticmethod
    def log_decision(context: DecisionContext, result: DecisionResult):
        """Log decision with full context for audit."""
        log_entry = {
            "transaction_id": str(context.transaction_id),
            "amount": float(context.amount),
            "issuer_code": context.issuer_code,
            "issuer_profile_id": str(context.issuer_profile_id),
            "behavior_segment": context.behavior_segment,
            "profile_metrics": {...},
            "decision": result.to_dict(),
            "decision_timestamp": ...,
            "processing_time_ms": ...,
        }
        logger.info("Decision logged", extra={"decision_log": log_entry})

    @staticmethod
    def log_decision_comparison(context, baseline_result, issuer_aware_result):
        """Compare baseline vs issuer-aware for analysis."""
        comparison = {
            "transaction_id": ...,
            "baseline": baseline_result.to_dict(),
            "issuer_aware": issuer_aware_result.to_dict(),
            "decisions_differ": ...,
        }
        logger.info("Decision comparison", extra={"decision_comparison": comparison})
```

**format_decision_for_display():**
```python
def format_decision_for_display(result: DecisionResult) -> str:
    """Format for human-readable output."""
    # Returns formatted string with:
    # - Decision type and strategy
    # - Outcome (should_retry, delay, etc.)
    # - Reasoning (code, message, rule, confidence)
    # - Profile metrics used
```

### 7. Context Builder

**File:** `decisions/context_builder.py` (200+ lines)

**DecisionContextBuilder class:**

```python
class DecisionContextBuilder:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def build_retry_context(
        self,
        transaction: Transaction,
        previous_attempt: AuthorizationAttempt,
        previous_result: AuthorizationResult,
        issuer: Issuer,
    ) -> DecisionContext:
        """Build context from database entities."""
        # Fetch issuer profile
        profile = await get_active_profile(self.session, issuer.id)

        # Get amount-specific approval rate
        approval_rate_for_amount = profile.approval_rate_for_amount(transaction.amount) if profile else None

        return DecisionContext(
            transaction_id=transaction.id,
            amount=transaction.amount,
            issuer_id=issuer.id,
            issuer_code=issuer.issuer_code,
            # ... all fields populated from entities
            # Profile enrichment
            issuer_profile_id=profile.id if profile else None,
            behavior_segment=profile.behavior_segment if profile else None,
            retry_success_rate=profile.retry_success_rate if profile else None,
            # ...
        )

    async def build_routing_context(...) -> DecisionContext
    async def build_3ds_context(...) -> DecisionContext
```

### 8. Comprehensive Tests

**File:** `tests/test_decisions.py` (500+ lines)

**Test Coverage:**

**Baseline Strategy Tests:**
- ✅ Always retry timeout (68)
- ✅ Always retry unavailable (91)
- ✅ Retry soft declines
- ✅ Never retry hard declines
- ✅ Select first acquirer
- ✅ Never use 3DS

**Issuer-Aware Strategy Tests:**
- ✅ Retry hostile: no retry for soft declines
- ✅ Retry hostile: retry timeout only
- ✅ Retry tolerant: retry aggressively
- ✅ Latency sensitive: add 2s delay
- ✅ Low volume: fall back to baseline
- ✅ 3DS for high fraud sensitivity
- ✅ 3DS for high-value with low approval

**Determinism Tests:**
- ✅ Same context → same decision (baseline)
- ✅ Same context → same decision (issuer-aware)

**Strategy Difference Tests:**
- ✅ Retry hostile differs from baseline for soft declines
- ✅ Latency sensitive differs in delay
- ✅ 3DS recommendations differ

**Running Tests:**
```bash
pytest tests/test_decisions.py -v

# Output:
# test_retry_timeout_always_retries PASSED
# test_retry_hostile_no_retry_soft_decline PASSED
# test_latency_sensitive_adds_delay PASSED
# test_retry_hostile_differs_from_baseline PASSED
# ... 20 tests PASSED
```

### 9. Demo CLI

**File:** `decisions/demo.py` (400+ lines)

**Commands:**

**compare-retry-decisions:**
```bash
python -m decisions.demo compare-retry-decisions

# Compares 4 test cases:
# 1. Standard issuer (baseline behavior)
# 2. Retry Hostile (decisions differ)
# 3. Retry Tolerant (decisions same)
# 4. Latency Sensitive (delay differs)
```

**compare-3ds-decisions:**
```bash
python -m decisions.demo compare-3ds-decisions

# Compares 2 test cases:
# 1. High fraud sensitivity (3DS recommended)
# 2. High-value with low approval (3DS recommended)
```

**show-decision-logging:**
```bash
python -m decisions.demo show-decision-logging

# Demonstrates full decision explainability
# Shows formatted output and JSON logging
```

## Files Created

### Decision Module (6 files, ~2000 lines)

1. **decisions/__init__.py** - Module exports
2. **decisions/models.py** (200 lines) - Data models
3. **decisions/strategy.py** (700 lines) - Baseline & issuer-aware strategies
4. **decisions/logger.py** (250 lines) - Decision logging
5. **decisions/context_builder.py** (200 lines) - Build contexts from DB
6. **decisions/demo.py** (400 lines) - CLI demonstration

### Tests (1 file, ~500 lines)

1. **tests/test_decisions.py** (500 lines) - Comprehensive tests

## Decision Rules Implemented

### Retry Decision Rules

| Segment | Timeout/Unavailable (68/91) | Soft Decline (NSF, etc.) | Hard Decline (Fraud, etc.) | Delay |
|---------|----------------------------|--------------------------|---------------------------|-------|
| **retry_hostile** | ✅ Retry | ❌ **No Retry** (differs from baseline) | ❌ No Retry | 0ms |
| **retry_tolerant** | ✅ Retry | ✅ Retry | ❌ No Retry | 0ms |
| **latency_sensitive** | ✅ Retry | ✅ Retry | ❌ No Retry | **2000ms** (differs) |
| **low_volume** | ✅ Retry (baseline) | ✅ Retry (baseline) | ❌ No Retry | 0ms |
| **standard** | ✅ Retry (baseline) | ✅ Retry (baseline) | ❌ No Retry | 0ms |
| **BASELINE** | ✅ Retry | ✅ Retry | ❌ No Retry | 0ms |

### 3DS Decision Rules

| Condition | Baseline | Issuer-Aware | Confidence |
|-----------|----------|--------------|------------|
| **high_fraud_sensitivity segment** | ❌ No 3DS | ✅ **Use 3DS** | High |
| **High-value ($1000+) + low approval (<70%)** | ❌ No 3DS | ✅ **Use 3DS** | Medium |
| **All other cases** | ❌ No 3DS | ❌ No 3DS | - |

### Routing Decision Rules

| Condition | Baseline | Issuer-Aware |
|-----------|----------|--------------|
| **Available acquirers** | First acquirer | First acquirer (considers latency profile) |
| **No acquirers** | Fail | Fail |

*Note: Routing is placeholder for future smart routing implementation*

## Example Decision Flows

### Example 1: Retry Hostile Issuer - NSF Decline

**Input:**
```
Transaction: $150.00
Issuer: HOSTILE_BANK
Previous Response: 51 (NSF - Insufficient Funds)
Decline Type: SOFT
Profile: retry_success_rate=3%, retry_penalty_rate=25%
```

**Baseline Decision:**
```
Should Retry: True
Delay: 0ms
Reason: "Retry soft declines per global policy"
Rule: baseline_retry_soft
Confidence: high
```

**Issuer-Aware Decision:**
```
Should Retry: False
Delay: None
Reason: "Do not retry soft declines for retry_hostile issuer (success_rate=3%, penalty_rate=25%)"
Rule: issuer_aware_hostile_no_retry
Profile Metrics: {behavior_segment: retry_hostile, retry_success_rate: 3.0, retry_penalty_rate: 25.0}
Confidence: high
```

**Impact:** Avoids wasted retry that has only 3% chance of success and 25% chance of penalty

### Example 2: Latency Sensitive Issuer - Timeout

**Input:**
```
Transaction: $150.00
Issuer: SLOW_BANK
Previous Response: 68 (Timeout)
Decline Type: SOFT
Profile: timeout_rate=8%, p95_latency=650ms
```

**Baseline Decision:**
```
Should Retry: True
Delay: 0ms
Reason: "Always retry timeout/unavailable (code 68)"
Rule: baseline_always_retry_timeout
Confidence: high
```

**Issuer-Aware Decision:**
```
Should Retry: True
Delay: 2000ms
Reason: "Delayed retry for latency_sensitive issuer (timeout_rate=8%, p95=650ms)"
Rule: issuer_aware_latency_delay
Profile Metrics: {behavior_segment: latency_sensitive, timeout_rate: 8.0, p95_latency_ms: 650}
Confidence: medium
```

**Impact:** 2-second delay gives issuer time to recover, reducing repeat timeouts

### Example 3: High Fraud Sensitivity - 3DS Recommendation

**Input:**
```
Transaction: $250.00
Issuer: FRAUD_SENSITIVE
Profile: behavior_segment=high_fraud_sensitivity
```

**Baseline Decision:**
```
Use 3DS: False
Reason: "3DS not implemented in baseline strategy"
Rule: baseline_no_3ds
Confidence: high
```

**Issuer-Aware Decision:**
```
Use 3DS: True
Reason: "Recommend 3DS for high_fraud_sensitivity issuer"
Rule: issuer_aware_3ds_fraud
Profile Metrics: {behavior_segment: high_fraud_sensitivity}
Confidence: high
```

**Impact:** 3DS authentication increases approval rate for fraud-sensitive issuers

## Usage Examples

### Basic Usage

```python
from decisions.strategy import IssuerAwareStrategy, set_active_strategy, StrategyMode
from decisions.context_builder import DecisionContextBuilder
from decisions.logger import DecisionLogger

# Set strategy mode
set_active_strategy(StrategyMode.ISSUER_AWARE)

# Build context from database
builder = DecisionContextBuilder(session)
context = await builder.build_retry_context(
    transaction, previous_attempt, previous_result, issuer
)

# Make decision
strategy = IssuerAwareStrategy()
result = strategy.decide_retry(context)

# Log decision
logger = DecisionLogger()
logger.log_decision(context, result)

# Apply decision
if result.should_retry:
    if result.retry_delay_ms:
        await asyncio.sleep(result.retry_delay_ms / 1000)
    await retry_authorization(transaction)
```

### Compare Strategies

```python
baseline = BaselineStrategy()
issuer_aware = IssuerAwareStrategy()

baseline_result = baseline.decide_retry(context)
issuer_aware_result = issuer_aware.decide_retry(context)

# Log comparison
logger.log_decision_comparison(context, baseline_result, issuer_aware_result)

# Check if decisions differ
if baseline_result.should_retry != issuer_aware_result.should_retry:
    print(f"Decisions differ! Baseline: {baseline_result.should_retry}, Issuer-aware: {issuer_aware_result.should_retry}")
    print(f"Baseline reason: {baseline_result.reason.reason_message}")
    print(f"Issuer-aware reason: {issuer_aware_result.reason.reason_message}")
```

## Key Design Principles

### 1. Explainability

Every decision includes:
- **Reason code** - Machine-readable identifier
- **Reason message** - Human-readable explanation
- **Profile metrics used** - Which data influenced decision
- **Rule name** - Which rule was applied
- **Rule description** - What the rule does
- **Confidence level** - High, medium, or low

### 2. Determinism

- Same input always produces same output
- No randomness
- No time-dependent behavior (except timestamps)
- Reproducible for testing and debugging

### 3. Dual Strategy Support

- Baseline and issuer-aware run side-by-side
- Can compare decisions for analysis
- Can A/B test in production
- Can fall back to baseline if needed

### 4. Profile-Driven

- All issuer-aware decisions use learned profiles
- Falls back to baseline when profile unavailable
- Uses amount-specific approval rates
- Respects confidence scores

### 5. Separation of Concerns

- Decision logic separate from authorization flow
- Can test decisions independently
- Can change rules without touching core system
- Can add new decision types easily

## Integration Points

**Decision engine is complete but NOT yet integrated into authorization pipeline.**

Future integration (Stage 10+):
- Hook into authorization flow at retry decision point
- Hook into routing selection logic
- Hook into 3DS decision point
- Measure impact vs baseline
- Gradual rollout with A/B testing

For now:
- Decisions can be made via SDK
- Can be tested independently
- Can be compared against baseline
- Can be logged for analysis
- Can be demonstrated via CLI

**This keeps the decision engine isolated and testable.**

## Validation Criteria

Stage 9 is complete when:

- [x] Decision strategy framework with baseline and issuer-aware modes
- [x] Issuer-aware retry logic using profiles
- [x] Issuer-aware routing logic (placeholder)
- [x] 3DS decision hooks using profiles
- [x] Decision logging with full explainability
- [x] All decisions reference profile metrics
- [x] Comprehensive tests (20+ test cases)
- [x] Decisions are deterministic
- [x] Baseline and issuer-aware produce different results for key scenarios
- [x] Demo CLI showing decision comparisons
- [x] README documentation

## Statistics

- **Files created:** 7
- **Lines of code:** ~2,000
- **Decision rules:** 15+
- **Test cases:** 20+
- **Issuer segments handled:** 6
- **Decision types:** 3 (retry, routing, 3DS)
- **Strategy modes:** 2 (baseline, issuer-aware)

## What's Next

### Stage 10: Decision Integration

Integrate decision engine into authorization pipeline:
- Apply retry decisions in real transactions
- Apply routing decisions in acquirer selection
- Measure impact vs baseline
- A/B test strategies
- Monitor decision outcomes

### Stage 11: 3DS Integration

Implement full 3DS authentication:
- Apply 3DS decision hooks
- Implement 3DS challenge flow
- Measure approval uplift
- Optimize triggers based on results

## Key Takeaways

**What This Stage Demonstrates:**

1. **Intelligent Decision Making** - Using learned data to make better decisions
2. **Explainability** - Every decision has clear reasoning
3. **Dual Strategy Support** - Can compare and A/B test
4. **Determinism** - Reproducible and testable
5. **Profile Integration** - Seamless use of Stage 8 profiles

**Why This Matters:**

Real payment platforms need to make thousands of authorization decisions per second. This stage shows:
- How to apply learned behavior to decisions
- How to make decisions explainable and auditable
- How to test and validate decision logic
- How to gradually roll out intelligent decisions

**This is the bridge between learning (Stage 8) and action (Stage 10+).**

---

**Stage 9 Complete!** 🎉

You now have an intelligent decision engine that:
- Applies learned issuer profiles to decisions
- Produces different outcomes based on issuer behavior
- Logs every decision with full explainability
- Can be tested independently
- Is ready for integration into authorization pipeline

**Decisions are made but not yet applied. Stage 10 will integrate them into real authorization flows.** 🚀
