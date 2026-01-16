# Stage 6: Chargebacks and Delayed Fraud Labels - COMPLETE ✅

## Overview

Stage 6 implements realistic chargeback lifecycle simulation, demonstrating the fundamental challenge of delayed fraud labels in payment systems. Chargebacks appear weeks after transactions, creating a feedback loop delay that profoundly affects fraud detection and authorization optimization.

**Key Achievement**: The system now accurately models how fraud labels become available 2-12 weeks after transactions, making the delayed feedback problem visible and measurable.

---

## What Was Built

### 1. Chargeback Schema

**New Model: `Chargeback`** ([db/models/chargeback.py](db/models/chargeback.py))

**Key Fields:**
- `transaction_id`: Links to original transaction
- `authorization_attempt_id`: Links to approval attempt (if any)
- `reason_code`: Fraud vs non-fraud categorization
- `status`: Lifecycle stage (initiated, under_review, representment, resolved)
- `is_fraud`: Boolean flag derived from reason code
- `chargeback_amount`: Amount disputed
- `chargeback_fee`: Merchant fee ($25 default)
- `initiated_at`: When chargeback was filed (2-12 weeks after transaction)
- `review_started_at`: When merchant review began
- `representment_submitted_at`: When merchant contested (if applicable)
- `resolved_at`: Final resolution timestamp
- `merchant_won`: Win/loss outcome (None if unresolved)
- `final_amount_lost`: Total merchant financial impact

**Helper Methods:**
- `derive_fraud_label()`: Returns fraud status based on reason code
- `days_since_transaction`: Calculates fraud label delay
- `days_to_resolution`: Calculates lifecycle duration
- `is_resolved`: Checks if chargeback is finalized

**File**: [db/models/chargeback.py](db/models/chargeback.py)

---

### 2. Chargeback Enums

**`ChargebackReasonCode`** (lines 111-130 in enums.py):
```python
# FRAUD CHARGEBACKS
FRAUD_CARD_NOT_PRESENT = "fraud_card_not_present"     # 70% of fraud
FRAUD_CARD_STOLEN = "fraud_card_stolen"                # 20% of fraud
FRAUD_ACCOUNT_TAKEOVER = "fraud_account_takeover"      # 10% of fraud

# NON-FRAUD CHARGEBACKS
NOT_AS_DESCRIBED = "not_as_described"                  # 30%
NOT_RECEIVED = "not_received"                          # 30%
DUPLICATE_PROCESSING = "duplicate_processing"          # 15%
CREDIT_NOT_PROCESSED = "credit_not_processed"         # 10%
CANCELLED_RECURRING = "cancelled_recurring"            # 10%
PROCESSING_ERROR = "processing_error"                  # 5%
```

**`ChargebackStatus`** (lines 133-151):
```python
INITIATED = "initiated"                    # Cardholder files dispute
UNDER_REVIEW = "under_review"             # Merchant review period
REPRESENTMENT = "representment"           # Merchant contests
RESOLVED_MERCHANT_WIN = "resolved_merchant_win"
RESOLVED_MERCHANT_LOSS = "resolved_merchant_loss"
EXPIRED = "expired"
```

**File**: [db/models/enums.py](db/models/enums.py:111-151)

---

### 3. Chargeback Simulator

**`ChargebackSimulator`** ([src/chargebacks/chargeback_simulator.py](src/chargebacks/chargeback_simulator.py))

**Realistic Timeline Generation:**
- **Days to initiation**: 14-84 days (2-12 weeks), weighted toward 28-56 days (4-8 weeks)
  - Uses triangular distribution: min=14, mode=42, max=84
- **Review period**: 7-28 days (1-4 weeks)
- **Representment period**: 14-42 days (2-6 weeks) if merchant contests
- **Resolution period**: 7-28 days (1-4 weeks)

**Fraud vs Non-Fraud Distribution:**
- Default: 30% fraud, 70% non-fraud
- Configurable via `fraud_chargeback_rate` parameter

**Merchant Behavior:**
- **Contestation rate**: 40% of chargebacks are contested
  - Non-fraud disputes: 60% contestation (merchants fight product disputes harder)
  - Fraud disputes: 40% contestation
- **Win rate**: 30% when merchant contests
- **No contest**: Auto-loss (merchant accepts chargeback)

**Financial Impact Calculation:**

| Scenario | Chargeback Amount | Fee | Total Loss |
|----------|------------------|-----|------------|
| Merchant loses (no 3DS) | Full amount | $25 | Amount + $25 |
| Merchant wins (no 3DS) | $0 (recovered) | $25 | $25 |
| 3DS liability shift | $0 (issuer pays) | $25 | $25 |

**Key Methods:**
- `simulate()`: Generate chargeback outcome with timeline
- `_determine_flow_type()`: Weighted reason code selection
- `_generate_timeline()`: Realistic delay simulation
- `_calculate_financial_impact()`: Loss calculation with 3DS support
- `estimate_chargeback_cost()`: Monthly cost projection

**File**: [src/chargebacks/chargeback_simulator.py](src/chargebacks/chargeback_simulator.py)

---

### 4. Chargeback Generator

**`ChargebackGenerator`** ([src/chargebacks/chargeback_generator.py](src/chargebacks/chargeback_generator.py))

**Database Integration:**
- Creates `Chargeback` records with realistic timestamps
- Links to original `Transaction` and `AuthorizationAttempt`
- Emits lifecycle events (CHARGEBACK_INITIATED, REPRESENTMENT, RESOLVED)
- Supports 3DS liability shift integration

**Fraud Label Derivation:**
- `get_fraud_label()`: Returns fraud status as of specific date
  - `True`: Fraud chargeback exists and was initiated before `as_of_date`
  - `False`: Only non-fraud chargebacks exist
  - `None`: No chargeback yet (label not available)
- `get_fraud_label_delay_stats()`: Statistics on fraud label delays

**Batch Generation:**
- `batch_generate_chargebacks()`: Generate for multiple transactions
- Configurable chargeback rate (default 1%)
- Used in simulations to create realistic chargeback data

**Key Methods:**
```python
# Generate single chargeback
chargeback = await generator.generate_chargeback(
    transaction_id=txn_id,
    authorization_attempt_id=attempt_id,
)

# Check fraud label as of specific date
fraud_label = await generator.get_fraud_label(
    transaction_id=txn_id,
    as_of_date=datetime(2025, 3, 1),  # Check 2 months after transaction
)

# Get delay statistics
stats = await generator.get_fraud_label_delay_stats()
# Returns: {avg_delay_days, min_delay_days, max_delay_days, fraud_chargebacks}
```

**File**: [src/chargebacks/chargeback_generator.py](src/chargebacks/chargeback_generator.py)

---

### 5. Evaluation Metrics Integration

**New Chargeback Metrics** ([evaluation/metrics.py](evaluation/metrics.py:87-110))

**Chargeback Rates:**
- `baseline_chargeback_rate`: % of approved txns charged back (baseline period)
- `treatment_chargeback_rate`: % charged back (treatment period)
- `chargeback_rate_change_pp`: Percentage point change

**Fraud Chargebacks:**
- `baseline_fraud_chargeback_rate`: % of chargebacks that are fraud (baseline)
- `treatment_fraud_chargeback_rate`: % of chargebacks that are fraud (treatment)
- `fraud_chargeback_rate_change_pp`: Change in fraud proportion

**Fraud Label Availability:**
- `baseline_fraud_label_rate`: % of txns with fraud labels (baseline)
- `treatment_fraud_label_rate`: % of txns with fraud labels (treatment)
- `avg_fraud_label_delay_days`: Average days from transaction to fraud label

**Financial Impact:**
- `total_chargeback_losses`: Total merchant losses across both periods
- `avg_chargeback_amount`: Average chargeback amount
- `liability_shift_savings`: Savings from 3DS liability shift

**Win/Loss Metrics:**
- `merchant_win_rate`: % of contested chargebacks won
- `contestation_rate`: % of chargebacks contested by merchant

**SQL Queries:**
- `_get_chargeback_metrics_data()`: Aggregates chargeback data for baseline/treatment
- Joins `transaction`, `authorization_attempt`, `chargeback` tables
- Calculates fraud label delays, win rates, financial impact
- Handles 3DS liability shift in financial calculations

**File**: [evaluation/metrics.py](evaluation/metrics.py:793-1004)

---

### 6. Database Migration

**Migration 006: Add Chargeback Table** ([alembic/versions/006_add_chargeback_table.py](alembic/versions/006_add_chargeback_table.py))

**Schema Changes:**
- Creates `chargeback` table with 18 columns
- Foreign keys to `transaction` and `authorization_attempt`
- 8 indexes for query optimization:
  - `idx_chargeback_transaction_id`
  - `idx_chargeback_authorization_attempt_id`
  - `idx_chargeback_reason_code`
  - `idx_chargeback_status`
  - `idx_chargeback_is_fraud`
  - `idx_chargeback_initiated_at`
  - `idx_chargeback_resolved_at`
  - `idx_chargeback_transaction_fraud` (composite for fraud label queries)

**Downgrade Support:**
- Drops all indexes
- Drops `chargeback` table

**File**: [alembic/versions/006_add_chargeback_table.py](alembic/versions/006_add_chargeback_table.py)

---

### 7. Comprehensive Tests

**Test Coverage** ([tests/test_chargebacks.py](tests/test_chargebacks.py))

**`TestChargebackSimulator` (20 tests):**
- ✅ Basic chargeback simulation
- ✅ Fraud vs non-fraud distribution (30/70 split)
- ✅ Fraud reason code validation
- ✅ Non-fraud reason code validation
- ✅ Merchant contestation behavior (40% rate)
- ✅ Merchant win/loss outcomes (30% win rate)
- ✅ Financial impact without 3DS
- ✅ Financial impact with 3DS liability shift
- ✅ Financial impact when merchant wins
- ✅ Timeline realistic delays (14-84 days initiation)
- ✅ Contestation adds representment timeline
- ✅ No contestation = no representment
- ✅ Convenience function (`simulate_chargeback`)
- ✅ Apply timeline to timestamps (`apply_chargeback_timeline`)
- ✅ Chargeback cost estimation
- ✅ `is_fraud_reason_code` static method

**`TestChargebackTimeline` (2 tests):**
- ✅ Total days calculation without representment
- ✅ Total days calculation with representment

**`TestChargebackModel` (2 tests):**
- ✅ Fraud label derivation for fraud chargebacks
- ✅ Fraud label derivation for non-fraud chargebacks

**File**: [tests/test_chargebacks.py](tests/test_chargebacks.py)

---

## Key Design Decisions

### 1. Two-Tier Chargeback Categorization

**Why fraud vs non-fraud distinction?**
- Real chargebacks have hundreds of reason codes (Visa/Mastercard differ)
- For fraud detection, only need to know: "Is this fraud?"
- ~70% of chargebacks are legitimate disputes (product issues, shipping problems)
- Fraud chargebacks are the only reliable fraud labels

**Implementation:**
- `is_fraud` boolean derived from `reason_code`
- Static method `is_fraud_reason_code()` for categorization
- Fraud label derivation only uses fraud chargebacks

### 2. Realistic Delay Modeling

**Why triangular distribution for initiation delay?**
- Real chargebacks cluster around 4-8 weeks (mode=42 days)
- Some appear quickly (14 days) or slowly (84 days)
- Triangular distribution: `random.triangular(14, 84, 42)`
- Creates realistic delay curve

**Timeline stages:**
- **Initiation**: 2-12 weeks (when fraud label becomes available)
- **Review**: 1-4 weeks (merchant decides to contest)
- **Representment**: 2-6 weeks (if contested)
- **Resolution**: 1-4 weeks (final outcome)

**Total**: 5-26 weeks from transaction to resolution

### 3. Merchant Contestation Logic

**Why different rates for fraud vs non-fraud?**
- Merchants fight product disputes harder (clear evidence: tracking, photos)
- Fraud disputes are harder to win (how do you prove customer authorized?)
- Non-fraud: 60% contestation rate
- Fraud: 40% contestation rate

**Win rate (30%):**
- Real merchant win rates are ~20-35%
- Depends on evidence quality, merchant category
- 30% is realistic middle ground

### 4. 3DS Liability Shift Integration

**Why treat 3DS specially?**
- **Core benefit of 3DS**: Fraud liability shifts to issuer
- If fraud chargeback on 3DS-authenticated txn: Issuer pays, merchant pays fee only
- Non-fraud chargebacks: No liability shift (product issues aren't authentication related)

**Implementation:**
- `_calculate_financial_impact()` checks `liability_shift_applied`
- If true: `final_amount_lost = chargeback_fee` (not chargeback_amount)
- Tracked in metrics: `liability_shift_savings`

### 5. Fraud Label as "As Of" Query

**Why `as_of_date` parameter?**
- Fraud labels appear gradually over time
- For evaluation: "What fraud labels were available on Feb 1?"
- Simulates real-world scenario: Training fraud model with incomplete labels
- Returns `None` if chargeback initiated after `as_of_date`

**Example:**
```python
# Transaction on Jan 1
# Chargeback on Feb 15
fraud_label_feb_1 = get_fraud_label(txn_id, as_of_date=datetime(2025, 2, 1))
# Returns: None (not yet available)

fraud_label_mar_1 = get_fraud_label(txn_id, as_of_date=datetime(2025, 3, 1))
# Returns: True (fraud chargeback exists)
```

---

## Integration Points

### Works With:
- **Stage 5 (3DS)**: Liability shift reduces chargeback losses
- **Stage 10 (Evaluation)**: New metrics track chargeback impact
- **Stage 1 (Schema)**: Links to transactions and authorization attempts

### Future Integration:
- **Fraud model training**: Use delayed fraud labels for batch training
- **Chargeback risk scoring**: Predict likelihood of future chargebacks
- **3DS optimization**: Apply 3DS when chargeback risk is high

---

## Usage Examples

### Example 1: Simulate Chargeback Outcome

```python
from src.chargebacks import simulate_chargeback
from decimal import Decimal

outcome = simulate_chargeback(
    transaction_amount=Decimal("150.00"),
    was_3ds_authenticated=True,
    liability_shift_applied=True,
)

print(f"Reason: {outcome.reason_code.value}")
print(f"Is fraud: {outcome.is_fraud}")
print(f"Timeline: {outcome.timeline.total_days_to_resolution} days")
print(f"Contested: {outcome.merchant_will_contest}")
print(f"Merchant won: {outcome.merchant_wins}")
print(f"Final loss: ${outcome.final_amount_lost}")

# Output:
# Reason: fraud_card_not_present
# Is fraud: True
# Timeline: 68 days
# Contested: True
# Merchant won: False
# Final loss: $25.00  # Only fee, not amount (3DS liability shift!)
```

### Example 2: Generate Chargebacks in Database

```python
from src.chargebacks import ChargebackGenerator

generator = ChargebackGenerator(session)

# Generate for single transaction
chargeback = await generator.generate_chargeback(
    transaction_id=transaction.id,
    authorization_attempt_id=attempt.id,
    transaction_datetime=transaction.created_at,
)

print(f"Chargeback ID: {chargeback.id}")
print(f"Initiated: {chargeback.initiated_at}")
print(f"Days since txn: {chargeback.days_since_transaction}")
print(f"Status: {chargeback.status}")
print(f"Fraud: {chargeback.is_fraud}")
```

### Example 3: Check Fraud Label Availability

```python
from datetime import datetime, timedelta

# Transaction on Jan 1, 2025
transaction_date = datetime(2025, 1, 1)

# Check fraud label on Feb 1 (1 month later)
fraud_label = await generator.get_fraud_label(
    transaction_id=txn.id,
    as_of_date=datetime(2025, 2, 1),
)

if fraud_label is None:
    print("Fraud label not yet available")
elif fraud_label:
    print("Fraud detected via chargeback")
else:
    print("Non-fraud chargeback (product dispute)")
```

### Example 4: Batch Generate for Simulation

```python
# Get all approved transactions
approved_txn_ids = [...]  # List of transaction IDs

# Generate chargebacks for 1% of transactions
chargebacks = await generator.batch_generate_chargebacks(
    transaction_ids=approved_txn_ids,
    chargeback_rate=0.01,  # 1%
)

print(f"Generated {len(chargebacks)} chargebacks")

fraud_count = sum(1 for cb in chargebacks if cb.is_fraud)
print(f"Fraud: {fraud_count} ({fraud_count/len(chargebacks)*100:.1f}%)")
```

### Example 5: Fraud Label Delay Statistics

```python
stats = await generator.get_fraud_label_delay_stats()

print(f"Total fraud chargebacks: {stats['fraud_chargebacks']}")
print(f"Average delay: {stats['avg_delay_days']:.1f} days")
print(f"Min delay: {stats['min_delay_days']:.0f} days")
print(f"Max delay: {stats['max_delay_days']:.0f} days")

# Output:
# Total fraud chargebacks: 45
# Average delay: 42.3 days
# Min delay: 16 days
# Max delay: 79 days
```

---

## Tradeoffs Demonstrated

### Realistic Chargeback Behavior:
✅ **Delayed fraud labels**: 2-12 weeks after transaction
✅ **Incomplete coverage**: Only ~1% of transactions get chargebacks
✅ **False positives**: 70% of chargebacks are non-fraud disputes
✅ **Win/loss variability**: Merchants win 30% when contested
✅ **Financial impact**: 3DS liability shift saves merchant money

### Limitations Made Visible:
❌ **Can't train fraud models immediately**: Labels appear weeks later
❌ **Can't use labels for real-time decisions**: Not available at authorization time
❌ **Missing fraud**: Fraud without chargebacks goes undetected
❌ **Noise in labels**: Product disputes create false fraud signals

**The system accurately models these tradeoffs**, demonstrating why fraud detection is so challenging.

---

## Known Limitations

### Simplifications:
- Fixed contestation/win rates (real systems vary by merchant, evidence quality)
- No PSD2 chargeback rules
- No chargeback reason code mapping to Visa/Mastercard codes
- No chargeback monitoring program thresholds (Visa's 1% limit)
- No pre-arbitration or arbitration stages

### Not Implemented:
- Real cardholder dispute submission
- Merchant representment evidence upload
- Card network arbitration
- Multiple chargeback cycles
- Friendly fraud detection

**This is a realistic simulation for demonstration purposes.**

---

## File Summary

### New Files:
- `db/models/chargeback.py` - Chargeback model (260 lines)
- `src/chargebacks/chargeback_simulator.py` - Simulator (360 lines)
- `src/chargebacks/chargeback_generator.py` - Generator (330 lines)
- `src/chargebacks/__init__.py` - Module exports
- `alembic/versions/006_add_chargeback_table.py` - Migration
- `tests/test_chargebacks.py` - Tests (24 tests, 450 lines)

### Modified Files:
- `db/models/enums.py` - Added `ChargebackReasonCode`, `ChargebackStatus`
- `db/models/__init__.py` - Added `Chargeback` export
- `db/models/transaction.py` - Added `chargebacks` relationship
- `db/models/authorization.py` - Added `chargebacks` relationship
- `evaluation/metrics.py` - Added 10 chargeback metrics (215 lines)
- `README.md` - Added Stage 6 documentation (240 lines)

**Total new code**: ~1,400 lines

---

## Metrics to Watch

When evaluating chargeback impact, monitor:

1. **Chargeback Rate**: What % of approved transactions get charged back?
2. **Fraud Chargeback Rate**: What % of chargebacks are fraud?
3. **Fraud Label Rate**: What % of transactions have fraud labels?
4. **Fraud Label Delay**: How long until fraud labels appear?
5. **Merchant Win Rate**: Are merchants winning representments?
6. **Financial Impact**: Total merchant losses from chargebacks?
7. **Liability Shift Savings**: How much does 3DS save?

**The evaluation framework now tracks all of these.**

---

## Success Criteria

All Stage 6 requirements met:

✅ **Chargeback lifecycle**: Multiple stages (initiated → review → representment → resolved)
✅ **Realistic delays**: 2-12 weeks from transaction to chargeback
✅ **Fraud vs non-fraud**: Reason code categorization
✅ **Win/loss outcomes**: Merchant contestation and resolution
✅ **Financial impact**: Loss calculation with 3DS support
✅ **Fraud label derivation**: Only from fraud chargebacks
✅ **Delayed availability**: "As of" date queries
✅ **Metrics tracked**: 10 new chargeback-specific metrics
✅ **Database migration**: Chargeback table created
✅ **Tests**: Comprehensive test coverage (24 tests)

**Out of scope (as specified):**
✅ No fraud model integration
✅ No profile retraining
✅ No decision logic changes

---

## What's Next

**Future Enhancements:**
- Fraud model training with delayed labels
- Chargeback risk prediction
- 3DS optimization based on chargeback history
- Chargeback monitoring program compliance
- Multiple chargeback cycle support

**Integration Opportunities:**
- Train fraud models on historical chargeback data
- Use fraud labels to validate authorization decisions
- Optimize 3DS application based on chargeback risk
- Alert merchants when approaching chargeback thresholds

---

## Key Takeaways

1. **Fraud labels are delayed**: Can't use them for real-time decisions
2. **Labels are incomplete**: Only ~1% of transactions get charged back
3. **Non-fraud noise**: Must distinguish fraud from product disputes
4. **3DS protects merchants**: Liability shift reduces fraud losses
5. **Realistic simulation**: Demonstrates real payment system challenges

**Stage 6 makes the delayed feedback problem visible and measurable.**

---

**Status**: Core implementation complete ✅
**Date**: January 2026
**Next**: Stage 11 - Decision Integration & Smart Routing

**Stage 6 establishes realistic chargeback simulation, making fraud label delays explicit and their impact measurable.**
