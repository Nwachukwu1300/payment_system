# Payment Authorization Simulator

A production-grade simulation platform for card payment authorization flows. This system simulates the complete payment stack from merchant requests through to issuer authorization decisions, enabling deep analysis of authorization optimization strategies.

## Project Vision

This platform simulates how real-world payment systems work:

1. **Merchant** initiates a payment request
2. **Payment Gateway** processes and validates the request
3. **Acquirer** routes the transaction to the appropriate network
4. **Card Network** (Visa, Mastercard, etc.) routes to the issuer
5. **Issuer** (customer's bank) approves or declines the transaction
6. Response flows back through the stack to the merchant

The goal is to build a learning system that understands how different issuers respond to various authorization strategies (retries, alternative routing, 3D Secure) and automatically optimizes for higher authorization rates.

**This is a simulation platform for learning and demonstration purposes. It does NOT process real payments.**

## What This Platform Demonstrates

- Deep understanding of payment authorization flows
- Card network routing and acquirer relationships
- Issuer behavior modeling and response codes
- Authorization optimization strategies (retry logic, smart routing, 3DS decisions)
- Chargeback and fraud label processing
- Machine learning for issuer behavior prediction
- Production-grade API design and observability

## Stage 0: Foundation ✅

Stage 0 establishes a clean, professional foundation. No business logic yet - just infrastructure.

### What's Included

- ✅ Clean Python project structure with separation of concerns
- ✅ FastAPI application with health check endpoints
- ✅ PostgreSQL database with SQLAlchemy ORM
- ✅ Alembic database migrations (placeholder)
- ✅ Environment-based configuration management
- ✅ Structured JSON logging with request ID tracing
- ✅ Docker Compose for local development
- ✅ Pytest testing framework with example tests

**Status: Complete** | [See STAGE_0_COMPLETE.md](STAGE_0_COMPLETE.md)

---

## Stage 1: Event Model & Database Schema ✅

Stage 1 defines the core database schema that all authorization logic depends on. This is the most critical design stage.

### Core Entities

**Reference Data:**
- **merchant** - Businesses accepting payments
- **issuer** - Banks making authorization decisions
- **card_network** - Networks routing transactions (Visa, Mastercard, etc.)
- **acquirer** - Processors working with merchants

**Transaction Data:**
- **transaction** - Logical purchase intent (can have multiple attempts)
- **authorization_attempt** - Each authorization attempt including retries
- **authorization_result** - Outcome of each attempt (approved/declined)
- **payment_event** - Immutable event log for full auditability

### Schema Highlights

**Explicit Retry Modeling:**
```
transaction (1 purchase)
  ├─> attempt 1 (first try) → declined (soft)
  ├─> attempt 2 (retry with 3DS) → declined (soft)
  └─> attempt 3 (retry different route) → approved ✓
```

Each attempt tracks:
- `attempt_number`: Sequence (1, 2, 3...)
- `is_retry`: Boolean flag
- `retry_reason`: Why retry was initiated (timeout, soft_decline, etc.)
- `previous_attempt_id`: Links retry chain

**Soft vs Hard Declines:**
- **Soft decline**: Retry may succeed (insufficient funds, timeout)
- **Hard decline**: Retry will fail (stolen card, expired)

This classification drives retry strategy decisions.

**Event Sourcing:**
Every state change is logged to `payment_event`:
- Transaction created
- Attempt started
- Result received
- Retry scheduled
- 3DS flow initiated

Enables full audit trail and analytics.

### Response Codes

Based on ISO 8583 standard:

| Code | Type | Reason | Retriable? |
|------|------|--------|------------|
| 00 | Approval | Approved | - |
| 51 | Soft | Insufficient funds | Yes |
| 61 | Soft | Exceeds limit | Yes |
| 91 | Soft | Issuer unavailable | Yes |
| 14 | Hard | Invalid card | No |
| 54 | Hard | Expired card | No |
| 59 | Hard | Fraud suspected | No |

### Key Design Decisions

1. **UUID Primary Keys** - Distributed system friendly
2. **Append-Only** - Never update historical data
3. **Denormalization** - amount/currency/country in attempts for analytics performance
4. **Separation of Attempt & Result** - Models timeouts where no result is received
5. **Comprehensive Indexes** - Optimized for issuer behavior analysis

### Database Schema

See [docs/SCHEMA.md](docs/SCHEMA.md) for complete documentation including:
- Entity relationship diagrams
- All table definitions
- Index strategy
- Foreign key cascade rules
- Example analytics queries
- Migration strategy

### Files Added

- `db/models/enums.py` - Payment-specific enums (ResponseCode, DeclineType, etc.)
- `db/models/merchant.py` - Merchant model
- `db/models/issuer.py` - Issuer model
- `db/models/card_network.py` - Card network model
- `db/models/acquirer.py` - Acquirer model
- `db/models/transaction.py` - Transaction model
- `db/models/authorization.py` - Authorization attempt & result models
- `db/models/payment_event.py` - Event log model
- `db/migrations/versions/20260113_2300_initial_schema.py` - Initial migration
- `docs/SCHEMA.md` - Comprehensive schema documentation

### Running Migrations

```bash
# Apply migrations
docker compose exec app alembic upgrade head

# Check current version
docker compose exec app alembic current

# View history
docker compose exec app alembic history
```

**Status: Complete** | This schema is production-ready and designed to scale.

---

## Stage 2: Authorization Flow Simulator ✅

Stage 2 implements a realistic authorization pipeline that processes transactions through all layers and persists complete data.

### Authorization Pipeline

The system simulates the complete payment flow:

```
Merchant Request
      ↓
   Gateway (validates and enriches)
      ↓
   Acquirer (routes to network)
      ↓
   Network (routes to issuer based on BIN)
      ↓
   Issuer (makes authorization decision)
      ↓
   Response (flows back through stack)
```

Each layer:
- Receives structured request
- Adds metadata (references, timestamps)
- Passes to next layer
- Emits events for audit trail

### Issuer Decision Engine

Simulates how issuing banks make authorization decisions:

**Probabilistic Approvals:**
- Each issuer has configurable baseline approval rate (e.g., 85%)
- Decisions are probabilistic based on this rate
- Returns ISO 8583 response codes

**Response Code Distribution:**
- Weighted realistic distribution of decline reasons
- 40% insufficient funds (soft)
- 15% exceeds limit (soft)
- 10% fraud suspected (hard)
- 5% expired card (hard)
- etc.

**Issuer Profiles:**
- Chase USA: 85% approval rate
- Bank of America: 82%
- Wells Fargo: 75%
- Capital One: 68% (aggressive fraud detection)
- Barclays UK: 72%
- HSBC UK: 80%

### What Gets Persisted

For every authorization:
1. **Transaction** record (parent entity)
2. **Authorization Attempt** (with all routing metadata)
3. **Authorization Result** (approval/decline with response code)
4. **Payment Events** (transaction_created, attempt_started, result_received, attempt_completed)

Nothing is implicit. Every step is recorded.

### Running Simulations

```bash
# Start the stack
docker compose up -d

# Run migrations
docker compose exec app alembic upgrade head

# Run simulation (100 transactions)
docker compose exec app python -m src.simulation.cli 100

# Run larger simulation
docker compose exec app python -m src.simulation.cli 1000
```

**Example Output:**
```
============================================================
Payment Authorization Simulation
============================================================
Seeding reference data...
Loaded 5 merchants, 7 issuers, 4 networks, 3 acquirers
Processed 100/100 transactions
============================================================
Simulation Results
============================================================
Total transactions:  100
Approved:            76
Declined:            24
  - Soft declines:   18
  - Hard declines:   6
Errors:              0
Approval rate:       76.0%
============================================================
```

### Seed Data

The simulator creates realistic reference data:

**Networks:**
- Visa, Mastercard, Amex, Discover

**Issuers:**
- 7 issuers with varying approval rates (68%-85%)
- Mix of US and UK banks
- Different risk profiles

**Merchants:**
- E-commerce, fashion, electronics, grocery, restaurant
- Different MCCs (merchant categories)

**Acquirers:**
- Stripe, Adyen, Worldpay

### Logging & Traceability

Every authorization has:
- **Trace ID**: Unique to this authorization attempt
- **Transaction ID**: Links all attempts for same purchase
- **Structured logs** showing flow progression:

```json
{
  "timestamp": "2026-01-13T23:30:45.123Z",
  "level": "INFO",
  "message": "Authorization started",
  "transaction_id": "abc-123",
  "trace_id": "xyz-789",
  "amount": "99.99",
  "currency": "USD"
}
```

### Files Added

**Authorization Pipeline:**
- `src/authorization/__init__.py`
- `src/authorization/models.py` - Pydantic models for pipeline data
- `src/authorization/pipeline.py` - Complete authorization flow
- `src/authorization/issuer_engine.py` - Issuer decision simulation

**Simulation:**
- `src/simulation/__init__.py`
- `src/simulation/seed_data.py` - Reference data seeding
- `src/simulation/runner.py` - Simulation runner with config
- `src/simulation/cli.py` - CLI for running simulations

**Tests:**
- `tests/test_authorization.py` - Complete test suite

### Tests

Comprehensive test coverage:
- ✅ Transaction creation
- ✅ Authorization attempt and result linking
- ✅ Event emission in correct order
- ✅ Approval flow (100% approval rate)
- ✅ Decline flow (0% approval rate)
- ✅ Issuer decision engine approval rates

```bash
# Run tests
docker compose exec app pytest tests/test_authorization.py -v
```

### What This Enables

**Data Generation:**
- Simulate thousands of transactions
- Realistic distribution of approvals/declines
- Complete audit trail via events

**Analytics Ready:**
- Query authorization rates by issuer
- Analyze response code distribution
- Study decline patterns
- Measure latency

**Foundation for Optimization:**
- Data to train retry strategies
- Baseline for measuring improvements
- Real-world-like transaction patterns

### Example Queries

```sql
-- Authorization rate by issuer
SELECT i.name, i.issuer_code,
       COUNT(*) as attempts,
       SUM(CASE WHEN r.approved THEN 1 ELSE 0 END) as approvals,
       ROUND(100.0 * SUM(CASE WHEN r.approved THEN 1 ELSE 0 END) / COUNT(*), 2) as rate
FROM authorization_attempt a
JOIN authorization_result r ON r.authorization_attempt_id = a.id
JOIN issuer i ON i.id = a.issuer_id
GROUP BY i.name, i.issuer_code
ORDER BY rate DESC;

-- Response code distribution
SELECT response_code, decline_type, COUNT(*) as count
FROM authorization_result
GROUP BY response_code, decline_type
ORDER BY count DESC;

-- Transaction timeline (events)
SELECT event_type, event_data, created_at
FROM payment_event
WHERE transaction_id = 'your-transaction-id'
ORDER BY created_at;
```

**Status: Complete** | Authorization pipeline is functional and generating realistic data.

See [STAGE_2_COMPLETE.md](STAGE_2_COMPLETE.md) for full documentation.

---

## Stage 4: Global Retry & Routing Baseline ✅

**Stage 4 implements a naive, rules-based retry and routing system that serves as a baseline for future ML optimization.**

This stage is **intentionally simple**. The goal is to establish baseline metrics that smarter systems can beat.

### What Was Added

**Retry Framework:**
- Global retry policy with max 3 attempts (1 original + 2 retries)
- Rules-based retry eligibility by response code
- Exponential backoff delays (100ms, 500ms, 1000ms)
- Retry chain tracking via `previous_attempt_id`

**Routing Framework:**
- Primary acquirer for first attempt
- Fallback acquirer for retries
- Simple country-based success rate modifiers
- Routing strategy logging

**Enhanced Pipeline:**
- Retry loop support in authorization pipeline
- Multiple authorization attempts per transaction
- RETRY_SCHEDULED events
- Complete retry chain persistence

### Retry Rules (Global & Naive)

```
ALWAYS RETRY (up to max attempts):
- TIMEOUT (68)
- ISSUER_UNAVAILABLE (91)
- NETWORK_ERROR (92)
- SYSTEM_ERROR (96)

SOMETIMES RETRY:
- CONTACT_ISSUER (19): Retry once only

NEVER RETRY (hard declines):
- INSUFFICIENT_FUNDS (51)
- FRAUD_SUSPECTED (59)
- STOLEN_CARD (43)
- LOST_CARD (41)
- INVALID_CARD (14)
- EXPIRED_CARD (54)
```

**Why naive?** These rules apply globally to ALL transactions. No issuer-specific logic, no context awareness, no learning from historical data.

### Routing Strategy (Primary → Fallback)

```
Attempt 1: Primary acquirer
Attempt 2: Fallback acquirer (if available)
Attempt 3: Fallback acquirer (if available)
```

**Why naive?** Always uses the same fallback regardless of issuer, amount, or historical performance.

### Baseline Metrics

These are the targets that ML optimization should beat:

| Metric | Baseline Expected | ML Goal |
|--------|------------------|---------|
| Overall Approval Rate | 76-78% | 82-85% |
| Retry Recovery Rate | 5-10% | 20-30% |
| Approval Uplift from Retries | 2-4 pp | 8-12 pp |
| Wasted Retry Rate | 60-80% | <30% |

**pp = percentage points**

### Example: Retry Chain

```
Transaction: $99.99 USD

Attempt 1:
  - acquirer: Stripe (primary)
  - routing_strategy: "primary"
  - result: TIMEOUT (68)
  - retry_scheduled: yes

Attempt 2:
  - acquirer: Adyen (fallback)
  - routing_strategy: "fallback_attempt_2"
  - previous_attempt_id: [attempt 1 id]
  - result: ISSUER_UNAVAILABLE (91)
  - retry_scheduled: yes

Attempt 3:
  - acquirer: Adyen (fallback)
  - routing_strategy: "fallback_attempt_3"
  - previous_attempt_id: [attempt 2 id]
  - result: APPROVED (00)
  - final: ✓ Success on 3rd attempt
```

### Running with Retries

```bash
# Start stack
docker compose up -d

# Run migrations
docker compose exec app alembic upgrade head

# Run simulation (retries enabled by default)
docker compose exec app python -m src.simulation.cli 100
```

**Output now includes retry metrics:**
```
============================================================
Simulation Results
============================================================
Total transactions:  100
Total attempts:      120  (20 retries)
Approved:            78
Declined:            22
  - Recovered by retry: 5  (5% recovery rate)
Approval rate:       78.0% (+2 pp from retries)
============================================================
```

### Metrics Queries

See [docs/STAGE_4_METRICS.md](docs/STAGE_4_METRICS.md) for comprehensive SQL queries:

**Key Queries:**
- Retry recovery rate
- Approval uplift from retries
- Wasted retry analysis
- Routing strategy performance
- Response code → retry outcome analysis

**Quick Check:**
```sql
-- Overall retry stats
SELECT
  COUNT(DISTINCT transaction_id) as total_txns,
  COUNT(*) as total_attempts,
  SUM(CASE WHEN is_retry THEN 1 ELSE 0 END) as retries
FROM authorization_attempt;

-- Approval rate by attempt number
SELECT
  attempt_number,
  ROUND(100.0 * SUM(CASE WHEN r.approved THEN 1 END) / COUNT(*), 2) as approval_rate
FROM authorization_attempt a
JOIN authorization_result r ON r.authorization_attempt_id = a.id
GROUP BY attempt_number
ORDER BY attempt_number;
```

### Files Added

**Retry & Routing:**
- `src/authorization/retry.py` - Global retry policy
- `src/authorization/routing.py` - Acquirer routing logic
- `src/authorization/issuer_config.py` - Issuer behavior profiles (Stage 3)
- `src/authorization/pipeline.py` - Enhanced with retry loop

**Tests:**
- `tests/test_retry_and_routing.py` - Comprehensive retry and routing tests

**Documentation:**
- `docs/STAGE_4_METRICS.md` - SQL queries for baseline metrics

### Test Coverage

Comprehensive tests verify:
- ✅ Timeout always retries (up to max)
- ✅ NSF never retries
- ✅ Fraud never retries
- ✅ CONTACT_ISSUER retries once
- ✅ Exponential backoff delays
- ✅ Primary → fallback routing
- ✅ Retry chain with `previous_attempt_id`
- ✅ Stops on approval
- ✅ Stops on hard decline
- ✅ Max attempts enforced
- ✅ RETRY_SCHEDULED events emitted
- ✅ Routing strategy recorded

```bash
# Run retry tests
docker compose exec app pytest tests/test_retry_and_routing.py -v
```

### Why This is "Baseline"

**What makes this naive:**
1. **No Issuer Learning**: Same rules for Chase and Capital One
2. **No Context Awareness**: $10 and $10,000 transactions treated identically
3. **No Historical Data**: Doesn't learn which retries actually work
4. **Fixed Routing**: Always primary → fallback, never learns optimal path
5. **No Time Awareness**: Retries at 2am same as 2pm

**What ML can improve:**
- Predict which specific transactions will benefit from retry
- Learn issuer-specific retry windows
- Optimize routing based on transaction characteristics
- Reduce wasted retries by 50%+
- Increase recovery rate from 5-10% to 20-30%

### Design Philosophy

> "Make the baseline simple enough to understand, but realistic enough to beat."

This baseline uses industry-standard retry practices:
- Retry timeouts (everyone does this)
- Retry issuer unavailable (everyone does this)
- Don't retry NSF/fraud (everyone knows this)

But it does it **naively** - same rules for everything.

**The opportunity:** Smart systems can do much better by learning from data.

**Status: Complete** | Baseline retry and routing functional. Ready for ML optimization in future stages.

---

## Stage 7: Analytics Layer & Investigation Dashboards ✅

**Stage 7 adds operational visibility with metrics, investigation views, and dashboards.**

This is not BI vanity work. This is operational tooling that payment teams use to debug authorization problems.

### What Was Added

**Core Metrics Module:**
- Authorization metrics (approval rate, retry effectiveness, latency)
- Issuer breakdown metrics
- Response code distribution with retry outcomes
- Canonical metric definitions used consistently

**Investigation Views:**
- Issuers with approval rate drops
- Problematic response codes driving declines
- Wasted retry patterns
- Issuer latency anomalies

**Analytics API:**
- RESTful endpoints for all metrics
- Investigation query endpoints
- Data validation warnings endpoint

**Streamlit Dashboard:**
- Executive view (high-level metrics and alerts)
- Operational investigation view (detailed breakdowns)
- Real-time validation warnings

**Data Validation:**
- Sanity checks for approval rates
- Retry logic validation
- Data quality checks
- Warnings surfaced prominently

### Core Metrics Defined

**Authorization Metrics:**
```
- Approval Rate: % of transactions ultimately approved
- Retry Rate: % of transactions that trigger retries
- Retry Recovery Rate: % of initially declined txns recovered by retry
- Wasted Retry Rate: % of retries that still result in decline
- Latency: P50, P95, P99 response times
```

**Issuer Metrics:**
```
- Approval rate per issuer
- Average latency per issuer
- Timeout count
- Unavailable count
```

**Response Code Metrics:**
```
- Count and percentage of each code
- Retry outcomes by code (how often retries succeed)
```

### Investigation Workflow

**Question: "Why did approval rate drop?"**

1. Check Executive View → Approval Rate Drops
2. Identify affected issuers
3. Navigate to Investigation View → Issuer Performance
4. Check timeout/unavailable counts
5. Review Latency Anomalies

**Question: "Why are transactions declining?"**

1. Investigation View → Response Code Analysis
2. See top decline reasons
3. Check Problematic Response Codes (last 24h)
4. Review retry outcomes for those codes

**Question: "Are our retries working?"**

1. Executive View → Retry Performance
2. Check Recovery Rate and Wasted Rate
3. Investigation View → Wasted Retry Patterns
4. Identify codes with low recovery (<20%)
5. Consider adjusting retry policy

### Using the Analytics API

```bash
# Start the API
docker compose up -d
docker compose exec app uvicorn src.main:app --host 0.0.0.0 --port 8000

# Get overall metrics
curl http://localhost:8000/analytics/metrics

# Get issuer breakdown
curl http://localhost:8000/analytics/metrics/issuers

# Investigate approval drops
curl "http://localhost:8000/analytics/investigate/approval-drops?hours_back=24"

# Find problematic response codes
curl "http://localhost:8000/analytics/investigate/problematic-codes"

# Check data validation
curl http://localhost:8000/analytics/validation
```

### Using the Dashboard

```bash
# Install streamlit
pip install streamlit

# Run dashboard
streamlit run analytics/dashboard.py

# Open browser to http://localhost:8501
```

**Dashboard Features:**
- Executive summary with key metrics
- Validation warnings (data quality alerts)
- Approval rate drop detection
- Issuer performance table
- Response code breakdown
- Wasted retry analysis
- Latency anomaly detection

### Example Investigation

**Scenario:** Approval rate dropped from 78% to 72%

**Step 1: Check Dashboard**
- Executive View shows 6pp drop
- Validation warning: "Approval rate below normal"
- Approval Drops section shows: "WELLS_US: 75% → 65%"

**Step 2: Investigate Issuer**
```sql
SELECT
    COUNT(*) as attempts,
    SUM(CASE WHEN r.response_code = '68' THEN 1 ELSE 0 END) as timeouts,
    SUM(CASE WHEN r.response_code = '91' THEN 1 ELSE 0 END) as unavailable
FROM authorization_attempt a
JOIN authorization_result r ON r.authorization_attempt_id = a.id
JOIN issuer i ON i.id = a.issuer_id
WHERE i.issuer_code = 'WELLS_US'
  AND a.created_at >= NOW() - INTERVAL '24 hours';
```

**Step 3: Root Cause**
- Timeout count increased 300%
- Latency anomaly detected (+85% p95 latency)
- Conclusion: Wells Fargo issuer degradation

**Step 4: Action**
- Route traffic away from Wells temporarily
- Set up alert for timeout rate > 5%
- Monitor for recovery

### Metrics API Reference

**GET /analytics/metrics**
- Returns: AuthorizationMetrics
- Params: start_date, end_date (optional)

**GET /analytics/metrics/issuers**
- Returns: List[IssuerMetrics]
- Sorted by approval rate descending

**GET /analytics/metrics/response-codes**
- Returns: List[ResponseCodeMetrics]
- Includes retry outcomes

**GET /analytics/investigate/approval-drops**
- Returns: Issuers with significant drops
- Params: hours_back, comparison_hours, min_drop

**GET /analytics/investigate/problematic-codes**
- Returns: Response codes driving most declines
- Params: hours_back, min_percentage

**GET /analytics/investigate/wasted-retries**
- Returns: Retry patterns with low recovery
- Params: hours_back, min_retry_count

**GET /analytics/investigate/latency-anomalies**
- Returns: Issuers with abnormal latency
- Params: hours_back, comparison_hours, min_increase_pct

**GET /analytics/validation**
- Returns: List[ValidationWarning]
- Data quality and sanity checks

### Data Validation Checks

**Approval Rate Validation:**
- ❌ Error if < 50%
- ⚠️ Warning if < 65%
- ⚠️ Warning if > 95%

**Retry Logic Validation:**
- ❌ Error if soft declines but no retries
- ⚠️ Warning if hard declines are retried
- ⚠️ Warning if recovery rate < 1%
- ⚠️ Warning if wasted retry rate > 85%

**Data Quality Validation:**
- ❌ Error if attempts without results
- ❌ Error if retries without previous_attempt_id
- ⚠️ Warning if unrealistic latency

### Files Added

**Analytics Module:**
- `analytics/metrics.py` - Core metrics calculations
- `analytics/investigations.py` - Investigation queries
- `analytics/validation.py` - Data validation checks
- `analytics/dashboard.py` - Streamlit dashboard
- `analytics/__init__.py` - Module exports

**API:**
- `api/analytics.py` - FastAPI analytics endpoints
- `src/main.py` - Updated to register analytics router

### Example Output

**Metrics API Response:**
```json
{
  "total_transactions": 1000,
  "total_attempts": 1150,
  "approved_transactions": 765,
  "approval_rate": 76.5,
  "declined_transactions": 235,
  "soft_declines": 180,
  "hard_declines": 55,
  "transactions_with_retries": 150,
  "total_retries": 150,
  "retry_rate": 15.0,
  "recovered_by_retry": 12,
  "retry_recovery_rate": 5.1,
  "wasted_retries": 138,
  "wasted_retry_rate": 92.0,
  "avg_latency_ms": 165
}
```

**Validation Warnings:**
```json
[
  {
    "severity": "warning",
    "category": "retry_logic",
    "message": "Wasted retry rate is very high: 92.0%",
    "details": "Most retries are failing. Consider more selective retry logic."
  }
]
```

### Design Philosophy

**Operational Focus:**
- Answer specific debugging questions
- Surface actionable insights
- Minimal visualization, maximum insight

**Not Included (Intentionally):**
- No fancy charts
- No trend predictions
- No ML insights (yet)
- No external integrations

**Why Simple:**
- Payment ops teams need answers fast
- Complex dashboards slow investigation
- Clear metrics > pretty graphs

### Example Investigation Questions

**1. "Why did approval rate drop?"**
→ `/analytics/investigate/approval-drops`

**2. "Which issuer is having problems?"**
→ `/analytics/metrics/issuers` (sort by approval rate)

**3. "What's the main decline reason?"**
→ `/analytics/investigate/problematic-codes`

**4. "Are retries helping?"**
→ `/analytics/metrics` (check retry_recovery_rate)

**5. "Which retries are wasteful?"**
→ `/analytics/investigate/wasted-retries`

**6. "Is an issuer slow?"**
→ `/analytics/investigate/latency-anomalies`

**7. "Is our data quality good?"**
→ `/analytics/validation`

### Next Steps

With Stage 7 analytics in place, you can:

1. **Monitor baselines** from Stage 4
2. **Detect anomalies** in real-time
3. **Debug authorization issues** systematically
4. **Measure improvement** when adding ML (Stage 8)
5. **Validate data quality** before training models

**Status: Complete** | Analytics layer provides operational visibility for debugging and optimization.

---

### What's Coming Next (Future Stages)

- Stage 8: Machine learning for retry optimization
- Stage 9: Intelligent routing based on historical performance
- Stage 10: 3D Secure decision engine
- Stage 11: Fraud detection and chargeback processing

## Technology Stack

- **Python 3.11** - Core language
- **FastAPI** - Modern async web framework
- **PostgreSQL 15** - Relational database
- **SQLAlchemy 2.0** - Async ORM
- **Alembic** - Database migrations
- **Pydantic** - Configuration and validation
- **Pytest** - Testing framework
- **Docker & Docker Compose** - Containerization

## Project Structure

```
payment_system/
├── src/                      # Core application logic
│   ├── core/                 # Configuration and utilities
│   │   ├── config.py         # Settings management
│   │   └── logging.py        # Structured logging
│   └── main.py               # FastAPI application entry point
├── api/                      # API endpoints
│   ├── health.py             # Health check endpoints
│   └── dependencies.py       # Shared dependencies
├── db/                       # Database layer
│   ├── base.py               # SQLAlchemy base
│   ├── session.py            # Session management
│   └── migrations/           # Alembic migrations
├── analytics/                # Analytics module (placeholder)
├── jobs/                     # Background jobs (placeholder)
├── tests/                    # Test suite
│   ├── conftest.py           # Pytest fixtures
│   └── test_health.py        # Example tests
├── config/                   # Configuration files
│   └── .env.example          # Environment variables template
├── docker-compose.yml        # Local development stack
├── Dockerfile                # Application container
├── requirements.txt          # Python dependencies
└── README.md                 # This file
```

## Getting Started

### Prerequisites

- Docker and Docker Compose
- (Optional) Python 3.11+ for local development

### Quick Start

1. **Clone the repository**
   ```bash
   cd payment_system
   ```

2. **Create environment file**
   ```bash
   cp config/.env.example .env
   ```

3. **Start the stack**
   ```bash
   docker-compose up --build
   ```

   This will:
   - Start PostgreSQL database
   - Build and start the FastAPI application
   - Expose the API on `http://localhost:8000`

4. **Verify the system is running**
   ```bash
   # Basic health check
   curl http://localhost:8000/health

   # Database connectivity check
   curl http://localhost:8000/health/db
   ```

   You should see:
   ```json
   {
     "status": "healthy",
     "service": "payment-authorization-simulator",
     "version": "0.1.0"
   }
   ```

### API Documentation

Once the application is running, visit:

- **Interactive API docs (Swagger)**: http://localhost:8000/docs
- **Alternative API docs (ReDoc)**: http://localhost:8000/redoc

### Running Tests

```bash
# Run all tests
docker-compose exec app pytest

# Run with verbose output
docker-compose exec app pytest -v

# Run specific test file
docker-compose exec app pytest tests/test_health.py
```

### Database Migrations

```bash
# Create a new migration
docker-compose exec app alembic revision --autogenerate -m "description"

# Apply migrations
docker-compose exec app alembic upgrade head

# Rollback one migration
docker-compose exec app alembic downgrade -1

# View migration history
docker-compose exec app alembic history
```

### Viewing Logs

```bash
# View all logs
docker-compose logs -f

# View app logs only
docker-compose logs -f app

# View database logs only
docker-compose logs -f db
```

### Stopping the Stack

```bash
# Stop services (keeps data)
docker-compose down

# Stop services and remove volumes (destroys data)
docker-compose down -v
```

## Development Workflow

### Local Development Setup

For faster development with hot reload:

1. The Docker Compose setup already mounts source code volumes
2. Changes to Python files will automatically reload the application
3. No need to rebuild the container for code changes

### Code Quality

This project follows Python best practices:

- Type hints throughout the codebase
- Comprehensive docstrings
- Structured logging for observability
- Async/await for I/O operations
- Separation of concerns (API, business logic, data layer)

### Adding New Endpoints

1. Create endpoint in `api/` directory
2. Register router in `src/main.py`
3. Add tests in `tests/`
4. Update this README if needed

### Adding Database Models

1. Create model in `db/` directory
2. Import model in `db/base.py` (for migrations)
3. Run `alembic revision --autogenerate`
4. Review and edit the migration
5. Run `alembic upgrade head`

## Configuration

Environment variables are loaded from `.env` file. See `config/.env.example` for all available options.

Key configuration areas:

- **Environment**: `ENVIRONMENT` (development/staging/production)
- **API Settings**: `API_HOST`, `API_PORT`, `DEBUG`
- **Database**: `DATABASE_URL`, connection pooling
- **Logging**: `LOG_LEVEL`, `LOG_JSON`
- **Simulation**: Placeholder parameters for future stages

## Observability

### Request Tracing

Every request gets a unique `X-Request-ID` header that flows through logs:

```bash
curl -H "X-Request-ID: my-custom-id" http://localhost:8000/health
```

All logs for this request will include `"request_id": "my-custom-id"`.

### Structured Logging

Logs are JSON-formatted for easy parsing:

```json
{
  "timestamp": "2026-01-13T22:00:00.000Z",
  "name": "api.health",
  "levelname": "INFO",
  "message": "Health check requested",
  "request_id": "abc-123",
  "service": "payment-authorization-simulator"
}
```

## Roadmap

### Stage 1: Core Transaction Flow
- Transaction models and schemas
- Authorization request/response handling
- Basic issuer simulation
- Response code library

### Stage 2: Authorization Logic
- Retry strategies
- Routing rules engine
- 3D Secure decision logic
- Timeout handling

### Stage 3: Issuer Behavior
- Issuer-specific response patterns
- Decline reason categorization
- Soft vs hard decline logic
- Issuer parameter sensitivity

### Stage 4: Learning & Optimization
- Issuer behavior tracking
- Authorization rate metrics
- ML model for issuer prediction
- Adaptive retry and routing

### Stage 5: Fraud & Chargebacks
- Delayed fraud labels
- Chargeback simulation
- Impact on issuer learning
- Risk scoring integration

---

## Stage 8: Issuer Behavior Learning Engine ✅

**Stage 8 implements domain-driven learning of issuer behavior from historical data.**

This is NOT black-box ML. This is explainable, payment-driven learning that extracts behavioral patterns from historical authorization data.

### What Was Added

**Issuer Profile Schema:**
- `issuer_profile` table with versioned snapshots
- Approval rates by amount band ($0-50, $50-200, $200-1000, $1000+)
- Decline distribution (soft, hard, fraud, NSF, limit)
- Retry behavior metrics (success rate, penalty rate)
- Latency profile (P50, P95, P99, timeout rate)
- Behavior segment classification
- Risk profile classification

**Feature Computation:**
- Computes issuer metrics from 30-day rolling window
- Excludes recent 24 hours (incomplete data)
- Handles low-volume issuers gracefully
- Calculates confidence scores based on sample size and variance
- Supports amount-band specific approval rates

**Segmentation Logic:**
- Rule-based classification (NOT ML)
- Segments: `low_volume`, `retry_tolerant`, `retry_hostile`, `high_fraud_sensitivity`, `latency_sensitive`, `standard`
- Risk profiles: `conservative`, `balanced`, `permissive`
- Explainable segment definitions
- Actionable recommendations per segment

**Learning Job:**
- CLI for learning profiles: `python -m learning.cli`
- Commands: `learn-all`, `learn-issuer`, `show-profile`, `list-profiles`
- Automated profile computation and persistence
- Change detection and logging
- Validation warnings surfaced

**Profile Validation:**
- Sample size validation (min 100 for confidence)
- Metric bounds checking (approval rate, retry rate, latency)
- Internal consistency checks (percentiles, decline totals)
- Stability validation (profile shouldn't change by >10pp)
- Warnings categorized by severity (error, warning, info)

### Issuer Segments Explained

**Retry Tolerant:**
- Retry success rate >15%, penalty rate <10%
- Retries often succeed
- **Recommendation:** Implement aggressive retry policies

**Retry Hostile:**
- Retry success rate <5%, penalty rate >20%
- Retries make things worse (soft → hard)
- **Recommendation:** Minimize retry attempts

**High Fraud Sensitivity:**
- Fraud decline rate >12%
- Strict security controls
- **Recommendation:** Use 3DS authentication

**Latency Sensitive:**
- Timeout rate >5% OR unavailable rate >3% OR P95 latency >500ms
- Performance/availability issues
- **Recommendation:** Use longer timeouts, consider backup routing

**Low Volume:**
- Sample size <100
- Insufficient data for reliable classification
- **Recommendation:** Use network averages instead

**Standard:**
- No extreme characteristics
- **Recommendation:** Use standard retry/routing strategies

### Using the Learning Engine

**Learn profiles for all issuers:**
```bash
python -m learning.cli learn-all
```

**Learn profile for specific issuer:**
```bash
python -m learning.cli learn-issuer CHASE_US
```

**Show existing profile:**
```bash
python -m learning.cli show-profile WELLS_US
```

**List all profiles:**
```bash
python -m learning.cli list-profiles
```

### Example Profile Output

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

  Issuer responds well to retries. Retry success rate >15% and penalty
  rate <10%. Retrying soft declines is effective.

  Issuer has moderate authorization policies with approval rate between
  70-85%. Typical risk appetite.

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

### Profile Schema

**Database Table:** `issuer_profile`

Key fields:
- `issuer_id` - Foreign key to issuer
- `snapshot_timestamp` - When profile was computed
- `sample_size` - Number of authorization attempts analyzed
- `confidence_score` - Profile reliability (0-100)
- `approval_rate_overall` - Overall approval percentage
- `approval_rate_0_50` through `approval_rate_1000_plus` - Amount bands
- `soft_decline_rate`, `hard_decline_rate` - Decline distribution
- `retry_success_rate`, `retry_penalty_rate` - Retry behavior
- `p50_latency_ms`, `p95_latency_ms`, `p99_latency_ms` - Latency profile
- `behavior_segment` - Behavioral classification
- `risk_profile` - Risk appetite classification
- `notes` - Profile quality warnings

### Feature Computation Details

**Rolling Window:**
- Default: 30 days of historical data
- Excludes last 24 hours (incomplete, may change)
- Configurable via CLI options

**Amount Bands:**
```python
$0-50      # Small transactions
$50-200    # Medium transactions
$200-1000  # Large transactions
$1000+     # Very large transactions
```

**Confidence Score:**
- Based on sample size (larger = higher confidence)
- Based on days of data (more days = higher confidence)
- Based on variance (lower variance = higher confidence)
- Score ranges: 0-100
- <50 = Low confidence (use with caution)
- 50-80 = Medium confidence
- >80 = High confidence

**Validation Checks:**
- Sample size ≥100 (warning if <100, error if <10)
- Approval rate 30-98% (warnings outside range)
- Retry success rate ≤50% (warning if higher)
- Profile stability: changes should be <10pp
- Internal consistency: P50 ≤ P95 ≤ P99

### Design Philosophy

**Why NOT Machine Learning?**

This stage deliberately avoids ML for good reasons:

1. **Explainability**: Payment teams need to understand WHY a decision was made
2. **Stability**: Rule-based segments don't drift over time
3. **Debuggability**: Can trace exactly how a classification was computed
4. **Trust**: Payment ops won't trust black-box models
5. **Simplicity**: No model training, no hyperparameters, no drift detection

**What Makes This "Learning"?**

- Automatically extracts patterns from historical data
- Adapts to issuer behavior changes over time
- Builds statistical profiles with confidence bounds
- Segments issuers into actionable categories
- Provides data-driven recommendations

**This is domain-driven feature engineering, not ML.**

### Files Created

```
learning/
├── __init__.py              # Module exports
├── feature_computation.py   # Extract metrics from historical data
├── segmentation.py          # Rule-based issuer classification
├── profile_learner.py       # Orchestrate learning and persistence
├── validation.py            # Profile quality validation
└── cli.py                   # Command-line interface

db/models/issuer_profile.py  # Profile database model
db/migrations/versions/002_issuer_profiles.py  # Migration
```

### Integration Points

**Profiles are now learned but NOT yet used.**

Future stages will use these profiles to:
- Stage 9: Issuer-specific retry policies
- Stage 10: Intelligent routing based on profiles
- Stage 11: 3DS decision optimization
- Stage 12: Real-time profile updates

For now, profiles are:
- Computed on demand via CLI
- Stored with full history (snapshots)
- Validated for quality
- Surfaced with recommendations

**This establishes the foundation for data-driven optimization.**

---

## Stage 9: Issuer-Aware Decision Engine ✅

**Stage 9 applies learned profiles to make intelligent authorization decisions.**

This stage replaces global rules with issuer-specific logic. All decisions are explainable and logged.

### What Was Added

**Decision Strategy Framework:**
- `BaselineStrategy` - Global rules (Stage 4 logic)
- `IssuerAwareStrategy` - Profile-based intelligent decisions
- Strategy switching support (can run both for comparison)
- All decisions are deterministic and testable

**Issuer-Aware Retry Logic:**
- **Retry Hostile Issuers** - Only retry timeout/unavailable, NOT soft declines
- **Retry Tolerant Issuers** - Aggressive retry on all soft declines
- **Latency Sensitive Issuers** - Add 2-second delay before retry
- **Low Volume Issuers** - Fall back to baseline (insufficient data)

**Issuer-Aware Routing:**
- Consider issuer latency profile when selecting acquirer
- Placeholder for future acquirer performance tracking
- Extensible for smart routing strategies

**3DS Decision Hooks:**
- Recommend 3DS for `high_fraud_sensitivity` issuers
- Recommend 3DS for high-value ($1000+) with low approval rate
- Baseline never uses 3DS
- Full 3DS implementation in future stages

**Decision Logging & Explainability:**
- Every decision logs full context
- Captures which profile metrics were used
- Includes reasoning and confidence level
- Structured JSON logs for analysis
- Human-readable formatted output

### Decision Examples

**Example 1: Retry Hostile Issuer**

```python
# Context: NSF decline (code 51, soft decline)
# Issuer: retry_success_rate=3%, retry_penalty_rate=25%

Baseline Decision:
  Should Retry: True (always retry soft declines)
  Reason: "Retry soft declines per global policy"

Issuer-Aware Decision:
  Should Retry: False (avoid penalty for hostile issuer)
  Reason: "Do not retry soft declines for retry_hostile issuer
          (success_rate=3%, penalty_rate=25%)"
  Profile Metrics: {behavior_segment: retry_hostile, retry_success_rate: 3.0}

IMPACT: Avoids wasted retry attempt that would likely worsen the outcome
```

**Example 2: Latency Sensitive Issuer**

```python
# Context: Timeout (code 68)
# Issuer: timeout_rate=8%, p95_latency=650ms

Baseline Decision:
  Should Retry: True
  Delay: 0ms (immediate retry)
  Reason: "Always retry timeout/unavailable"

Issuer-Aware Decision:
  Should Retry: True
  Delay: 2000ms (2 second delay)
  Reason: "Delayed retry for latency_sensitive issuer
          (timeout_rate=8%, p95=650ms)"
  Profile Metrics: {behavior_segment: latency_sensitive, timeout_rate: 8.0, p95_latency_ms: 650}

IMPACT: Gives slow issuer time to recover, reducing repeat timeouts
```

**Example 3: High Fraud Sensitivity**

```python
# Context: $250 transaction
# Issuer: high_fraud_sensitivity segment

Baseline Decision:
  Use 3DS: False (not implemented in baseline)
  Reason: "3DS not implemented in baseline strategy"

Issuer-Aware Decision:
  Use 3DS: True
  Reason: "Recommend 3DS for high_fraud_sensitivity issuer"
  Confidence: high

IMPACT: Increases approval rate by adding authentication
```

### Using the Decision Engine

**Set Active Strategy:**

```python
from decisions.strategy import set_active_strategy, StrategyMode

# Use baseline (global rules)
set_active_strategy(StrategyMode.BASELINE)

# Use issuer-aware (profile-based)
set_active_strategy(StrategyMode.ISSUER_AWARE)
```

**Make Decisions:**

```python
from decisions.context_builder import DecisionContextBuilder
from decisions.strategy import IssuerAwareStrategy
from decisions.logger import DecisionLogger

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

# Use decision
if result.should_retry:
    await schedule_retry(delay_ms=result.retry_delay_ms)
```

**Compare Strategies:**

```python
baseline = BaselineStrategy()
issuer_aware = IssuerAwareStrategy()

baseline_result = baseline.decide_retry(context)
issuer_aware_result = issuer_aware.decide_retry(context)

logger.log_decision_comparison(context, baseline_result, issuer_aware_result)
```

### Demo Commands

**Compare Retry Decisions:**

```bash
python -m decisions.demo compare-retry-decisions

# Output:
# ================================================================================
# DECISION ENGINE COMPARISON: RETRY DECISIONS
# ================================================================================
#
# SCENARIO: Insufficient Funds (NSF) decline
# Response Code: 51
# Decline Type: SOFT
# Amount: $150.00
#
# --------------------------------------------------------------------------------
# TEST CASE 2: Retry Hostile Issuer
# --------------------------------------------------------------------------------
# Profile: retry_success_rate=3%, retry_penalty_rate=25%
#
# BASELINE DECISION:
#   Should Retry: True
#   Delay: 0ms
#   Reason: Retry soft declines per global policy
#
# ISSUER-AWARE DECISION:
#   Should Retry: False
#   Delay: None
#   Reason: Do not retry soft declines for retry_hostile issuer...
#   Profile Metrics Used: {'behavior_segment': 'retry_hostile', ...}
#
# ⚠️  DECISIONS DIFFER: True
#    Baseline would retry (wastes resources)
#    Issuer-aware avoids retry (prevents penalty)
```

**Compare 3DS Decisions:**

```bash
python -m decisions.demo compare-3ds-decisions

# Shows how fraud sensitivity affects 3DS recommendations
```

**Show Decision Logging:**

```bash
python -m decisions.demo show-decision-logging

# Demonstrates full decision explainability
```

### Run Tests

```bash
# Run decision engine tests
pytest tests/test_decisions.py -v

# Key tests:
# - test_retry_hostile_differs_from_baseline
# - test_latency_sensitive_differs_from_baseline
# - test_same_context_same_decision (determinism)
# - test_3ds_for_high_fraud_sensitivity
```

### Decision Rules Summary

**Retry Rules (Issuer-Aware):**

| Segment | Timeout/Unavailable | Soft Decline | Hard Decline | Delay |
|---------|---------------------|--------------|--------------|-------|
| retry_hostile | ✅ Retry | ❌ No Retry | ❌ No Retry | 0ms |
| retry_tolerant | ✅ Retry | ✅ Retry | ❌ No Retry | 0ms |
| latency_sensitive | ✅ Retry | ✅ Retry | ❌ No Retry | 2000ms |
| low_volume | ✅ Retry (baseline) | ✅ Retry (baseline) | ❌ No Retry (baseline) | 0ms |
| standard | ✅ Retry (baseline) | ✅ Retry (baseline) | ❌ No Retry (baseline) | 0ms |

**3DS Rules (Issuer-Aware):**

| Condition | Baseline | Issuer-Aware |
|-----------|----------|--------------|
| high_fraud_sensitivity segment | ❌ No 3DS | ✅ Use 3DS |
| High-value ($1000+) + low approval (<70%) | ❌ No 3DS | ✅ Use 3DS |
| All other cases | ❌ No 3DS | ❌ No 3DS |

### Files Created

```
decisions/
├── __init__.py                # Module exports
├── models.py                  # Data models (DecisionContext, DecisionResult)
├── strategy.py                # BaselineStrategy, IssuerAwareStrategy
├── logger.py                  # Decision logging and explainability
├── context_builder.py         # Build contexts from database entities
└── demo.py                    # CLI demonstration

tests/
└── test_decisions.py          # Decision engine tests
```

### Key Design Decisions

**Why Two Strategies?**

Maintaining baseline alongside issuer-aware allows:
- A/B testing to measure improvement
- Gradual rollout (fallback to baseline if needed)
- Clear comparison of impact
- Safety net for edge cases

**Why Explainability Matters:**

Payment teams need to understand:
- WHY a decision was made
- WHICH profile metrics influenced it
- WHAT rule was applied
- HOW confident the system is

Black-box decisions are unacceptable in payments.

**Why Deterministic?**

Same input must always produce same output for:
- Testing and debugging
- Regulatory compliance
- Reproducible investigations
- Trust and reliability

### Integration Points

**Decision engine is ready but NOT yet integrated into authorization pipeline.**

Future integration:
- Stage 10: Integrate retry decisions into authorization flow
- Stage 11: Integrate routing decisions into acquirer selection
- Stage 12: Integrate 3DS decisions into authentication flow

For now, decisions can be:
- Made via API/SDK
- Tested independently
- Compared against baseline
- Logged for analysis

**This establishes intelligent decision-making without touching the core authorization flow.**

---

## Stage 5: 3D Secure and Strong Customer Authentication ✅

Stage 5 implements realistic 3D Secure (3DS) authentication simulation. **3DS improves approval rates but reduces conversion. Both effects must be visible.**

### What is 3DS?

3D Secure is an authentication protocol that proves the cardholder's identity before authorization:
- **Adds customer friction**: Customer must authenticate (password, OTP, biometric)
- **Increases approval rates**: Issuers trust authenticated transactions more
- **Shifts fraud liability**: From merchant to issuer when 3DS succeeds
- **Reduces conversion**: Some customers abandon the authentication flow

**The tradeoff**: Higher approval vs lower conversion

### How 3DS Works (Simulated)

**1. Decision Point**

Before each authorization attempt, the decision engine decides whether to apply 3DS:
- High fraud sensitivity issuers → use 3DS
- High-value transactions (>$1000) with low approval rates (<70%) → use 3DS
- Otherwise → no 3DS

**2. Authentication Flow**

Two possible flows:

**Frictionless** (no customer interaction):
- Low-value (<$100): 80% frictionless
- Medium-value ($100-$500): 60% frictionless
- High-value (>$500): 40% frictionless
- Success rate: 95%
- Abandonment: 5%
- Latency: 100-200ms

**Challenged** (customer must authenticate):
- Complementary to frictionless rates
- Success rate: 85%
- Abandonment: 18% ❌ (transaction fails)
- Latency: 800-1500ms

**3. Issuer Decision (with 3DS boost)**

If 3DS authentication succeeds:
- Approval rate +8-12% (issuer trusts identity)
- Fraud declines -60% (identity verified)
- Velocity limits -40% (confidence in customer)
- Liability shifts to issuer ✅

### Why 3DS Helps Approval

Issuers are more willing to approve because:
- Identity is verified (reduces fraud risk)
- Customer has proven they possess the card
- Regulatory compliance (PSD2 SCA in Europe)
- Liability protection (fraud chargebacks go to issuer)

**Modeled approval uplift**: +8-12% when 3DS succeeds

### Why 3DS Hurts Conversion

Customer friction causes abandonment:
- **Frictionless**: 5% abandon (low friction, but still some)
- **Challenged**: 18% abandon (customer doesn't want to authenticate)

**When a customer abandons, the transaction fails immediately.**

### Liability Shift

When 3DS succeeds:
- Fraud liability moves from merchant to issuer
- Merchant is protected from fraud chargebacks
- Recorded in `liability_shift_applied` flag
- Tracked in evaluation metrics

**This is a key benefit for merchants, despite the conversion cost.**

### 3DS Metrics

The evaluation framework tracks:
- **3DS Application Rate**: % of attempts using 3DS
- **Authentication Success Rate**: % of 3DS that authenticated
- **Abandonment Rate**: % of 3DS where customer abandoned
- **Approval Uplift**: Approval rate with 3DS vs without
- **Latency Impact**: Average 3DS latency
- **Liability Shift Coverage**: % of approved txns protected

**These metrics make the tradeoff visible and measurable.**

### How It's Simulated

**Decision engine hook:**
```python
# In authorization pipeline (before issuer decision)
decision = strategy.decide_3ds(context)

if decision.use_3ds:
    # Simulate 3DS flow
    outcome = simulate_3ds(amount, issuer_code, segment)

    if outcome.abandonment:
        # Customer abandoned - fail transaction
        return declined_response

    # Update request with 3DS info
    request.is_3ds_applied = True
    request.three_ds_authenticated = outcome.authenticated
```

**Issuer approval boost:**
```python
# In issuer engine
if is_3ds and three_ds_authenticated:
    # Conservative issuers benefit most
    approval_rate += 0.12  # +12%
```

**Realistic outcomes:**
- Frictionless: Fast, high success, low abandonment
- Challenged: Slow, lower success, high abandonment
- Failed: No approval boost
- Abandoned: Transaction fails

### Implementation Details

**New fields in `authorization_attempt`:**
- `three_ds_status`: not_applied, frictionless, challenged, failed, abandoned
- `three_ds_authenticated`: True if customer authenticated
- `liability_shift_applied`: True if liability shifted
- `three_ds_latency_ms`: Additional latency from 3DS

**Events emitted:**
- `THREE_DS_INITIATED`: Decision made, about to start 3DS
- `THREE_DS_COMPLETED`: Authentication result, latency, liability shift

**Simulator logic:**
```python
def simulate_3ds(amount, issuer_code, segment):
    # Determine frictionless vs challenged
    is_frictionless = random.random() < frictionless_rate(amount)

    if is_frictionless:
        # Fast, high success, low abandonment
        return frictionless_outcome()
    else:
        # Slow, lower success, high abandonment
        return challenged_outcome()
```

**File**: [src/authorization/three_ds_simulator.py](src/authorization/three_ds_simulator.py)

### Known Limitations

**Out of scope (as specified):**
- No PSD2 exemptions (low-value, recurring, trusted beneficiary)
- No issuer-specific 3DS configurations
- No real authentication (OTP, biometric)
- No 3DS protocol integration (ACS, Directory Server)

**This is a simplified simulation demonstrating the approval/conversion tradeoff.**

### Example Scenarios

**Scenario 1: High-value transaction with fraud-sensitive issuer**
- Amount: $1500
- Issuer: HIGH_FRAUD_SENSITIVITY segment
- Decision: Use 3DS (high value + conservative issuer)
- Flow: Challenged (60% probability for high value)
- Outcome: 82% chance of success (85% auth × 18% abandon)
- If successful: +12% approval boost + liability shift
- Latency: +1150ms average

**Scenario 2: Low-value transaction**
- Amount: $50
- Issuer: Standard segment
- Decision: No 3DS (low value, not fraud sensitive)
- Flow: N/A
- Outcome: Normal approval rate
- Latency: No additional latency

**The simulation demonstrates realistic 3DS behavior and tradeoffs.**

**Status: Complete** | See [STAGE_5_COMPLETE.md](STAGE_5_COMPLETE.md)

---

## Stage 10: Evaluation and Impact Tracking ✅

Stage 10 provides a rigorous framework for measuring the impact of issuer-aware decisions versus baseline strategies. **Without measurement, intelligent decisions have no credibility.**

### Why Evaluation Matters

In payment systems, claims of "improved authorization rates" must be backed by:
- **Statistically valid comparisons**: Controlled experiments with adequate sample sizes
- **Clear methodology**: Time-based or holdout group evaluation
- **Transparent metrics**: Primary, secondary, and financial impact
- **Sanity checks**: Detection of data quality issues
- **Reproducible results**: Documented assumptions and calculations

**This stage implements the evaluation framework needed to prove value.**

### Evaluation Framework

**Two Evaluation Modes:**

1. **Time-Based Split** (before/after)
   - Compare baseline period vs treatment period
   - Same issuers, different time windows
   - Use when rolling out strategy changes
   - Example: Week 1 (global rules) vs Week 2 (issuer-aware)

2. **Holdout Groups** (treatment vs control)
   - Compare treatment issuers vs control issuers
   - Same time period, different issuer groups
   - Use for A/B testing
   - Example: 80% issuers get issuer-aware, 20% stay on baseline

**Data Integrity:**
- Validation prevents period/group overlap
- No data leakage between baseline and treatment
- Sample size checks for statistical validity
- Sanity checks for data quality

### Metrics

**Primary Metrics:**
- **Authorization Rate**: % of transactions eventually approved
  ```
  Authorization Rate = (Approved Transactions / Total Transactions) × 100
  ```
- **Net Approval Uplift**: Additional transactions approved
  ```
  Expected Approvals = Treatment Txns × Baseline Rate
  Net Uplift = Actual Approvals - Expected Approvals
  ```

**Secondary Metrics:**
- **Retry Rate**: % of transactions requiring retries
- **Wasted Retry Rate**: % of retries that didn't help (transaction still declined)
- **Average Latency**: Mean authorization latency

**Financial Impact:**
- **Revenue Lift**: Additional revenue from extra approvals
  ```
  Revenue = Uplift × Avg Transaction Value × Interchange Rate
  ```
- **Cost Savings**: Operational cost avoided by reducing wasted retries
  ```
  Cost Savings = Retries Avoided × Cost Per Retry
  ```
- **Net Benefit**: Total financial impact
  ```
  Net Benefit = Revenue Lift + Cost Savings
  ```

All financial models use explicit assumptions (documented in reports).

### Validation and Sanity Checks

**Automated validation detects:**
- Negative or out-of-bounds rates (>100%)
- Insufficient sample sizes for statistical power
- Lift driven by fewer attempts (data quality issue)
- Unrealistic revenue projections
- Zero-division errors
- Unusual attempt-to-transaction ratios

**Three severity levels:**
- **Error**: Invalid data that prevents reliable evaluation
- **Warning**: Suspicious patterns requiring investigation
- **Info**: Validation passed

### Report Generation

**Automated markdown reports include:**
- Executive summary with key findings
- Methodology explanation (time-based or holdout)
- Primary metrics comparison (baseline vs treatment)
- Secondary metrics (retries, latency)
- Financial impact with explicit assumptions
- Issuer-level breakdown
- What improved, what got worse
- Recommendations based on results
- Statistical significance assessment

**Reports are versioned and reproducible.**

### Visualizations

**Text-based charts for terminal display:**
- Authorization rate comparison (bar charts)
- Retry rate trends
- Wasted retry reduction
- Latency comparison
- Financial impact summary
- Metrics summary table

**Data export formats:**
- JSON for programmatic access
- CSV for spreadsheet analysis
- Structured data for external charting tools (matplotlib, plotly)

### Example Usage

```python
from datetime import datetime, timedelta
from evaluation import (
    EvaluationFramework,
    EvaluationMode,
    EvaluationConfig,
    validate_metrics,
    generate_impact_report,
    generate_all_charts,
)

# Configure time-based evaluation
config = EvaluationConfig(
    mode=EvaluationMode.TIME_BASED,
    baseline_start=datetime.now() - timedelta(days=14),
    baseline_end=datetime.now() - timedelta(days=7),
    treatment_start=datetime.now() - timedelta(days=7),
    treatment_end=datetime.now(),
)

# Run evaluation
framework = EvaluationFramework(session, config)
metrics = await framework.calculate_metrics()

# Validate results
all_passed, validation_results = validate_metrics(metrics, config)

# Generate report
report = await generate_impact_report(
    session=session,
    config=config,
    output_path="reports/impact_report.md",
)

# Display charts
charts = generate_all_charts(metrics)
print(charts)
```

### Known Biases and Limitations

**Time-Based Evaluation:**
- **Temporal effects**: Seasonality, day-of-week patterns can bias results
- **External factors**: Fraud waves, issuer policy changes during evaluation
- **Mitigation**: Use longer evaluation periods, compare similar time windows

**Holdout Evaluation:**
- **Selection bias**: Treatment issuers may differ systematically from control
- **Sample contamination**: Shared merchants across groups
- **Mitigation**: Random assignment, large sample sizes, balance checks

**Financial Model:**
- **Estimates only**: Uses assumed average transaction value and interchange rate
- **Not actual revenue**: Real revenue depends on transaction mix, merchant fees
- **Purpose**: Order-of-magnitude impact, not precise accounting

**Statistical Significance:**
- **Simple heuristic**: Not rigorous hypothesis testing
- **No p-values**: Uses sample size + effect size rules of thumb
- **Purpose**: Directional guidance, not academic rigor

**Always interpret results in context. Evaluation is a tool for insight, not absolute truth.**

### Integration with Decision Engine

Evaluation framework works with:
- Stage 9 decision engine (baseline vs issuer-aware strategies)
- Stage 8 profile learning (behavior segments used in decisions)
- Stage 1 schema (authorization attempts and results)

**Evaluation does NOT modify decisions or profiles.** It only measures.

**Status: Complete** | See `/evaluation/` for implementation

---

## Stage 6: Chargebacks and Delayed Fraud Labels ✅

**Why This Matters:**

In real payment systems, **fraud labels appear weeks after transactions** through the chargeback process. This delay creates critical challenges:

- **No immediate fraud labels**: You can't train fraud models on transaction approval
- **Delayed feedback loop**: Takes 2-12 weeks to discover fraud
- **Incomplete labels**: Many fraudulent transactions never get charged back
- **False positives**: Some chargebacks are legitimate disputes, not fraud

Stage 6 simulates realistic chargeback flows to demonstrate how delayed fraud signals affect payment optimization.

### What We Built

**Chargeback Lifecycle Simulation:**
- Realistic delays: Chargebacks appear 2-12 weeks after transaction (weighted toward 4-8 weeks)
- Multiple stages: Initiated → Under Review → Representment → Resolved
- Win/loss outcomes: Merchants win ~30% of contested chargebacks
- Financial impact: Tracks merchant losses with 3DS liability shift

**Fraud Label Derivation:**
- Only fraud chargebacks create fraud labels
- Non-fraud disputes (product issues) don't indicate fraud
- Labels may never appear for some fraudulent transactions
- Delayed availability tracked in metrics

**Chargeback Types:**
- **Fraud**: Card-not-present fraud, stolen card, account takeover (~30%)
- **Non-Fraud**: Not received, not as described, duplicate processing (~70%)

### How It Works

```python
from src.chargebacks import ChargebackGenerator, simulate_chargeback
from datetime import datetime

# 1. Simulate a chargeback outcome
outcome = simulate_chargeback(
    transaction_amount=Decimal("150.00"),
    was_3ds_authenticated=False,
    liability_shift_applied=False,
)

# Outcome includes:
# - reason_code: Fraud vs non-fraud
# - timeline: Realistic delays (days)
# - merchant_will_contest: True/False
# - merchant_wins: True/False/None
# - final_amount_lost: Financial impact

# 2. Generate chargeback records in database
generator = ChargebackGenerator(session)
chargeback = await generator.generate_chargeback(
    transaction_id=transaction.id,
    authorization_attempt_id=attempt.id,
)

# 3. Check fraud label availability
fraud_label = await generator.get_fraud_label(
    transaction_id=transaction.id,
    as_of_date=datetime(2025, 2, 1),  # Check as of specific date
)

# Returns:
# - True: Fraud chargeback exists
# - False: Only non-fraud chargebacks exist
# - None: No chargeback yet (label not available)
```

### Realistic Timeline Example

```
Transaction Date:        Jan 1, 2025
↓
[2-12 weeks delay]
↓
Chargeback Initiated:    Feb 15, 2025  ← Fraud label NOW available
↓
Review Period:           Feb 16-Mar 1 (1-4 weeks)
↓
Representment Submitted: Mar 1, 2025 (if merchant contests)
↓
Representment Period:    Mar 1-Apr 15 (2-6 weeks)
↓
Chargeback Resolved:     Apr 22, 2025
Final Outcome: Merchant Loss
```

**Key Insight**: Fraud label is delayed by **6+ weeks**. Any fraud model trained on Jan 1 transactions won't have this label until mid-February.

### Financial Impact

**Without 3DS:**
```
Merchant Loses Chargeback:
- Chargeback amount: $150.00
- Chargeback fee:     $25.00
- Total loss:        $175.00

Merchant Wins Chargeback:
- Chargeback amount:  $0.00 (recovered)
- Chargeback fee:    $25.00
- Total loss:        $25.00
```

**With 3DS Liability Shift:**
```
Fraud Chargeback on 3DS-Authenticated Transaction:
- Chargeback amount:  $0.00 (issuer pays)
- Chargeback fee:    $25.00
- Total loss:        $25.00
```

**3DS protects merchants from fraud chargebacks!**

### Chargeback Metrics

New metrics added to evaluation framework:

**Chargeback Rates:**
- `baseline_chargeback_rate`: % of approved transactions charged back
- `treatment_chargeback_rate`: % in treatment period
- `chargeback_rate_change_pp`: Percentage point change

**Fraud Chargebacks:**
- `baseline_fraud_chargeback_rate`: % of chargebacks that are fraud
- `fraud_label_rate`: % of transactions with fraud labels
- `avg_fraud_label_delay_days`: Average delay to fraud label

**Financial Impact:**
- `total_chargeback_losses`: Total merchant losses
- `liability_shift_savings`: Savings from 3DS liability shift
- `merchant_win_rate`: % of contested chargebacks won

### Why Delayed Labels Matter

**Problem 1: Can't train fraud models immediately**
- Transaction happens Jan 1
- Fraud label appears Feb 15
- 6-week gap where fraud is undetectable

**Problem 2: Labels are incomplete**
- Only ~1% of transactions get charged back
- Not all fraud results in chargebacks (customer doesn't notice, amount too small)
- Fraud detection must work without labels

**Problem 3: Non-fraud disputes create noise**
- ~70% of chargebacks are non-fraud (product issues, shipping delays)
- Must distinguish fraud from legitimate disputes

**Impact on Decision Engine:**
- Can't use fraud labels for real-time decisions
- Must rely on indirect signals (velocity, device fingerprint, behavior)
- Fraud optimization requires weeks of data

### Key Files

**Models:**
- [db/models/chargeback.py](db/models/chargeback.py) - Chargeback schema with lifecycle
- [db/models/enums.py](db/models/enums.py:111-151) - Chargeback enums

**Simulator:**
- [src/chargebacks/chargeback_simulator.py](src/chargebacks/chargeback_simulator.py) - Timeline and outcome simulation
- [src/chargebacks/chargeback_generator.py](src/chargebacks/chargeback_generator.py) - Database record generation

**Evaluation:**
- [evaluation/metrics.py](evaluation/metrics.py:87-110) - Chargeback metrics

**Migration:**
- [alembic/versions/006_add_chargeback_table.py](alembic/versions/006_add_chargeback_table.py) - Database migration

**Tests:**
- [tests/test_chargebacks.py](tests/test_chargebacks.py) - Comprehensive chargeback tests

### Usage Examples

**Example 1: Generate chargebacks for simulation**
```python
# Generate chargebacks for 1% of approved transactions
generator = ChargebackGenerator(session)
chargebacks = await generator.batch_generate_chargebacks(
    transaction_ids=[...],
    chargeback_rate=0.01,  # 1%
)
```

**Example 2: Check fraud label availability**
```python
# Check if fraud label is available as of specific date
fraud_label = await generator.get_fraud_label(
    transaction_id=txn.id,
    as_of_date=datetime(2025, 3, 1),
)

if fraud_label is None:
    print("Fraud label not yet available (no chargeback)")
elif fraud_label:
    print("Fraud detected via chargeback")
else:
    print("Non-fraud chargeback (product issue)")
```

**Example 3: Calculate fraud label delay statistics**
```python
stats = await generator.get_fraud_label_delay_stats()
print(f"Average fraud label delay: {stats['avg_delay_days']} days")
print(f"Min delay: {stats['min_delay_days']} days")
print(f"Max delay: {stats['max_delay_days']} days")
```

### Limitations (By Design)

**Simplified Simulation:**
- No PSD2 chargeback rules
- Fixed contestation/win rates (real systems vary by merchant category, evidence quality)
- No chargeback reason code mapping to card network codes (Visa/Mastercard differ)
- No chargeback monitoring program thresholds

**Not Implemented:**
- Real cardholder dispute submission
- Merchant representment evidence upload
- Card network arbitration
- Chargeback-to-transaction ratio monitoring (Visa limits)

**This is a realistic simulation for demonstration, not a production chargeback system.**

### Key Takeaways

1. **Fraud labels are delayed**: 2-12 weeks after transaction
2. **Labels are incomplete**: Not all fraud gets charged back
3. **Non-fraud disputes exist**: ~70% of chargebacks are product/service issues
4. **3DS reduces merchant risk**: Liability shift protects against fraud chargebacks
5. **Can't rely on labels for real-time decisions**: Must use indirect signals

**Stage 6 demonstrates why payment fraud detection is so challenging.**

**Status: Complete** | See [STAGE_6_COMPLETE.md](STAGE_6_COMPLETE.md) for details

---

## Future Stages

### Stage 11: Decision Integration & Smart Routing
- Integrate decision engine into authorization pipeline
- Apply issuer-aware retry decisions in real transactions
- Implement smart routing based on latency profiles
- Use evaluation framework to measure improvement vs baseline
- A/B test baseline vs issuer-aware strategies in production

### Stage 12: 3DS Integration & Optimization
- Integrate 3DS decision hooks into authorization flow
- Implement full 3DS authentication
- Measure approval uplift from 3DS
- Optimize 3DS triggers based on issuer profiles

### Stage 13: Real-Time Profile Updates
- Detect issuer behavior changes in real-time
- Trigger profile recomputation on anomalies
- Alert on significant segment changes

### Stage 14: Analytics & Visualization Dashboard
- Metrics dashboard
- Authorization rate analysis
- Issuer performance comparison
- A/B testing framework

## Contributing

This is a demonstration project. When extending:

1. Follow the existing code structure
2. Add tests for new functionality
3. Update documentation
4. Use type hints and docstrings
5. Maintain separation of concerns

## License

This is a personal demonstration project for showcasing payment systems knowledge.

---

**Built to demonstrate deep understanding of payment authorization systems and production-grade software engineering.**
