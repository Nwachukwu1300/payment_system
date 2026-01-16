# Database Schema Documentation

## Overview

This document describes the database schema for the payment authorization simulator. The schema is designed to model real-world payment authorization flows with explicit support for retries, routing strategies, and event sourcing.

**Design Principles:**
- UUID primary keys for distributed system compatibility
- Append-only (no updates to historical data)
- Explicit retry chain modeling
- Event sourcing for full auditability
- Optimized indexes for issuer behavior analytics
- Referential integrity with appropriate cascade rules

## Entity Relationship Diagram

```
┌─────────────┐
│  merchant   │
└──────┬──────┘
       │
       │ 1:N
       ▼
┌─────────────────┐
│  transaction    │──┐
└────────┬────────┘  │
         │           │ 1:N
         │ 1:N       │
         ▼           ▼
┌──────────────────────────┐      ┌────────────────┐
│  authorization_attempt   │──────│ payment_event  │
└────┬─────────────────────┘ 1:N  └────────────────┘
     │
     │ 1:1
     ▼
┌─────────────────────────┐
│  authorization_result   │
└─────────────────────────┘

┌──────────────┐   ┌───────────────┐   ┌──────────┐
│   acquirer   │   │ card_network  │   │  issuer  │
└──────┬───────┘   └───────┬───────┘   └─────┬────┘
       │                   │                  │
       └───────────┬───────┴──────────────────┘
                   │ (referenced by authorization_attempt)
                   ▼
          authorization_attempt
```

## Core Tables

### Reference Entities

#### merchant
Merchants that accept card payments.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | UUID | PK | Unique merchant identifier |
| merchant_code | VARCHAR(50) | NOT NULL, UNIQUE | External merchant code |
| name | VARCHAR(255) | NOT NULL | Merchant business name |
| country | VARCHAR(2) | NOT NULL | ISO 3166-1 alpha-2 country code |
| mcc | VARCHAR(4) | NOT NULL | Merchant Category Code |
| created_at | TIMESTAMP | NOT NULL | When merchant was onboarded |

**Indexes:** merchant_code, country, mcc

**Example MCC codes:**
- 5411: Grocery stores
- 5812: Restaurants
- 5999: Miscellaneous retail

---

#### issuer
Issuing banks that make authorization decisions.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | UUID | PK | Unique issuer identifier |
| issuer_code | VARCHAR(50) | NOT NULL, UNIQUE | External issuer code |
| name | VARCHAR(255) | NOT NULL | Issuer institution name |
| country | VARCHAR(2) | NOT NULL | Issuer headquarters country |
| bin_ranges | JSONB | NULLABLE | BIN ranges owned by issuer |
| notes | TEXT | NULLABLE | Internal notes for simulation |
| created_at | TIMESTAMP | NOT NULL | When issuer was added |

**Indexes:** issuer_code, country

**Why this matters:**
The issuer is the most critical entity for ML. Each issuer has unique behavior patterns for:
- Retry sensitivity
- 3DS requirements
- Decline reasons
- Time-of-day patterns

---

#### card_network
Card networks that route transactions.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | UUID | PK | Unique network identifier |
| network_code | ENUM | NOT NULL, UNIQUE | Network code (visa, mastercard, etc.) |
| name | VARCHAR(100) | NOT NULL | Network display name |
| created_at | TIMESTAMP | NOT NULL | When network was added |

**Network Codes:**
- VISA
- MASTERCARD
- AMEX (American Express)
- DISCOVER
- JCB
- UNIONPAY

**Indexes:** network_code

---

#### acquirer
Acquiring banks/processors that work with merchants.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | UUID | PK | Unique acquirer identifier |
| acquirer_code | VARCHAR(50) | NOT NULL, UNIQUE | External acquirer code |
| name | VARCHAR(255) | NOT NULL | Acquirer institution name |
| country | VARCHAR(2) | NOT NULL | Acquirer country |
| created_at | TIMESTAMP | NOT NULL | When acquirer was added |

**Indexes:** acquirer_code, country

---

### Transaction Entities

#### transaction
Represents a logical purchase intent.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | UUID | PK | Unique transaction identifier |
| merchant_id | UUID | FK(merchant.id), NOT NULL | Merchant receiving payment |
| amount | NUMERIC(12,2) | NOT NULL, > 0 | Transaction amount |
| currency | VARCHAR(3) | NOT NULL | ISO 4217 currency code |
| customer_country | VARCHAR(2) | NOT NULL | Customer country |
| card_bin | VARCHAR(6) | NOT NULL | First 6 digits of card |
| card_last4 | VARCHAR(4) | NOT NULL | Last 4 digits of card |
| mcc | VARCHAR(4) | NOT NULL | Merchant category |
| created_at | TIMESTAMP | NOT NULL | When transaction initiated |

**Indexes:** merchant_id, currency, customer_country, card_bin, mcc, created_at

**Relationships:**
- 1:N with authorization_attempt
- 1:N with payment_event

**Why amount is denormalized in attempts:**
In rare cases, retry attempts might use a different amount (e.g., after currency conversion error).

---

#### authorization_attempt
Each authorization attempt, including retries.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | UUID | PK | Unique attempt identifier |
| transaction_id | UUID | FK(transaction.id), NOT NULL | Parent transaction |
| acquirer_id | UUID | FK(acquirer.id), NOT NULL | Acquirer routing this |
| network_id | UUID | FK(card_network.id), NOT NULL | Network routing this |
| issuer_id | UUID | FK(issuer.id), NOT NULL | Issuer deciding |
| attempt_number | INTEGER | NOT NULL, > 0 | Sequence (1, 2, 3...) |
| amount | NUMERIC(12,2) | NOT NULL, > 0 | Amount for this attempt |
| currency | VARCHAR(3) | NOT NULL | Currency |
| country | VARCHAR(2) | NOT NULL | Country |
| mcc | VARCHAR(4) | NOT NULL | Merchant category |
| is_retry | BOOLEAN | NOT NULL | True if retry |
| retry_reason | ENUM | NULLABLE | Why retry was initiated |
| previous_attempt_id | UUID | FK(authorization_attempt.id), NULLABLE | Previous attempt in chain |
| is_3ds_applied | BOOLEAN | NOT NULL | True if 3DS used |
| three_ds_version | VARCHAR(10) | NULLABLE | 3DS version (e.g., "2.0") |
| routing_strategy | VARCHAR(100) | NULLABLE | Strategy used (for ML) |
| created_at | TIMESTAMP | NOT NULL | When attempt started |

**Indexes:** transaction_id, acquirer_id, network_id, issuer_id, country, mcc, is_retry, retry_reason, is_3ds_applied, previous_attempt_id, created_at

**Relationships:**
- N:1 with transaction
- 1:1 with authorization_result (optional - attempt may timeout)
- 1:N with payment_event
- Self-referential for retry chain

**Retry Chain Example:**
```
Attempt 1 (is_retry=false, attempt_number=1, previous_attempt_id=null)
  └─> Attempt 2 (is_retry=true, attempt_number=2, previous_attempt_id=attempt_1_id)
        └─> Attempt 3 (is_retry=true, attempt_number=3, previous_attempt_id=attempt_2_id)
```

**Retry Reasons:**
- TIMEOUT: Previous attempt timed out
- NETWORK_ERROR: Network/routing error
- SOFT_DECLINE: Issuer soft decline
- ISSUER_UNAVAILABLE: Issuer was down
- ROUTING_OPTIMIZATION: Trying different route
- THREE_DS_RETRY: Retrying with 3DS

---

#### authorization_result
Outcome of an authorization attempt.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | UUID | PK | Unique result identifier |
| authorization_attempt_id | UUID | FK(authorization_attempt.id), UNIQUE, NOT NULL | The attempt |
| approved | BOOLEAN | NOT NULL | True if approved |
| response_code | ENUM | NOT NULL | ISO 8583 response code |
| decline_type | ENUM | NOT NULL | approval/soft_decline/hard_decline |
| decline_reason | TEXT | NULLABLE | Human-readable reason |
| latency_ms | INTEGER | NOT NULL, >= 0 | Response time in ms |
| created_at | TIMESTAMP | NOT NULL | When result received |

**Indexes:** authorization_attempt_id (unique), approved, response_code, decline_type, created_at

**Relationships:**
- 1:1 with authorization_attempt

**Why separate from attempt?**
An attempt can exist without a result (timeout, network error). This separation models real-world scenarios where we initiated an attempt but never got a response.

**Response Codes:**

| Code | Type | Description | Retriable? |
|------|------|-------------|------------|
| 00 | Approval | Approved | N/A |
| 51 | Soft | Insufficient funds | Yes |
| 61 | Soft | Exceeds limit | Yes |
| 91 | Soft | Issuer unavailable | Yes |
| 68 | Soft | Timeout | Yes |
| 01 | Soft | Contact issuer | Yes |
| 14 | Hard | Invalid card | No |
| 54 | Hard | Expired card | No |
| 59 | Hard | Fraud suspected | No |
| 41 | Hard | Lost card | No |
| 43 | Hard | Stolen card | No |
| 05 | Hard | Do not honor | No |

---

### Event Log

#### payment_event
Immutable event log for all state changes.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | UUID | PK | Unique event identifier |
| transaction_id | UUID | FK(transaction.id), NOT NULL | Transaction |
| authorization_attempt_id | UUID | FK(authorization_attempt.id), NULLABLE | Attempt (null for transaction-level events) |
| event_type | ENUM | NOT NULL | Type of event |
| event_data | JSONB | NOT NULL | Event-specific metadata |
| created_at | TIMESTAMP | NOT NULL | When event occurred |

**Indexes:** transaction_id, authorization_attempt_id, event_type, created_at

**Event Types:**
- TRANSACTION_CREATED: Transaction initiated
- ATTEMPT_STARTED: Authorization attempt began
- ATTEMPT_COMPLETED: Attempt finished
- RETRY_SCHEDULED: Retry was scheduled
- RESULT_RECEIVED: Got response from issuer
- THREE_DS_INITIATED: 3DS flow started
- THREE_DS_COMPLETED: 3DS flow completed

**Event Data Examples:**

```json
// TRANSACTION_CREATED
{
  "merchant_code": "MERCHANT_001",
  "amount": 99.99,
  "currency": "USD"
}

// ATTEMPT_STARTED
{
  "attempt_number": 1,
  "issuer_code": "ISSUER_CHASE",
  "is_retry": false
}

// RESULT_RECEIVED
{
  "response_code": "51",
  "decline_type": "soft_decline",
  "latency_ms": 245
}

// RETRY_SCHEDULED
{
  "retry_reason": "soft_decline",
  "previous_response_code": "51",
  "retry_delay_ms": 5000
}
```

**Why event sourcing?**
- Full audit trail
- Reconstruct any transaction's history
- Debug authorization flows
- Analytics on timing and sequencing
- Compliance and dispute resolution

---

## Enums

### NetworkCode
- `visa`
- `mastercard`
- `amex`
- `discover`
- `jcb`
- `unionpay`

### ResponseCode
Based on ISO 8583 standard.

See table in authorization_result section above.

### DeclineType
- `approval`: Transaction approved
- `soft_decline`: Temporary issue, retry may succeed
- `hard_decline`: Permanent issue, retry will fail

### RetryReason
- `timeout`
- `network_error`
- `soft_decline`
- `issuer_unavailable`
- `routing_optimization`
- `three_ds_retry`

### EventType
- `transaction_created`
- `attempt_started`
- `attempt_completed`
- `retry_scheduled`
- `result_received`
- `three_ds_initiated`
- `three_ds_completed`

---

## Key Design Decisions

### 1. UUID Primary Keys
**Why:** Better for distributed systems, privacy, and prevents enumeration attacks.

### 2. Explicit Retry Modeling
**Why:** Critical for ML. We need to understand:
- How many retries were attempted
- Why each retry was initiated
- The chain of attempts
- Time between retries

Fields supporting this:
- `is_retry`
- `retry_reason`
- `attempt_number`
- `previous_attempt_id`

### 3. Separation of Attempt and Result
**Why:** In production payment systems, you can send an authorization request and never get a response (timeout, network partition). This models that reality.

### 4. Soft vs Hard Decline Classification
**Why:** This is THE critical decision for retry logic:
- Soft decline → retry may succeed (insufficient funds, issuer down)
- Hard decline → retry will fail (stolen card, expired)

The ML model will learn which "soft" declines actually benefit from retries.

### 5. Denormalization
Fields like `amount`, `currency`, `country`, `mcc` are denormalized from transaction into authorization_attempt.

**Why:**
- Analytics queries almost always group by issuer + country + mcc
- Avoids expensive joins in time-series analysis
- In rare cases, retry might use different values

### 6. Event Sourcing
**Why:**
- Full auditability (required for payment compliance)
- Can reconstruct any transaction's history
- Enables sophisticated analytics on timing and sequencing
- Debug production issues

### 7. Indexes for Analytics
Indexes are optimized for common analytics queries:

```sql
-- Authorization rate by issuer and country
SELECT issuer_id, country,
       COUNT(*) as attempts,
       SUM(CASE WHEN approved THEN 1 ELSE 0 END) as approvals
FROM authorization_attempt a
JOIN authorization_result r ON r.authorization_attempt_id = a.id
WHERE created_at >= NOW() - INTERVAL '7 days'
GROUP BY issuer_id, country;

-- Retry effectiveness
SELECT retry_reason,
       COUNT(*) as retry_attempts,
       SUM(CASE WHEN approved THEN 1 ELSE 0 END) as successes
FROM authorization_attempt a
JOIN authorization_result r ON r.authorization_attempt_id = a.id
WHERE is_retry = true
GROUP BY retry_reason;
```

### 8. Immutability
All tables are append-only. Never UPDATE or DELETE historical data.

**Why:**
- Financial audit requirements
- ML training requires stable historical data
- Simplifies concurrent processing

---

## Foreign Key Cascade Rules

| Relationship | On Delete | Rationale |
|--------------|-----------|-----------|
| transaction → merchant | RESTRICT | Can't delete merchant with transactions |
| authorization_attempt → transaction | CASCADE | If transaction deleted, delete attempts |
| authorization_attempt → acquirer/network/issuer | RESTRICT | Reference data shouldn't be deleted |
| authorization_result → authorization_attempt | CASCADE | Result can't exist without attempt |
| payment_event → transaction | CASCADE | Events belong to transaction |

---

## Example Transaction Flow

```sql
-- 1. Create transaction
INSERT INTO transaction (id, merchant_id, amount, currency, ...)
VALUES ('txn-001', 'merchant-001', 99.99, 'USD', ...);

-- 2. Log transaction created event
INSERT INTO payment_event (transaction_id, event_type, event_data)
VALUES ('txn-001', 'transaction_created', '{"amount": 99.99}');

-- 3. First authorization attempt
INSERT INTO authorization_attempt (
  id, transaction_id, attempt_number, is_retry, ...
) VALUES ('attempt-001', 'txn-001', 1, false, ...);

-- 4. Log attempt started
INSERT INTO payment_event (transaction_id, authorization_attempt_id, event_type)
VALUES ('txn-001', 'attempt-001', 'attempt_started');

-- 5. Receive result (soft decline)
INSERT INTO authorization_result (
  authorization_attempt_id, approved, response_code, decline_type, ...
) VALUES ('attempt-001', false, '51', 'soft_decline', ...);

-- 6. Log result
INSERT INTO payment_event (transaction_id, authorization_attempt_id, event_type, event_data)
VALUES ('txn-001', 'attempt-001', 'result_received', '{"response_code": "51"}');

-- 7. Schedule retry
INSERT INTO payment_event (transaction_id, event_type, event_data)
VALUES ('txn-001', 'retry_scheduled', '{"retry_reason": "soft_decline"}');

-- 8. Second attempt (retry with 3DS)
INSERT INTO authorization_attempt (
  id, transaction_id, attempt_number, is_retry, retry_reason,
  previous_attempt_id, is_3ds_applied, ...
) VALUES ('attempt-002', 'txn-001', 2, true, 'soft_decline',
          'attempt-001', true, ...);

-- 9. Receive approval
INSERT INTO authorization_result (
  authorization_attempt_id, approved, response_code, decline_type, ...
) VALUES ('attempt-002', true, '00', 'approval', ...);
```

---

## Analytics Queries

### Authorization Rate by Issuer
```sql
SELECT
  i.name as issuer,
  COUNT(*) as total_attempts,
  SUM(CASE WHEN r.approved THEN 1 ELSE 0 END) as approvals,
  ROUND(100.0 * SUM(CASE WHEN r.approved THEN 1 ELSE 0 END) / COUNT(*), 2) as auth_rate
FROM authorization_attempt a
JOIN authorization_result r ON r.authorization_attempt_id = a.id
JOIN issuer i ON i.id = a.issuer_id
WHERE a.created_at >= NOW() - INTERVAL '7 days'
GROUP BY i.name
ORDER BY auth_rate DESC;
```

### Retry Success Rate
```sql
SELECT
  a.retry_reason,
  COUNT(*) as retry_count,
  SUM(CASE WHEN r.approved THEN 1 ELSE 0 END) as successes,
  ROUND(100.0 * SUM(CASE WHEN r.approved THEN 1 ELSE 0 END) / COUNT(*), 2) as success_rate
FROM authorization_attempt a
JOIN authorization_result r ON r.authorization_attempt_id = a.id
WHERE a.is_retry = true
GROUP BY a.retry_reason;
```

### 3DS Impact
```sql
SELECT
  a.is_3ds_applied,
  COUNT(*) as attempts,
  SUM(CASE WHEN r.approved THEN 1 ELSE 0 END) as approvals,
  ROUND(100.0 * SUM(CASE WHEN r.approved THEN 1 ELSE 0 END) / COUNT(*), 2) as auth_rate
FROM authorization_attempt a
JOIN authorization_result r ON r.authorization_attempt_id = a.id
GROUP BY a.is_3ds_applied;
```

---

## Migration Strategy

### Stage 1 (Current)
- All core tables
- Basic constraints and indexes
- Append-only design

### Future Stages
- Add materialized views for common aggregations
- Add partitioning for authorization_attempt by created_at (for scale)
- Add GIN indexes on event_data JSONB for event queries
- Add tables for chargeback simulation
- Add tables for fraud labels

---

## Compliance Notes

This schema supports:
- **PCI DSS**: Only stores partial card data (BIN + last 4)
- **Audit trails**: Full event log via payment_event
- **Data retention**: All data timestamped for lifecycle management
- **GDPR**: UUIDs prevent enumeration, merchant/customer data can be pseudonymized

---

**This schema is production-ready and designed to scale to millions of transactions while supporting sophisticated ML-driven authorization optimization.**
