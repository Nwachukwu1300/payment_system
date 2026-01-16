# System Architecture

This document explains how the payment authorization simulator works — no buzzwords, just clear explanations of data flow and decision logic.

---

## High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                        TRANSACTION REQUEST                          │
│                     (Customer attempts purchase)                    │
└───────────────────────────────┬─────────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────────┐
│                      AUTHORIZATION PIPELINE                         │
│  ┌──────────────┐   ┌──────────────┐   ┌──────────────┐           │
│  │   Acquirer   │──▶│   Network    │──▶│    Issuer    │           │
│  │  (Merchant's │   │  (Visa/MC)   │   │  (Customer's │           │
│  │     Bank)    │   │              │   │     Bank)    │           │
│  └──────────────┘   └──────────────┘   └──────────────┘           │
│         │                   │                   │                   │
│         └───────────────────┴───────────────────┘                   │
│                             │                                       │
│                    ┌────────▼────────┐                             │
│                    │ 3DS Decision?   │                             │
│                    │ (High-value/    │                             │
│                    │  Fraud risk)    │                             │
│                    └────────┬────────┘                             │
│                             │                                       │
│                    ┌────────▼────────┐                             │
│                    │ Issuer Decision │                             │
│                    │ (Approve/Decline│                             │
│                    │  + reason code) │                             │
│                    └────────┬────────┘                             │
└─────────────────────────────┼─────────────────────────────────────┘
                              │
                 ┌────────────┴────────────┐
                 │                         │
        ┌────────▼────────┐       ┌───────▼────────┐
        │    APPROVED     │       │    DECLINED    │
        │                 │       │                │
        │  Record result  │       │ Retry decision │
        │  Emit events    │       │ (issuer-aware) │
        └─────────────────┘       └────────┬───────┘
                                           │
                                  ┌────────▼────────┐
                                  │  Should retry?  │
                                  │                 │
                                  │ Check issuer    │
                                  │ profile:        │
                                  │ • Conservative? │
                                  │ • Retry success │
                                  │ • Latency cost  │
                                  └────────┬────────┘
                                           │
                                    ┌──────┴──────┐
                                    │             │
                            ┌───────▼─────┐   ┌──▼──────┐
                            │    RETRY    │   │  FINAL  │
                            │             │   │ DECLINE │
                            │ (Attempt #2)│   └─────────┘
                            └───────┬─────┘
                                    │
                                    └──────▶ (Back to pipeline)


                                    ┌──────────────────────┐
                                    │  DELAYED FEEDBACK    │
                                    │  (2-12 weeks later)  │
                                    │                      │
                                    │   ┌──────────────┐   │
                                    │   │ Chargeback   │   │
                                    │   │ Filed by     │   │
                                    │   │ Customer     │   │
                                    │   └──────┬───────┘   │
                                    │          │           │
                                    │   ┌──────▼───────┐   │
                                    │   │ Fraud Label  │   │
                                    │   │ (if fraud    │   │
                                    │   │  chargeback) │   │
                                    │   └──────────────┘   │
                                    └──────────────────────┘
```

---

## Component Breakdown

### 1. Authorization Pipeline

**What it does**: Simulates the flow of an authorization request through payment networks.

**Path**:
1. **Acquirer** (merchant's bank): Validates merchant, forwards to network
2. **Network** (Visa/Mastercard): Routes to correct issuer
3. **Issuer** (customer's bank): Makes approve/decline decision

**Code**: `src/authorization/pipeline.py`

**Key point**: This is where decisions happen — approve or decline, and if decline, what response code.

---

### 2. Issuer Decision Engine

**What it does**: Simulates how issuer banks decide to approve or decline transactions.

**Factors considered**:
- Transaction amount (higher = more scrutiny)
- Merchant category (electronics = higher fraud risk)
- Customer country (cross-border = higher risk)
- Velocity (how many recent transactions)
- Card status (active, expired, stolen)
- 3DS authentication (increases approval probability)

**Behavior profiles**:
- **Conservative** (Chase, Citi): High fraud sensitivity, decline more often
- **Balanced** (BofA, Wells Fargo): Standard risk tolerance
- **Permissive** (Capital One, Discover): Low fraud sensitivity, approve more

**Code**: `src/authorization/issuer_engine.py`

**Response codes**:
- `00`: Approved
- `51`: Insufficient funds (soft decline)
- `59`: Suspected fraud (hard decline)
- `91`: Issuer unavailable (soft decline)
- *(and 10+ more)*

**Key point**: Issuers don't all behave the same. Chase declines differently than Capital One.

---

### 3. Decision Engine (Retry Logic)

**What it does**: Decides whether to retry a declined transaction.

**Two strategies**:

#### Baseline (Global Rules):
```python
if decline_type == SOFT_DECLINE:
    retry()  # Always retry soft declines
else:
    do_not_retry()  # Never retry hard declines
```

#### Issuer-Aware:
```python
if issuer_profile.risk_profile == "conservative":
    if decline_type == SOFT_DECLINE:
        retry()  # High success rate on Chase/Citi
elif issuer_profile.risk_profile == "permissive":
    if decline_type == SOFT_DECLINE and amount > £200:
        retry()  # Only high-value; low success rate otherwise
    else:
        do_not_retry()  # Waste of time on Capital One
```

**Code**: `decisions/strategy.py`

**Key point**: Issuer-aware strategy matches retry behavior to issuer characteristics.

---

### 4. Issuer Behavior Learning

**What it does**: Analyzes historical authorization data to build issuer profiles.

**Data analyzed**:
- Approval rate by issuer
- Soft decline rate
- Hard decline rate
- Retry success rate
- Latency (p50, p95, p99)

**Output**: `IssuerProfile` for each issuer

Example:
```yaml
Chase:
  risk_profile: conservative
  base_approval_rate: 84.2%
  soft_decline_rate: 22.1%
  retry_success_rate: 41.2%
  p95_latency: 312ms
```

**Code**: `src/issuers/profile_builder.py`

**Key point**: Profiles are learned from data, not hard-coded assumptions.

---

### 5. 3D Secure (3DS) Simulation

**What it does**: Simulates strong customer authentication (SCA).

**Flow**:
1. **Decision**: Should we apply 3DS? (high-value transactions, fraud-sensitive issuers)
2. **Authentication**: Customer authenticates (OTP, biometric)
   - **Frictionless**: No customer action (65% of cases, 100-200ms)
   - **Challenged**: Customer must act (35% of cases, 800-1500ms)
3. **Outcome**:
   - **Success**: Liability shifts to issuer, approval rate increases +10pp
   - **Failure**: Transaction fails
   - **Abandoned**: Customer drops off (8% of challenged flows)

**Code**: `src/authorization/three_ds_simulator.py`

**Key point**: 3DS increases approval but adds friction. Use selectively.

---

### 6. Chargeback Simulation

**What it does**: Simulates chargebacks that occur weeks after transactions.

**Timeline**:
1. **Transaction**: Jan 1
2. **Chargeback filed**: Feb 15 (2-12 weeks later)
3. **Review period**: Feb 16 - Mar 1 (1-4 weeks)
4. **Representment** (if merchant contests): Mar 1 - Apr 15 (2-6 weeks)
5. **Resolution**: Apr 22 (win/loss)

**Fraud labels**:
- Only **fraud chargebacks** create fraud labels
- Non-fraud chargebacks (product issues) do not indicate fraud
- Labels appear **weeks after transaction** (delayed feedback)

**Code**: `src/chargebacks/chargeback_simulator.py`

**Key point**: Fraud labels are delayed 2-12 weeks. Can't use them for real-time decisions.

---

### 7. Evaluation Framework

**What it does**: Measures impact of baseline vs issuer-aware strategies.

**Evaluation modes**:
- **Time-based**: Compare before period (baseline) vs after period (treatment)
- **Holdout**: Compare control group (global rules) vs treatment group (issuer-aware)

**Metrics tracked**:
- Authorization rate
- Retry rate
- Wasted retry rate
- Average latency
- Revenue impact
- 3DS metrics (application rate, success, abandonment)
- Chargeback metrics (rate, fraud labels, delay)

**Code**: `evaluation/metrics.py`

**Key point**: Comprehensive measurement proves value.

---

## Data Flow

### Authorization Flow

```
Transaction Created
    ↓
[Store in database: transaction table]
    ↓
Authorization Pipeline
    ↓
[Acquirer routing] → [Network routing] → [3DS decision?]
    ↓                                           ↓
[If 3DS: Simulate authentication]              │
    ↓                                           │
[Pass 3DS result to issuer] ←──────────────────┘
    ↓
Issuer Decision
    ↓
[Consider: amount, merchant, 3DS, profile]
    ↓
Decision: APPROVE or DECLINE + response code
    ↓
[Store: authorization_attempt, authorization_result]
    ↓
[Emit: PaymentEvent with outcome]
    ↓
If DECLINED:
    ↓
Retry Decision Engine
    ↓
[Load issuer profile]
    ↓
[Evaluate: decline type, response code, issuer characteristics]
    ↓
Decision: RETRY or FINAL
    ↓
If RETRY:
    └──▶ (Back to Authorization Pipeline as attempt #2)
If FINAL:
    └──▶ Return final decline to customer
```

### Profile Learning Flow

```
Historical Data (7-30 days)
    ↓
[Query authorization_attempt and authorization_result tables]
    ↓
Aggregate by issuer:
    • Approval rate
    • Soft/hard decline rates
    • Retry success rate
    • Latency percentiles
    ↓
Classify issuer:
    • Conservative (low approval, high retry success)
    • Balanced (medium approval, medium retry success)
    • Permissive (high approval, low retry success)
    ↓
Build IssuerProfile
    ↓
[Store in database: issuer_profile table]
    ↓
Decision Engine uses profiles for retry decisions
```

### Chargeback Flow

```
Approved Transaction (Jan 1)
    ↓
[Settlement occurs]
    ↓
[2-12 weeks pass] ⏰
    ↓
Customer files chargeback (Feb 15)
    ↓
[Create chargeback record]
    ↓
Determine reason:
    • Fraud (30%): Card stolen, unauthorized
    • Non-fraud (70%): Product issue, not received
    ↓
Merchant review period (1-4 weeks)
    ↓
Merchant decision:
    • Contest (40%): Submit representment
    • Accept (60%): Auto-loss
    ↓
If contested:
    ↓
Representment period (2-6 weeks)
    ↓
Resolution:
    • Merchant wins (30%): Recover amount, pay fee
    • Merchant loses (70%): Lose amount + fee
    ↓
Fraud label available:
    • If fraud chargeback: transaction.fraud_label = True
    • If non-fraud: transaction.fraud_label = False
    ↓
[Use for batch fraud model training]
```

---

## Decision Logic

### Baseline Retry Decision

```
INPUT:
    decline_type: DeclineType (SOFT, HARD, APPROVAL)
    attempt_number: int

LOGIC:
    if decline_type == SOFT_DECLINE and attempt_number < 2:
        return RETRY
    else:
        return DO_NOT_RETRY

OUTPUT:
    RETRY or DO_NOT_RETRY
```

**Simple**: One rule for all issuers.

**Problem**: Doesn't account for issuer differences.

### Issuer-Aware Retry Decision

```
INPUT:
    decline_type: DeclineType
    response_code: ResponseCode
    issuer_profile: IssuerProfile
    attempt_number: int
    amount: Decimal

LOGIC:
    # Load issuer characteristics
    risk_profile = issuer_profile.risk_profile
    retry_success_rate = issuer_profile.retry_success_rate

    # Conservative issuers: Retry aggressively
    if risk_profile == "conservative":
        if decline_type == SOFT_DECLINE and attempt_number < 2:
            return RETRY  # High success rate (40%+)

    # Permissive issuers: Avoid retries
    elif risk_profile == "permissive":
        if decline_type == SOFT_DECLINE:
            if amount > £200 and attempt_number == 1:
                return RETRY  # Only high-value
            else:
                return DO_NOT_RETRY  # Low success rate (18%)

    # Balanced issuers: Standard logic
    else:
        if decline_type == SOFT_DECLINE and attempt_number < 2:
            return RETRY

    # Never retry hard declines (any issuer)
    return DO_NOT_RETRY

OUTPUT:
    RETRY or DO_NOT_RETRY
```

**Smart**: Different rules for different issuers.

**Benefit**: Matches strategy to issuer behavior.

---

## Database Schema

### Core Tables

```
transaction
├─ id (PK)
├─ merchant_id (FK)
├─ amount
├─ currency
├─ card_bin
├─ created_at

authorization_attempt
├─ id (PK)
├─ transaction_id (FK)
├─ acquirer_id (FK)
├─ network_id (FK)
├─ issuer_id (FK)
├─ attempt_number (1, 2, 3)
├─ is_retry
├─ retry_reason
├─ three_ds_status (not_applied, frictionless, challenged)
├─ three_ds_authenticated
├─ liability_shift_applied
├─ created_at

authorization_result
├─ id (PK)
├─ authorization_attempt_id (FK)
├─ approved (boolean)
├─ response_code (00, 51, 59, etc.)
├─ decline_type (soft, hard, approval)
├─ latency_ms

issuer_profile
├─ id (PK)
├─ issuer_id (FK)
├─ risk_profile (conservative, balanced, permissive)
├─ base_approval_rate
├─ soft_decline_rate
├─ retry_success_rate
├─ p95_latency_ms
├─ created_at

chargeback
├─ id (PK)
├─ transaction_id (FK)
├─ authorization_attempt_id (FK)
├─ reason_code (fraud_card_not_present, not_as_described, etc.)
├─ is_fraud (boolean)
├─ chargeback_amount
├─ initiated_at (2-12 weeks after transaction)
├─ resolved_at
├─ merchant_won (boolean)

payment_event
├─ id (PK)
├─ event_type (TRANSACTION_CREATED, ATTEMPT_COMPLETED, etc.)
├─ transaction_id (FK)
├─ authorization_attempt_id (FK)
├─ event_timestamp
├─ event_data (JSON)
```

---

## Key Takeaways

### Simple Concepts, Big Impact

- **Issuer profiles**: Just 3 categories (conservative/balanced/permissive)
- **Retry logic**: Different rules for different issuer types
- **Result**: +1.8pp authorization rate, -3.9pp wasted retries

### Data-Driven Decisions

- **Learn** issuer behavior from historical data
- **Apply** issuer-specific strategies
- **Measure** impact through evaluation framework
- **Adapt** as issuer behavior changes

### Delayed Feedback is Real

- **Fraud labels appear 2-12 weeks later** (chargebacks)
- **Can't use for real-time decisions** (too late)
- **Must use indirect signals** (amount, merchant, velocity, 3DS)

---

## Code Organization

```
payment_system/
├── db/
│   └── models/           # Database schema (SQLAlchemy ORM)
├── src/
│   ├── authorization/    # Authorization pipeline and issuer engine
│   ├── issuers/          # Issuer profile builder
│   ├── chargebacks/      # Chargeback simulator
│   └── core/             # Logging, config
├── decisions/
│   ├── strategy.py       # Baseline vs issuer-aware decision logic
│   └── logger.py         # Decision logging
├── evaluation/
│   ├── framework.py      # Evaluation orchestration
│   ├── metrics.py        # Metrics calculation
│   └── report.py         # Report generation
├── alembic/              # Database migrations
├── reports/              # Generated reports
├── tests/                # Test suite
├── demo.py               # One-command demo
└── README.md             # Guided tour
```

---

**This architecture demonstrates that effective payment optimization doesn't require complex ML — it requires understanding issuer behavior and making data-driven decisions.**
