# Stage 2 Usage Guide

## Quick Start

### 1. Start the Stack
```bash
docker compose up -d
```

### 2. Run Migrations
```bash
docker compose exec app alembic upgrade head
```

### 3. Run Your First Simulation
```bash
# Generate 100 transactions
docker compose exec app python -m src.simulation.cli 100
```

## Running Simulations

### Different Scales

```bash
# Quick test (10 transactions)
docker compose exec app python -m src.simulation.cli 10

# Small dataset (100)
docker compose exec app python -m src.simulation.cli 100

# Medium dataset (1000)
docker compose exec app python -m src.simulation.cli 1000

# Large dataset (10000)
docker compose exec app python -m src.simulation.cli 10000
```

### Expected Results

**100 transactions:**
- Runtime: ~5-10 seconds
- Approval rate: ~75-78% (varies by random issuer selection)
- Soft declines: ~15-20
- Hard declines: ~5-8

**1000 transactions:**
- Runtime: ~45-60 seconds
- Approval rate: ~76% (converges to issuer average)
- Good dataset for initial analysis

**10000 transactions:**
- Runtime: ~7-10 minutes
- Approval rate: ~76%
- Excellent for ML training

## Analyzing Results

### Connect to Database

```bash
docker compose exec db psql -U postgres -d payment_sim
```

### Useful Queries

#### Overall Stats
```sql
-- Total authorizations
SELECT COUNT(*) FROM transaction;

-- Approval rate
SELECT
  COUNT(*) as total,
  SUM(CASE WHEN approved THEN 1 ELSE 0 END) as approved,
  ROUND(100.0 * SUM(CASE WHEN approved THEN 1 ELSE 0 END) / COUNT(*), 2) as rate
FROM authorization_result;
```

#### By Issuer
```sql
-- Authorization rate by issuer
SELECT
  i.name,
  i.issuer_code,
  COUNT(*) as attempts,
  SUM(CASE WHEN r.approved THEN 1 ELSE 0 END) as approvals,
  ROUND(100.0 * SUM(CASE WHEN r.approved THEN 1 ELSE 0 END) / COUNT(*), 2) as rate
FROM authorization_attempt a
JOIN authorization_result r ON r.authorization_attempt_id = a.id
JOIN issuer i ON i.id = a.issuer_id
GROUP BY i.name, i.issuer_code
ORDER BY rate DESC;
```

#### Response Codes
```sql
-- Response code distribution
SELECT
  response_code,
  decline_type,
  COUNT(*) as count,
  ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) as percentage
FROM authorization_result
GROUP BY response_code, decline_type
ORDER BY count DESC;
```

#### Soft vs Hard Declines
```sql
-- Decline type breakdown
SELECT
  decline_type,
  COUNT(*) as count,
  ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) as percentage
FROM authorization_result
GROUP BY decline_type
ORDER BY count DESC;
```

#### By Merchant
```sql
-- Performance by merchant
SELECT
  m.name,
  m.mcc,
  COUNT(*) as transactions,
  SUM(CASE WHEN r.approved THEN 1 ELSE 0 END) as approved,
  ROUND(100.0 * SUM(CASE WHEN r.approved THEN 1 ELSE 0 END) / COUNT(*), 2) as rate
FROM transaction t
JOIN authorization_attempt a ON a.transaction_id = t.id
JOIN authorization_result r ON r.authorization_attempt_id = a.id
JOIN merchant m ON m.id = t.merchant_id
GROUP BY m.name, m.mcc
ORDER BY rate DESC;
```

#### Transaction Timeline
```sql
-- View events for a specific transaction
SELECT
  event_type,
  event_data,
  created_at
FROM payment_event
WHERE transaction_id = 'YOUR-TRANSACTION-ID'
ORDER BY created_at;
```

#### Latency Analysis
```sql
-- Average latency by issuer
SELECT
  i.name,
  AVG(r.latency_ms) as avg_latency,
  MIN(r.latency_ms) as min_latency,
  MAX(r.latency_ms) as max_latency
FROM authorization_result r
JOIN authorization_attempt a ON a.id = r.authorization_attempt_id
JOIN issuer i ON i.id = a.issuer_id
GROUP BY i.name
ORDER BY avg_latency;
```

## Running Tests

### All Tests
```bash
docker compose exec app pytest tests/test_authorization.py -v
```

### Specific Test
```bash
docker compose exec app pytest tests/test_authorization.py::test_authorization_creates_transaction -v
```

### With Coverage
```bash
docker compose exec app pytest tests/test_authorization.py --cov=src.authorization -v
```

## Viewing Logs

### Real-time Logs
```bash
# All services
docker compose logs -f

# App only
docker compose logs -f app

# Last 100 lines
docker compose logs --tail=100 app
```

### Structured Log Analysis

Logs are JSON-formatted. Filter them:

```bash
# View all authorization starts
docker compose logs app | grep "Authorization started"

# View all approvals
docker compose logs app | grep "\"approved\": true"

# View all declines
docker compose logs app | grep "\"approved\": false"
```

## Clearing Data

### Drop All Transactions
```bash
docker compose exec db psql -U postgres -d payment_sim -c "
  DELETE FROM payment_event;
  DELETE FROM authorization_result;
  DELETE FROM authorization_attempt;
  DELETE FROM transaction;
"
```

### Reset Everything
```bash
# Stop containers
docker compose down

# Remove volumes (destroys all data)
docker compose down -v

# Restart and re-migrate
docker compose up -d
docker compose exec app alembic upgrade head
```

## Seed Data Reference

### Issuers
| Code | Name | Country | Approval Rate |
|------|------|---------|---------------|
| CHASE_US | Chase Bank USA | US | 85% |
| BOA_US | Bank of America | US | 82% |
| WELLS_US | Wells Fargo | US | 75% |
| CITI_US | Citibank | US | 78% |
| CAPITAL_ONE_US | Capital One | US | 68% |
| BARCLAYS_UK | Barclays Bank UK | GB | 72% |
| HSBC_GB | HSBC UK | GB | 80% |

### Merchants
| Code | Name | MCC | Category |
|------|------|-----|----------|
| MERCHANT_001 | Global E-commerce Store | 5999 | Miscellaneous retail |
| MERCHANT_002 | Premium Fashion Boutique | 5651 | Clothing |
| MERCHANT_003 | Tech Gadgets Online | 5732 | Electronics |
| MERCHANT_004 | Grocery Supermarket | 5411 | Grocery |
| MERCHANT_005 | Restaurant Chain | 5812 | Restaurants |

### Networks
- Visa (BIN starts with 4)
- Mastercard (BIN starts with 5)
- American Express (BIN starts with 3)
- Discover (BIN starts with 6)

### Acquirers
- Stripe Payments (US)
- Adyen (NL)
- Worldpay (US)

## Troubleshooting

### Simulation Fails to Start
```bash
# Check database is running
docker compose ps

# Check migrations applied
docker compose exec app alembic current

# View app logs
docker compose logs app
```

### No Reference Data
```bash
# Seed data is created automatically on first simulation run
# If missing, restart and run again
docker compose restart app
docker compose exec app python -m src.simulation.cli 10
```

### Database Connection Errors
```bash
# Restart database
docker compose restart db

# Wait for healthy
docker compose ps

# Retry
```

### Tests Fail
```bash
# Ensure migrations are applied
docker compose exec app alembic upgrade head

# Run tests with verbose output
docker compose exec app pytest tests/test_authorization.py -vv
```

## Performance Tips

### Faster Simulations
- Use larger batches (1000+ at once)
- Database commits happen per transaction (not batched)
- Expect ~10-15 tx/sec

### Database Optimization
```sql
-- Add index if querying by created_at frequently
CREATE INDEX IF NOT EXISTS idx_transaction_created ON transaction(created_at DESC);

-- Analyze tables after large loads
ANALYZE transaction;
ANALYZE authorization_attempt;
ANALYZE authorization_result;
```

## Next Steps

After generating data:

1. **Explore approval rates** by issuer
2. **Identify soft decline patterns** (these are retriable)
3. **Measure baseline** approval rate
4. **Plan retry strategies** for Stage 3

Ready for Stage 3? The data is waiting! 🚀
