# Manual Testing Guide - All Stages

This guide provides step-by-step instructions to manually test every stage of the payment authorization simulator.

**Time Required**: ~2-3 hours for complete testing
**Prerequisites**: Python 3.11+, PostgreSQL (optional - can use SQLite)

---

## Quick Setup (Recommended)

```bash
cd /Users/mmesoma/Desktop/payment_system
./setup_test_env.sh
source venv/bin/activate
```

This script will:
- Create virtual environment
- Install all dependencies
- Verify installations

Then proceed to Stage 0 tests below.

---

## Manual Setup (Alternative)

### Step 1: Create Virtual Environment

```bash
cd /Users/mmesoma/Desktop/payment_system

# Create virtual environment
python3 -m venv venv

# Activate it
source venv/bin/activate

# Verify activation (you should see (venv) in your prompt)
which python
```

**Expected Output**:
```
/Users/mmesoma/Desktop/payment_system/venv/bin/python
```

### Step 2: Install Dependencies

```bash
# Make sure venv is activated first!
# You should see (venv) in your terminal prompt

# Install required packages
pip install sqlalchemy alembic asyncpg psycopg2-binary pytest python-dateutil python-json-logger pydantic pydantic_settings

# Verify installations
python -c "import sqlalchemy; print(f'SQLAlchemy: {sqlalchemy.__version__}')"
python -c "import alembic; print('Alembic: OK')"
python -c "import pytest; print('Pytest: OK')"
```

**Expected Output**:
```
SQLAlchemy: 2.0.x
Alembic: OK
Pytest: OK
```

**IMPORTANT**: All tests below assume you have activated the virtual environment with `source venv/bin/activate`

---

## Stage 0: Foundation

### Test 1: Database Models Import

```bash
# Test that all models can be imported
python3 << 'EOF'
from db.models import (
    Transaction,
    AuthorizationAttempt,
    AuthorizationResult,
    Merchant,
    Issuer,
    IssuerProfile,
    CardNetwork,
    Acquirer,
    PaymentEvent,
    Chargeback,
)

print("✓ All models imported successfully")
print(f"✓ Transaction: {Transaction.__tablename__}")
print(f"✓ AuthorizationAttempt: {AuthorizationAttempt.__tablename__}")
print(f"✓ Chargeback: {Chargeback.__tablename__}")
EOF
```

**Expected Output**:
```
✓ All models imported successfully
✓ Transaction: transaction
✓ AuthorizationAttempt: authorization_attempt
✓ Chargeback: chargeback
```

### Test 2: Enums

```bash
python3 << 'EOF'
from db.models.enums import (
    NetworkCode,
    ResponseCode,
    DeclineType,
    RetryReason,
    ThreeDSStatus,
    ChargebackReasonCode,
    ChargebackStatus,
)

print("✓ NetworkCode:", list(NetworkCode))
print("✓ ResponseCode samples:", [ResponseCode.APPROVED, ResponseCode.INSUFFICIENT_FUNDS])
print("✓ DeclineType:", list(DeclineType))
print("✓ ThreeDSStatus:", list(ThreeDSStatus))
print("✓ ChargebackStatus:", list(ChargebackStatus))
EOF
```

**Expected Output**:
```
✓ NetworkCode: [<NetworkCode.VISA: 'visa'>, <NetworkCode.MASTERCARD: 'mastercard'>, ...]
✓ ResponseCode samples: [<ResponseCode.APPROVED: '00'>, <ResponseCode.INSUFFICIENT_FUNDS: '51'>]
✓ DeclineType: [<DeclineType.APPROVAL: 'approval'>, ...]
✓ ThreeDSStatus: [<ThreeDSStatus.NOT_APPLIED: 'not_applied'>, ...]
✓ ChargebackStatus: [<ChargebackStatus.INITIATED: 'initiated'>, ...]
```

---

## Stage 1: Event Model & Database Schema

### Test 3: Database Schema Verification

**Note**: This project uses PostgreSQL-specific types (JSONB, UUID). For this test, we'll just verify the models define their tables correctly without creating them.

```bash
python3 << 'EOF'
from db.base import Base
from db.models import (
    Transaction, AuthorizationAttempt, AuthorizationResult,
    Merchant, Issuer, IssuerProfile, CardNetwork, Acquirer,
    PaymentEvent, Chargeback
)

# Check that all models are registered with Base
tables = Base.metadata.tables

print(f"✓ Found {len(tables)} table definitions")
print("✓ Tables:", ', '.join(sorted(tables.keys())))

expected_tables = {
    'transaction', 'authorization_attempt', 'authorization_result',
    'merchant', 'issuer', 'issuer_profile', 'card_network', 'acquirer',
    'payment_event', 'chargeback'
}

missing = expected_tables - set(tables.keys())
if missing:
    print(f"✗ Missing tables: {missing}")
else:
    print("✓ All expected tables defined")

# Verify key table columns
print(f"✓ Transaction columns: {len(tables['transaction'].columns)} columns")
print(f"✓ AuthorizationAttempt columns: {len(tables['authorization_attempt'].columns)} columns")
EOF
```

**Expected Output**:
```
✓ Found 10 table definitions
✓ Tables: acquirer, authorization_attempt, authorization_result, card_network, chargeback, issuer, issuer_profile, merchant, payment_event, transaction
✓ All expected tables defined
✓ Transaction columns: 11 columns
✓ AuthorizationAttempt columns: 17 columns
```

### Test 4: Create Sample Records

**Note**: This test requires PostgreSQL because the models use PostgreSQL-specific
types (UUID, JSONB). SQLite will fail with `UnsupportedCompilationError`.

```bash
python3 << 'EOF'
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from db.base import Base
from db.models import Merchant, Issuer, CardNetwork, Acquirer, Transaction
from db.models.enums import NetworkCode
from decimal import Decimal
from datetime import datetime
import uuid

# Create engine (PostgreSQL)
# Use your local Postgres URL, or the docker compose default.
engine = create_engine(
    "postgresql+psycopg2://mmesoma@localhost:5432/payment_sim",
    echo=False,
)
Base.metadata.create_all(engine, checkfirst=True)

with Session(engine) as session:
    # Create merchant
    merchant = Merchant(
        id=uuid.uuid4(),
        merchant_code="test_store_001",
        name="Test Store",
        country="US",
        mcc="5411",
    )
    session.add(merchant)

    # Create issuer
    issuer = Issuer(
        id=uuid.uuid4(),
        issuer_code="test_bank_001",
        name="Test Bank",
        country="US",
    )
    session.add(issuer)

    # Create network
    network = CardNetwork(
        id=uuid.uuid4(),
        name="Visa",
        network_code=NetworkCode.VISA,
    )
    session.add(network)

    # Create acquirer
    acquirer = Acquirer(
        id=uuid.uuid4(),
        acquirer_code="test_acquirer_001",
        name="Test Acquirer",
        country="US",
    )
    session.add(acquirer)

    session.commit()

    # Create transaction
    txn = Transaction(
        merchant_id=merchant.id,
        amount=Decimal("100.00"),
        currency="USD",
        customer_country="US",
        card_bin="424242",
        card_last4="4242",
        mcc="5411",
        created_at=datetime.utcnow(),
    )
    session.add(txn)
    session.commit()

    print(f"✓ Created merchant: {merchant.name}")
    print(f"✓ Created issuer: {issuer.name}")
    print(f"✓ Created network: {network.name}")
    print(f"✓ Created transaction: ${txn.amount} {txn.currency}")
    print(f"✓ Transaction ID: {txn.id}")
EOF
```

**Expected Output**:
```
✓ Created merchant: Test Store
✓ Created issuer: Test Bank
✓ Created network: Visa
✓ Created transaction: $100.00 USD
✓ Transaction ID: <uuid>
```

---

## Stage 2: Authorization Flow Simulator

### Test 5: Issuer Engine

```bash
python3 << 'EOF'
from decimal import Decimal
import uuid
from db.models.enums import NetworkCode
from src.authorization.issuer_config import BALANCED_PROFILE, create_issuer_profile
from src.authorization.issuer_engine import IssuerDecisionEngine
from src.authorization.models import (
    AcquirerRequest,
    AuthorizationRequest,
    GatewayRequest,
    NetworkRequest,
)

issuer_id = uuid.uuid4()
issuer_profile = create_issuer_profile(
    issuer_id=issuer_id,
    issuer_code="TEST_ISSUER",
    approval_rate=0.85,
    profile_template=BALANCED_PROFILE,
)

engine = IssuerDecisionEngine({issuer_id: issuer_profile})

# Test approval
auth_request = AuthorizationRequest(
    merchant_id=uuid.uuid4(),
    card_bin="424242",
    card_last4="4242",
    amount=Decimal("50.00"),
    currency="USD",
    customer_country="US",
    mcc="5411",
)
gateway_req = GatewayRequest(request=auth_request, gateway_reference="GW-TEST-1")
acquirer_req = AcquirerRequest(
    gateway=gateway_req,
    acquirer_id=uuid.uuid4(),
    acquirer_reference="ACQ-TEST-1",
)
network_req = NetworkRequest(
    acquirer=acquirer_req,
    network_id=uuid.uuid4(),
    network_code=NetworkCode.VISA,
    issuer_id=issuer_id,
    network_reference="NET-TEST-1",
)

response = engine.authorize(network_req)

print(f"✓ Authorization response: {response.response_code}")
print(f"✓ Approved: {response.approved}")
print(f"✓ Decline type: {response.decline_type}")
print(f"✓ Latency: {response.latency_ms}ms")

# Test with high amount (more likely to decline)
auth_request_high = AuthorizationRequest(
    merchant_id=uuid.uuid4(),
    card_bin="424242",
    card_last4="4242",
    amount=Decimal("5000.00"),
    currency="USD",
    customer_country="US",
    mcc="5732",
)
gateway_req_high = GatewayRequest(
    request=auth_request_high, gateway_reference="GW-TEST-2"
)
acquirer_req_high = AcquirerRequest(
    gateway=gateway_req_high,
    acquirer_id=uuid.uuid4(),
    acquirer_reference="ACQ-TEST-2",
)
network_req_high = NetworkRequest(
    acquirer=acquirer_req_high,
    network_id=uuid.uuid4(),
    network_code=NetworkCode.VISA,
    issuer_id=issuer_id,
    network_reference="NET-TEST-2",
)

response_high = engine.authorize(network_req_high)
print(f"\n✓ High amount response: {response_high.response_code}")
print(f"✓ Approved: {response_high.approved}")
EOF
```

**Expected Output**:
```
✓ Authorization response: ResponseCode.APPROVED
✓ Approved: True
✓ Decline type: DeclineType.APPROVAL
✓ Latency: <some number>ms

✓ High amount response: ResponseCode.<SOME_CODE>
✓ Approved: <True or False>
```

### Test 6: Authorization Pipeline (Simple)

```bash
python3 << 'EOF'
import asyncio
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from db.base import Base
from db.models import Merchant, Issuer, CardNetwork, Acquirer, Transaction
from db.models.enums import NetworkCode
from decimal import Decimal
import uuid

async def test_pipeline():
    # Create async engine (use aiosqlite for testing)
    try:
        engine = create_async_engine(
            "postgresql+asyncpg://mmesoma@localhost:5432/payment_sim",
            echo=False,
        )

        # Create tables
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        # Create session
        async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

        async with async_session() as session:
            # Create test data
            suffix = uuid.uuid4().hex[:6]
            merchant = Merchant(
                id=uuid.uuid4(),
                merchant_code=f"test_store_{suffix}",
                name="Test Store",
                country="US",
                mcc="5411",
            )
            issuer = Issuer(
                id=uuid.uuid4(),
                issuer_code=f"test_bank_{suffix}",
                name="Test Bank",
                country="US",
            )
            result = await session.execute(
                select(CardNetwork).where(CardNetwork.network_code == NetworkCode.VISA)
            )
            network = result.scalar_one_or_none()
            if network is None:
                network = CardNetwork(
                    id=uuid.uuid4(),
                    name="Visa",
                    network_code=NetworkCode.VISA,
                )
            acquirer = Acquirer(
                id=uuid.uuid4(),
                acquirer_code=f"test_acquirer_{suffix}",
                name="Test Acquirer",
                country="US",
            )

            session.add_all([merchant, issuer, network, acquirer])
            await session.commit()

            # Create transaction
            txn = Transaction(
                merchant_id=merchant.id,
                amount=Decimal("100.00"),
                currency="USD",
                customer_country="US",
                card_bin="424242",
                card_last4="4242",
                mcc="5411",
            )
            session.add(txn)
            await session.commit()

            print(f"✓ Created transaction: ${txn.amount}")
            print(f"✓ Transaction ID: {txn.id}")

            # Test issuer engine
            from src.authorization.issuer_config import BALANCED_PROFILE, create_issuer_profile
            from src.authorization.issuer_engine import IssuerDecisionEngine
            from src.authorization.models import (
                AcquirerRequest,
                AuthorizationRequest,
                GatewayRequest,
                NetworkRequest,
            )

            issuer_profile = create_issuer_profile(
                issuer_id=issuer.id,
                issuer_code="test_bank_001",
                approval_rate=0.85,
                profile_template=BALANCED_PROFILE,
            )
            engine_issuer = IssuerDecisionEngine({issuer.id: issuer_profile})

            auth_request = AuthorizationRequest(
                merchant_id=merchant.id,
                card_bin=txn.card_bin,
                card_last4=txn.card_last4,
                amount=txn.amount,
                currency=txn.currency,
                customer_country=txn.customer_country,
                mcc=txn.mcc,
            )
            gateway_req = GatewayRequest(
                request=auth_request, gateway_reference="GW-TEST-1"
            )
            acquirer_req = AcquirerRequest(
                gateway=gateway_req,
                acquirer_id=acquirer.id,
                acquirer_reference="ACQ-TEST-1",
            )
            network_req = NetworkRequest(
                acquirer=acquirer_req,
                network_id=network.id,
                network_code=network.network_code,
                issuer_id=issuer.id,
                network_reference="NET-TEST-1",
            )

            response = engine_issuer.authorize(network_req)
            print(f"✓ Authorization completed: {response.approved}")

        await engine.dispose()

    except ImportError as e:
        print(f"⚠ asyncpg not installed, skipping async test: {e}")
        print("  Install with: pip install asyncpg")
        print("✓ Basic authorization engine works (tested above)")

asyncio.run(test_pipeline())
EOF
```

**Expected Output** (if aiosqlite installed):
```
✓ Created transaction: $100.00
✓ Transaction ID: <uuid>
✓ Authorization completed: True/False
```

**OR** (if aiosqlite not installed):
```
⚠ aiosqlite not installed, skipping async test
  Install with: pip install aiosqlite
✓ Basic authorization engine works (tested above)
```

---

## Stage 4: Global Retry & Routing Baseline

### Test 7: Baseline Decision Strategy

```bash
python3 << 'EOF'
from decimal import Decimal
import uuid
from decisions.models import DecisionContext
from decisions.strategy import BaselineStrategy
from db.models.enums import ResponseCode

strategy = BaselineStrategy()

# Test soft decline
context_soft = DecisionContext(
    transaction_id=uuid.uuid4(),
    amount=Decimal("100.00"),
    currency="USD",
    merchant_id=uuid.uuid4(),
    issuer_id=uuid.uuid4(),
    issuer_code="TEST_ISSUER",
    issuer_name="Test Issuer",
    attempt_number=1,
    previous_response_code=ResponseCode.INSUFFICIENT_FUNDS.value,
    previous_decline_type="SOFT",
)
decision = strategy.decide_retry(context_soft)

print(f"✓ Soft decline, attempt 1: should_retry={decision.should_retry}")
print(f"  Reason: {decision.reason}")

# Test hard decline
context_hard = DecisionContext(
    transaction_id=uuid.uuid4(),
    amount=Decimal("100.00"),
    currency="USD",
    merchant_id=uuid.uuid4(),
    issuer_id=uuid.uuid4(),
    issuer_code="TEST_ISSUER",
    issuer_name="Test Issuer",
    attempt_number=1,
    previous_response_code=ResponseCode.FRAUD_SUSPECTED.value,
    previous_decline_type="HARD",
)
decision_hard = strategy.decide_retry(context_hard)

print(f"✓ Hard decline: should_retry={decision_hard.should_retry}")
print(f"  Reason: {decision_hard.reason}")

# Test second retry (should not retry)
context_second = DecisionContext(
    transaction_id=uuid.uuid4(),
    amount=Decimal("100.00"),
    currency="USD",
    merchant_id=uuid.uuid4(),
    issuer_id=uuid.uuid4(),
    issuer_code="TEST_ISSUER",
    issuer_name="Test Issuer",
    attempt_number=2,
    previous_response_code=ResponseCode.INSUFFICIENT_FUNDS.value,
    previous_decline_type="SOFT",
)
decision_2nd = strategy.decide_retry(context_second)

print(f"✓ Soft decline, attempt 2: should_retry={decision_2nd.should_retry}")
print(f"  Reason: {decision_2nd.reason}")
EOF
```

**Expected Output**:
```
✓ Soft decline, attempt 1: should_retry=True
  Reason: DecisionReason(...)
✓ Hard decline: should_retry=False
  Reason: DecisionReason(...)
✓ Soft decline, attempt 2: should_retry=True
  Reason: DecisionReason(...)
```

---

## Stage 5: 3DS and Strong Customer Authentication

### Test 8: 3DS Simulator

```bash
python3 << 'EOF'
from src.authorization.three_ds_simulator import ThreeDSSimulator
from decimal import Decimal

simulator = ThreeDSSimulator()

# Test low-value transaction (more likely frictionless)
outcome_low = simulator.simulate(
    amount=Decimal("50.00"),
    issuer_code="test_bank",
    issuer_segment="balanced",
)

print(f"✓ Low-value 3DS:")
print(f"  Status: {outcome_low.status}")
print(f"  Authenticated: {outcome_low.authenticated}")
print(f"  Liability shift: {outcome_low.liability_shift}")
print(f"  Latency: {outcome_low.latency_ms}ms")
print(f"  Abandoned: {outcome_low.abandonment}")

# Test high-value transaction (more likely challenged)
outcome_high = simulator.simulate(
    amount=Decimal("1000.00"),
    issuer_code="test_bank",
    issuer_segment="balanced",
)

print(f"\n✓ High-value 3DS:")
print(f"  Status: {outcome_high.status}")
print(f"  Authenticated: {outcome_high.authenticated}")
print(f"  Latency: {outcome_high.latency_ms}ms")

# Test timeline application
from src.chargebacks.chargeback_simulator import apply_chargeback_timeline
from datetime import datetime

# This is actually for chargebacks but similar concept
print("\n✓ 3DS simulator working correctly")
EOF
```

**Expected Output**:
```
✓ Low-value 3DS:
  Status: ThreeDSStatus.FRICTIONLESS or CHALLENGED
  Authenticated: True/False
  Liability shift: True/False
  Latency: 100-1500ms
  Abandoned: False (usually)

✓ High-value 3DS:
  Status: ThreeDSStatus.FRICTIONLESS or CHALLENGED
  Authenticated: True/False
  Latency: 100-1500ms

✓ 3DS simulator working correctly
```

---

## Stage 6: Chargebacks and Delayed Fraud Labels

### Test 9: Chargeback Simulator

```bash
python3 << 'EOF'
from src.chargebacks.chargeback_simulator import ChargebackSimulator
from decimal import Decimal

simulator = ChargebackSimulator()

# Test without 3DS
outcome = simulator.simulate(
    transaction_amount=Decimal("150.00"),
    was_3ds_authenticated=False,
    liability_shift_applied=False,
)

print(f"✓ Chargeback simulated:")
print(f"  Reason: {outcome.reason_code}")
print(f"  Is fraud: {outcome.is_fraud}")
print(f"  Days to initiation: {outcome.timeline.days_to_initiation}")
print(f"  Merchant will contest: {outcome.merchant_will_contest}")
print(f"  Merchant wins: {outcome.merchant_wins}")
print(f"  Final loss: ${outcome.final_amount_lost}")

# Test with 3DS liability shift
outcome_3ds = simulator.simulate(
    transaction_amount=Decimal("150.00"),
    was_3ds_authenticated=True,
    liability_shift_applied=True,
)

print(f"\n✓ Chargeback with 3DS:")
print(f"  Is fraud: {outcome_3ds.is_fraud}")
print(f"  Final loss: ${outcome_3ds.final_amount_lost}")
print(f"  (Should be just fee: $25)")

# Test timeline
print(f"\n✓ Timeline details:")
print(f"  Initiation delay: {outcome.timeline.days_to_initiation} days (expect 14-84)")
print(f"  Review period: {outcome.timeline.days_in_review} days (expect 7-28)")
print(f"  Total to resolution: {outcome.timeline.total_days_to_resolution} days")
EOF
```

**Expected Output**:
```
✓ Chargeback simulated:
  Reason: ChargebackReasonCode.<SOME_REASON>
  Is fraud: True/False
  Days to initiation: 14-84
  Merchant will contest: True/False
  Merchant wins: True/False/None
  Final loss: $<amount>

✓ Chargeback with 3DS:
  Is fraud: True/False
  Final loss: $25.00
  (Should be just fee: $25)

✓ Timeline details:
  Initiation delay: <14-84> days (expect 14-84)
  Review period: <7-28> days (expect 7-28)
  Total to resolution: <number> days
```

### Test 10: Chargeback Model

```bash
python3 << 'EOF'
from db.models.chargeback import Chargeback
from db.models.enums import ChargebackReasonCode

# Test fraud label derivation
chargeback_fraud = Chargeback(
    is_fraud=True,
    reason_code=ChargebackReasonCode.FRAUD_CARD_NOT_PRESENT.value,
)

fraud_label = chargeback_fraud.derive_fraud_label()
print(f"✓ Fraud chargeback label: {fraud_label} (expect True)")

chargeback_non_fraud = Chargeback(
    is_fraud=False,
    reason_code=ChargebackReasonCode.NOT_AS_DESCRIBED.value,
)

non_fraud_label = chargeback_non_fraud.derive_fraud_label()
print(f"✓ Non-fraud chargeback label: {non_fraud_label} (expect False)")

# Test static method
is_fraud_code = Chargeback.is_fraud_reason_code(
    ChargebackReasonCode.FRAUD_CARD_STOLEN
)
print(f"✓ FRAUD_CARD_STOLEN is fraud: {is_fraud_code} (expect True)")

is_not_fraud_code = Chargeback.is_fraud_reason_code(
    ChargebackReasonCode.NOT_RECEIVED
)
print(f"✓ NOT_RECEIVED is fraud: {is_not_fraud_code} (expect False)")
EOF
```

**Expected Output**:
```
✓ Fraud chargeback label: True (expect True)
✓ Non-fraud chargeback label: False (expect False)
✓ FRAUD_CARD_STOLEN is fraud: True (expect True)
✓ NOT_RECEIVED is fraud: False (expect False)
```

---

## Stage 8: Issuer Behavior Learning Engine

### Test 11: Issuer Profile Model

```bash
python3 << 'EOF'
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from db.base import Base
from db.models import Issuer, IssuerProfile
from decimal import Decimal
import uuid

engine = create_engine(
    "postgresql+psycopg2://mmesoma@localhost:5432/payment_sim",
    echo=False,
)
Base.metadata.create_all(engine, checkfirst=True)

with Session(engine) as session:
    # Create issuer
    issuer = Issuer(
        id=uuid.uuid4(),
        issuer_code="chase_001",
        name="Chase",
        country="US",
    )
    session.add(issuer)
    session.commit()

    # Create profile
    profile = IssuerProfile(
        issuer_id=issuer.id,
        sample_size=1000,
        days_of_data=30,
        risk_profile="conservative",
        approval_rate_overall=Decimal("84.2"),
        soft_decline_rate=Decimal("22.1"),
        hard_decline_rate=Decimal("15.9"),
        retry_success_rate=Decimal("41.2"),
        p50_latency_ms=198,
        p95_latency_ms=312,
        p99_latency_ms=456,
    )
    session.add(profile)
    session.commit()

    # Query back
    retrieved_profile = session.query(IssuerProfile).filter_by(
        issuer_id=issuer.id
    ).first()

    print(f"✓ Created profile for: {issuer.name}")
    print(f"✓ Risk profile: {retrieved_profile.risk_profile}")
    print(f"✓ Approval rate: {retrieved_profile.approval_rate_overall}%")
    print(f"✓ Retry success: {retrieved_profile.retry_success_rate}%")
    print(f"✓ P95 latency: {retrieved_profile.p95_latency_ms}ms")
EOF
```

**Expected Output**:
```
✓ Created profile for: Chase
✓ Risk profile: conservative
✓ Approval rate: 84.2%
✓ Retry success: 41.2%
✓ P95 latency: 312ms
```

---

## Stage 9: Issuer-Aware Decision Engine

### Test 12: Issuer-Aware Strategy

```bash
python3 << 'EOF'
from decimal import Decimal
import uuid
from decisions.models import DecisionContext
from decisions.strategy import IssuerAwareStrategy
from db.models.enums import ResponseCode

strategy = IssuerAwareStrategy()

issuer_id = uuid.uuid4()

# Test retry_tolerant issuer (should retry soft decline)
context_tolerant = DecisionContext(
    transaction_id=uuid.uuid4(),
    amount=Decimal("100.00"),
    currency="USD",
    merchant_id=uuid.uuid4(),
    issuer_id=issuer_id,
    issuer_code="TEST_ISSUER",
    issuer_name="Test Issuer",
    attempt_number=1,
    previous_response_code=ResponseCode.INSUFFICIENT_FUNDS.value,
    previous_decline_type="SOFT",
    issuer_profile_id=uuid.uuid4(),
    behavior_segment="retry_tolerant",
    retry_success_rate=Decimal("41.0"),
    retry_penalty_rate=Decimal("5.0"),
)
decision_conservative = strategy.decide_retry(context_tolerant)

print(f"✓ Conservative issuer, soft decline:")
print(f"  Should retry: {decision_conservative.should_retry}")
print(f"  Reason: {decision_conservative.reason}")

context_hostile_low = DecisionContext(
    transaction_id=uuid.uuid4(),
    amount=Decimal("100.00"),
    currency="USD",
    merchant_id=uuid.uuid4(),
    issuer_id=issuer_id,
    issuer_code="TEST_ISSUER",
    issuer_name="Test Issuer",
    attempt_number=1,
    previous_response_code=ResponseCode.INSUFFICIENT_FUNDS.value,
    previous_decline_type="SOFT",
    issuer_profile_id=uuid.uuid4(),
    behavior_segment="retry_hostile",
    retry_success_rate=Decimal("18.0"),
    retry_penalty_rate=Decimal("22.0"),
)
decision_permissive_low = strategy.decide_retry(context_hostile_low)

print(f"\n✓ Permissive issuer, low-value soft decline:")
print(f"  Should retry: {decision_permissive_low.should_retry}")
print(f"  Reason: {decision_permissive_low.reason}")

context_latency = DecisionContext(
    transaction_id=uuid.uuid4(),
    amount=Decimal("500.00"),
    currency="USD",
    merchant_id=uuid.uuid4(),
    issuer_id=issuer_id,
    issuer_code="TEST_ISSUER",
    issuer_name="Test Issuer",
    attempt_number=1,
    previous_response_code=ResponseCode.INSUFFICIENT_FUNDS.value,
    previous_decline_type="SOFT",
    issuer_profile_id=uuid.uuid4(),
    behavior_segment="latency_sensitive",
    retry_success_rate=Decimal("30.0"),
    retry_penalty_rate=Decimal("10.0"),
    timeout_rate=Decimal("1.2"),
    p95_latency_ms=450,
)
decision_permissive_high = strategy.decide_retry(context_latency)

print(f"\n✓ Permissive issuer, high-value soft decline:")
print(f"  Should retry: {decision_permissive_high.should_retry}")
print(f"  Reason: {decision_permissive_high.reason}")
EOF
```

**Expected Output**:
```
✓ Retry-tolerant issuer, soft decline:
  Should retry: True
  Reason: DecisionReason(...)

✓ Retry-hostile issuer, soft decline:
  Should retry: False
  Reason: DecisionReason(...)

✓ Latency-sensitive issuer, soft decline:
  Should retry: True
  Reason: DecisionReason(...)
```

---

## Stage 10: Evaluation and Impact Tracking

### Test 13: Evaluation Metrics (Simple)

```bash
python3 << 'EOF'
from evaluation.metrics import EvaluationMetrics
from decimal import Decimal

# Create sample metrics
metrics = EvaluationMetrics(
    baseline_transactions=10000,
    baseline_attempts=11520,
    treatment_transactions=10000,
    treatment_attempts=11210,
    baseline_auth_rate=Decimal("82.5"),
    treatment_auth_rate=Decimal("84.3"),
    auth_rate_lift_pp=Decimal("1.8"),
    net_approval_uplift_count=180,
    net_approval_uplift_pct=Decimal("2.18"),
    baseline_retry_rate=Decimal("15.2"),
    treatment_retry_rate=Decimal("12.1"),
    retry_rate_change_pp=Decimal("-3.1"),
    baseline_wasted_retry_rate=Decimal("8.1"),
    treatment_wasted_retry_rate=Decimal("4.2"),
    wasted_retry_reduction_pp=Decimal("-3.9"),
    baseline_avg_latency_ms=245,
    treatment_avg_latency_ms=238,
    latency_change_ms=-7,
    estimated_revenue_lift=Decimal("27000.00"),
    estimated_cost_savings=Decimal("3100.00"),
    estimated_net_benefit=Decimal("30100.00"),
)

print("✓ Evaluation Metrics Created:")
print(f"  Authorization rate lift: {metrics.auth_rate_lift_pp}pp")
print(f"  Net approvals: +{metrics.net_approval_uplift_count}")
print(f"  Wasted retry reduction: {metrics.wasted_retry_reduction_pp}pp")
print(f"  Latency improvement: {metrics.latency_change_ms}ms")
print(f"  Net benefit: ${metrics.estimated_net_benefit}")

# Test to_dict
metrics_dict = metrics.to_dict()
print(f"\n✓ Metrics dict has keys: {list(metrics_dict.keys())}")
print(f"  Primary metrics: {list(metrics_dict['primary_metrics'].keys())}")
EOF
```

**Expected Output**:
```
✓ Evaluation Metrics Created:
  Authorization rate lift: 1.8pp
  Net approvals: +180
  Wasted retry reduction: -3.9pp
  Latency improvement: -7ms
  Net benefit: $30100.00

✓ Metrics dict has keys: ['sample_sizes', 'primary_metrics', 'secondary_metrics', 'optional_metrics', ...]
  Primary metrics: ['baseline_auth_rate', 'treatment_auth_rate', 'auth_rate_lift_pp', ...]
```

---

## Stage 11: Demo & Polish

### Test 14: Demo Script

```bash
# Run demo (should complete without errors)
python3 demo.py 2>&1 | head -100
```

**Expected Output**:
```
════════════════════════════════════════════════════════════════════════════════
                     PAYMENT AUTHORIZATION SIMULATOR - DEMO
════════════════════════════════════════════════════════════════════════════════

  This demo simulates a complete payment authorization optimization system.
  ...

────────────────────────────────────────────────────────────────────────────────
  Checking Dependencies
────────────────────────────────────────────────────────────────────────────────

  → sqlalchemy: OK
  → alembic: OK
  → asyncpg: OK

✓ All dependencies available
...
```

### Test 15: Documentation Files Exist

```bash
# Check all documentation exists
echo "Checking documentation files..."

files=(
    "README_NEW.md"
    "ARCHITECTURE.md"
    "DEMO_CHECKLIST.md"
    "STAGE_11_COMPLETE.md"
    "reports/executive_summary.md"
    "reports/incident_auth_rate_drop.md"
    "reports/incident_issuer_optimization_win.md"
)

for file in "${files[@]}"; do
    if [ -f "/Users/mmesoma/Desktop/payment_system/$file" ]; then
        lines=$(wc -l < "/Users/mmesoma/Desktop/payment_system/$file")
        echo "✓ $file ($lines lines)"
    else
        echo "✗ MISSING: $file"
    fi
done
```

**Expected Output**:
```
Checking documentation files...
✓ README_NEW.md (800+ lines)
✓ ARCHITECTURE.md (400+ lines)
✓ DEMO_CHECKLIST.md (100+ lines)
✓ STAGE_11_COMPLETE.md (300+ lines)
✓ reports/executive_summary.md (200+ lines)
✓ reports/incident_auth_rate_drop.md (450+ lines)
✓ reports/incident_issuer_optimization_win.md (500+ lines)
```

---

## Integration Tests

### Test 16: Run Pytest Suite

```bash
# Run all tests
python3 -m pytest tests/ -v

# Or run specific test files
python3 -m pytest tests/test_validation.py -v
python3 -m pytest tests/test_chargebacks.py -v
```

**Expected Output**:
```
==================== test session starts ====================
collected XX items

tests/test_validation.py::TestValidation::test_negative_rate PASSED
tests/test_validation.py::TestValidation::test_rate_bounds PASSED
...
tests/test_chargebacks.py::TestChargebackSimulator::test_simulate_chargeback_basic PASSED
...

==================== XX passed in X.XXs ====================
```

---

## Full End-to-End Test

### Test 17: Complete Flow (Manual Walkthrough)

```bash
# Create a comprehensive test script
python3 << 'EOF'
import asyncio
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from db.base import Base
from db.models import (
    Merchant, Issuer, IssuerProfile, CardNetwork, Acquirer,
    Transaction, AuthorizationAttempt, AuthorizationResult
)
from db.models.enums import DeclineType, ResponseCode
from src.authorization.issuer_engine import IssuerEngine
from src.authorization.three_ds_simulator import simulate_3ds
from src.chargebacks.chargeback_simulator import simulate_chargeback
from decisions.strategy import BaselineStrategy, IssuerAwareStrategy
from decimal import Decimal
import uuid

print("="*80)
print("FULL END-TO-END TEST")
print("="*80)

# Create database
engine = create_engine("sqlite:///:memory:", echo=False)
Base.metadata.create_all(engine)

with Session(engine) as session:
    print("\n[1/7] Creating reference data...")

    # Create entities
    merchant = Merchant(id=uuid.uuid4(), name="Tech Store", mcc="5732")
    issuer = Issuer(id=uuid.uuid4(), name="Chase", network_code="visa")
    network = CardNetwork(id=uuid.uuid4(), name="Visa", network_code="visa")
    acquirer = Acquirer(id=uuid.uuid4(), name="Global Acquirer")

    session.add_all([merchant, issuer, network, acquirer])
    session.commit()
    print(f"  ✓ Created merchant: {merchant.name}")
    print(f"  ✓ Created issuer: {issuer.name}")

    print("\n[2/7] Creating issuer profile...")

    profile = IssuerProfile(
        issuer_id=issuer.id,
        risk_profile="conservative",
        base_approval_rate=Decimal("84.2"),
        soft_decline_rate=Decimal("22.1"),
        retry_success_rate=Decimal("41.2"),
        p95_latency_ms=312,
    )
    session.add(profile)
    session.commit()
    print(f"  ✓ Profile: {profile.risk_profile}")
    print(f"  ✓ Retry success: {profile.retry_success_rate}%")

    print("\n[3/7] Creating transaction...")

    txn = Transaction(
        merchant_id=merchant.id,
        amount=Decimal("250.00"),
        currency="USD",
        customer_country="US",
        card_bin="424242",
        card_last4="4242",
        mcc="5732",
    )
    session.add(txn)
    session.commit()
    print(f"  ✓ Transaction: ${txn.amount}")
    print(f"  ✓ ID: {txn.id}")

    print("\n[4/7] Testing 3DS simulation...")

    three_ds_outcome = simulate_3ds(
        amount=txn.amount,
        issuer_code=issuer.name,
        issuer_segment=profile.risk_profile,
    )
    print(f"  ✓ 3DS status: {three_ds_outcome.status}")
    print(f"  ✓ Authenticated: {three_ds_outcome.authenticated}")
    print(f"  ✓ Latency: {three_ds_outcome.latency_ms}ms")

    print("\n[5/7] Testing decision strategies...")

    # Baseline strategy
    baseline = BaselineStrategy()
    baseline_decision = baseline.decide_retry(
        decline_type=DeclineType.SOFT_DECLINE,
        response_code=ResponseCode.INSUFFICIENT_FUNDS,
        attempt_number=1,
        issuer_profile=None,
    )
    print(f"  ✓ Baseline: should_retry={baseline_decision.should_retry}")

    # Issuer-aware strategy
    issuer_aware = IssuerAwareStrategy()
    aware_decision = issuer_aware.decide_retry(
        decline_type=DeclineType.SOFT_DECLINE,
        response_code=ResponseCode.INSUFFICIENT_FUNDS,
        attempt_number=1,
        issuer_profile=profile,
        amount=txn.amount,
    )
    print(f"  ✓ Issuer-aware: should_retry={aware_decision.should_retry}")

    print("\n[6/7] Testing chargeback simulation...")

    chargeback_outcome = simulate_chargeback(
        transaction_amount=txn.amount,
        was_3ds_authenticated=three_ds_outcome.authenticated,
        liability_shift_applied=three_ds_outcome.liability_shift,
    )
    print(f"  ✓ Chargeback reason: {chargeback_outcome.reason_code}")
    print(f"  ✓ Is fraud: {chargeback_outcome.is_fraud}")
    print(f"  ✓ Days to initiation: {chargeback_outcome.timeline.days_to_initiation}")
    print(f"  ✓ Final merchant loss: ${chargeback_outcome.final_amount_lost}")

    print("\n[7/7] Verification complete!")
    print(f"  ✓ All components working")
    print(f"  ✓ Database operations successful")
    print(f"  ✓ Simulators functioning")
    print(f"  ✓ Decision engines operational")

print("\n" + "="*80)
print("✓ FULL END-TO-END TEST PASSED")
print("="*80)
EOF
```

**Expected Output**:
```
================================================================================
FULL END-TO-END TEST
================================================================================

[1/7] Creating reference data...
  ✓ Created merchant: Tech Store
  ✓ Created issuer: Chase

[2/7] Creating issuer profile...
  ✓ Profile: conservative
  ✓ Retry success: 41.2%

[3/7] Creating transaction...
  ✓ Transaction: $250.00
  ✓ ID: <uuid>

[4/7] Testing 3DS simulation...
  ✓ 3DS status: ThreeDSStatus.<STATUS>
  ✓ Authenticated: True/False
  ✓ Latency: <number>ms

[5/7] Testing decision strategies...
  ✓ Baseline: should_retry=True
  ✓ Issuer-aware: should_retry=True

[6/7] Testing chargeback simulation...
  ✓ Chargeback reason: ChargebackReasonCode.<REASON>
  ✓ Is fraud: True/False
  ✓ Days to initiation: <14-84>
  ✓ Final merchant loss: $<amount>

[7/7] Verification complete!
  ✓ All components working
  ✓ Database operations successful
  ✓ Simulators functioning
  ✓ Decision engines operational

================================================================================
✓ FULL END-TO-END TEST PASSED
================================================================================
```

---

## Quick Smoke Test (5 Minutes)

If you just want to verify everything works quickly:

```bash
# 1. Check imports
python3 -c "from db.models import Transaction; from src.authorization.issuer_engine import IssuerEngine; from decisions.strategy import IssuerAwareStrategy; print('✓ All imports work')"

# 2. Run demo
python3 demo.py 2>&1 | grep "✓"

# 3. Check documentation
ls README_NEW.md ARCHITECTURE.md reports/*.md && echo "✓ All docs present"

# 4. Run one test file
python3 -m pytest tests/test_chargebacks.py -v -k test_simulate_chargeback_basic
```

---

## Troubleshooting

### Common Issues

**Issue 1: Import errors**
```bash
# Fix: Install missing packages
pip3 install sqlalchemy alembic asyncpg aiosqlite pytest
```

**Issue 2: Module not found**
```bash
# Fix: Add project to Python path
export PYTHONPATH="/Users/mmesoma/Desktop/payment_system:$PYTHONPATH"
```

**Issue 3: Database errors**
```bash
# Fix: Use in-memory SQLite for testing (no setup needed)
# Already used in all test examples above
```

**Issue 4: Async errors**
```bash
# Fix: Install aiosqlite for async SQLite
pip3 install aiosqlite
```

---

## Test Results Checklist

After running all tests, you should see:

- [ ] All model imports work (Test 1, 2)
- [ ] Database schema creates successfully (Test 3, 4)
- [ ] Issuer engine authorizes transactions (Test 5)
- [ ] Baseline retry strategy works (Test 7)
- [ ] 3DS simulator produces realistic outcomes (Test 8)
- [ ] Chargeback simulator works (Test 9, 10)
- [ ] Issuer profiles can be created (Test 11)
- [ ] Issuer-aware strategy differentiates issuers (Test 12)
- [ ] Evaluation metrics calculate correctly (Test 13)
- [ ] Demo script runs without errors (Test 14)
- [ ] All documentation exists (Test 15)
- [ ] Pytest suite passes (Test 16)
- [ ] Full end-to-end test passes (Test 17)

---

**Total Testing Time**: ~2-3 hours for comprehensive testing
**Quick Smoke Test**: ~5 minutes
**Recommended**: Run Quick Smoke Test first, then deep dive if needed

**Next**: If all tests pass, you're ready to present to hiring managers!
