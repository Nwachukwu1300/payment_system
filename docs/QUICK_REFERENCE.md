# Database Schema Quick Reference

## Entity Overview

| Entity | Purpose | Key Fields |
|--------|---------|------------|
| **merchant** | Businesses accepting payments | merchant_code, country, mcc |
| **issuer** | Banks authorizing transactions | issuer_code, country, bin_ranges |
| **card_network** | Networks routing transactions | network_code (VISA, MASTERCARD, etc.) |
| **acquirer** | Processors working with merchants | acquirer_code, country |
| **transaction** | Logical purchase intent | amount, currency, card_bin |
| **authorization_attempt** | Each auth attempt | attempt_number, is_retry, retry_reason |
| **authorization_result** | Outcome of attempt | approved, response_code, decline_type |
| **payment_event** | Immutable event log | event_type, event_data |

## Common Response Codes

| Code | Decline Type | Meaning | Action |
|------|--------------|---------|--------|
| 00 | Approval | Approved | Success |
| 51 | Soft | Insufficient funds | Retry later |
| 61 | Soft | Exceeds withdrawal limit | Retry with 3DS |
| 91 | Soft | Issuer/switch unavailable | Retry same route |
| 68 | Soft | Response timeout | Retry different route |
| 14 | Hard | Invalid card number | Don't retry |
| 54 | Hard | Expired card | Don't retry |
| 59 | Hard | Suspected fraud | Don't retry |
| 43 | Hard | Stolen card | Don't retry |

## Retry Chain Example

```
transaction_id: "txn-123"
│
├─ authorization_attempt (id: "att-1")
│    ├─ attempt_number: 1
│    ├─ is_retry: false
│    ├─ previous_attempt_id: null
│    └─ authorization_result
│         ├─ approved: false
│         ├─ response_code: "51" (insufficient funds)
│         └─ decline_type: "soft_decline"
│
├─ authorization_attempt (id: "att-2")
│    ├─ attempt_number: 2
│    ├─ is_retry: true
│    ├─ retry_reason: "soft_decline"
│    ├─ previous_attempt_id: "att-1"
│    └─ authorization_result
│         ├─ approved: true
│         ├─ response_code: "00"
│         └─ decline_type: "approval"
```

## Key Relationships

```
merchant (1) ──> (N) transaction
transaction (1) ──> (N) authorization_attempt
authorization_attempt (1) ──> (1) authorization_result
authorization_attempt (N) ──> (1) issuer
authorization_attempt (N) ──> (1) card_network
authorization_attempt (N) ──> (1) acquirer
transaction (1) ──> (N) payment_event
```

## Important Indexes

**For authorization rate analysis:**
- `authorization_attempt.issuer_id`
- `authorization_attempt.country`
- `authorization_result.approved`
- `authorization_result.decline_type`

**For retry analysis:**
- `authorization_attempt.is_retry`
- `authorization_attempt.retry_reason`
- `authorization_attempt.previous_attempt_id`

**For 3DS analysis:**
- `authorization_attempt.is_3ds_applied`

**For time-series:**
- `authorization_attempt.created_at`
- `authorization_result.created_at`
- `payment_event.created_at`

## Useful Queries

### Authorization Rate
```sql
SELECT
  COUNT(*) as attempts,
  SUM(CASE WHEN r.approved THEN 1 ELSE 0 END) as approvals,
  ROUND(100.0 * SUM(CASE WHEN r.approved THEN 1 ELSE 0 END) / COUNT(*), 2) as rate
FROM authorization_attempt a
JOIN authorization_result r ON r.authorization_attempt_id = a.id;
```

### Retry Success Rate
```sql
SELECT
  retry_reason,
  COUNT(*) as retries,
  SUM(CASE WHEN r.approved THEN 1 ELSE 0 END) as successes
FROM authorization_attempt a
JOIN authorization_result r ON r.authorization_attempt_id = a.id
WHERE is_retry = true
GROUP BY retry_reason;
```

### Response Code Distribution
```sql
SELECT
  response_code,
  decline_type,
  COUNT(*) as count
FROM authorization_result
GROUP BY response_code, decline_type
ORDER BY count DESC;
```

## Python Model Usage

### Creating a Transaction
```python
from db.models import Transaction
import uuid

transaction = Transaction(
    id=uuid.uuid4(),
    merchant_id=merchant.id,
    amount=Decimal("99.99"),
    currency="USD",
    customer_country="US",
    card_bin="411111",
    card_last4="1111",
    mcc="5411"
)
session.add(transaction)
await session.commit()
```

### Creating an Authorization Attempt
```python
from db.models import AuthorizationAttempt

attempt = AuthorizationAttempt(
    id=uuid.uuid4(),
    transaction_id=transaction.id,
    acquirer_id=acquirer.id,
    network_id=network.id,
    issuer_id=issuer.id,
    attempt_number=1,
    amount=transaction.amount,
    currency=transaction.currency,
    country="US",
    mcc="5411",
    is_retry=False,
    is_3ds_applied=False
)
session.add(attempt)
await session.commit()
```

### Recording a Result
```python
from db.models import AuthorizationResult, ResponseCode, DeclineType

result = AuthorizationResult(
    id=uuid.uuid4(),
    authorization_attempt_id=attempt.id,
    approved=False,
    response_code=ResponseCode.INSUFFICIENT_FUNDS,
    decline_type=DeclineType.SOFT_DECLINE,
    latency_ms=245
)
session.add(result)
await session.commit()
```

### Creating a Retry
```python
from db.models import RetryReason

retry_attempt = AuthorizationAttempt(
    id=uuid.uuid4(),
    transaction_id=transaction.id,
    acquirer_id=acquirer.id,
    network_id=network.id,
    issuer_id=issuer.id,
    attempt_number=2,
    amount=transaction.amount,
    currency=transaction.currency,
    country="US",
    mcc="5411",
    is_retry=True,
    retry_reason=RetryReason.SOFT_DECLINE,
    previous_attempt_id=attempt.id,
    is_3ds_applied=True,
    three_ds_version="2.0"
)
session.add(retry_attempt)
await session.commit()
```

### Logging an Event
```python
from db.models import PaymentEvent, EventType

event = PaymentEvent(
    id=uuid.uuid4(),
    transaction_id=transaction.id,
    authorization_attempt_id=attempt.id,
    event_type=EventType.RESULT_RECEIVED,
    event_data={
        "response_code": "51",
        "decline_type": "soft_decline",
        "latency_ms": 245
    }
)
session.add(event)
await session.commit()
```

## Design Principles Reminder

1. **Append-only** - Never UPDATE or DELETE historical data
2. **UUID keys** - All primary keys are UUIDs
3. **Explicit retries** - Track retry chain via previous_attempt_id
4. **Soft vs Hard** - Always classify declines for retry decisions
5. **Denormalized** - amount/currency/country in attempts for performance
6. **Event sourcing** - Log all state changes to payment_event
7. **Indexed** - Optimized for analytics queries

---

For complete documentation, see [SCHEMA.md](SCHEMA.md)
