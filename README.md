# Payment Authorization Simulator

Run the demo first to see the end-to-end behavior and results.

## Demo (Python 3.11)

Before running the demo, make sure PostgreSQL is running and the database is ready.
Set your database URL via an environment variable (use your own local username
and password if you have one).

```bash
# Example (update user/host/port/password for your machine)
export DATABASE_URL=postgresql+asyncpg://USER@localhost:5432/payment_sim

# Create the database (skip if it already exists)
createdb payment_sim

# Apply migrations
alembic upgrade head
```

```bash
python3 demo.py
```

The demo:
- Bootstraps the database and schema
- Seeds deterministic reference data
- Simulates authorization attempts and retries
- Learns issuer behavior profiles
- Compares baseline vs issuer-aware decisions
- Writes reports to `reports/`

### Example Output (What It Means)

You will see a summary like:

```
FINAL RESULTS SUMMARY

  BASELINE (Global Rules) vs TREATMENT (Issuer-Aware)

  Authorization Rate.......... 82.5% -> 84.3%    +1.8pp
  Retry Rate.................. 15.2% -> 12.1%    -3.1pp
  Wasted Retries..............  8.1% ->  4.2%    -3.9pp
  Avg Latency................. 245ms -> 238ms      -7ms
  Net Approvals...............    +0 -> +156     +156

  FINANCIAL IMPACT
  Additional Revenue..............................+£23,400
  Retry Cost Savings...............................+£3,100
  Net Benefit.....................................+£26,500
```

What this means:
- **Authorization rate** is the percent of transactions approved.
- **Retry rate** is how often a decline is retried.
- **Wasted retries** are retries that never recover to an approval.
- **Avg latency** is end-to-end simulated processing time.
- **Net approvals** is the additional approvals gained vs baseline.
- **Financial impact** translates those deltas to revenue/cost.

## Why This Simulator Is Different

This project is modeled from the real payment stack, not a toy abstraction. The
architecture focuses on issuer-specific behavior, delayed fraud feedback, and
decisioning tradeoffs that global rules usually miss. It replaces global
"one-size-fits-all" retry rules with **issuer-aware strategies** that adapt to
each issuer's unique behavioral patterns.

What the architecture captures (and why it matters):
- **Issuer behavior profiles**: Each issuer behaves differently. The simulator
  learns issuer approval, decline, retry, and latency patterns and uses them to
  make smarter retry decisions.
- **3DS decision point**: 3DS is modeled as a choice with measurable uplift and
  cost, not a binary checkbox. This lets you see when authentication helps and
  when it adds friction without gains.
- **Routing realism**: Acquirer routing is part of the flow, so retries can
  change outcomes based on path, not just response codes.
- **Delayed fraud labels**: Chargebacks arrive weeks later, so the simulator
  reflects how real fraud labels lag behind authorization time.
- **Event-level auditability**: Every attempt and outcome is recorded, making it
  possible to replay, analyze, and explain decision behavior.

Together, this makes the results far closer to how real authorization systems
behave, and the gains are grounded in realistic constraints.

**Documentation**: Full technical docs from my simulation run are in `reports/`

## How Simulations Run

The simulator models the real payment flow:

```
Merchant -> Acquirer -> Card Network -> Issuer
```

Each authorization attempt results in an approval or decline with a realistic
ISO 8583 response code. Declines are classified as soft or hard, which drives
retry decisions.

Key behaviors it simulates:
- **Issuer behavior differences** (conservative vs permissive banks)
- **Retry logic** (baseline global rules vs issuer-aware decisions)
- **3DS effects** (authentication can improve approval odds)
- **Routing** (acquirer selection impacts outcomes)
- **Chargebacks** (delayed fraud labels 2-12 weeks after approval)

The issuer-aware strategy is learned from historical outcomes. That means the
retry rules are based on observed issuer patterns, not static global rules.

## CLI Usage

### Simulation CLI for 100 simulations

```bash
python -m src.simulation.cli 100
```

Options:
- `python -m src.simulation.cli 100 --quiet` for summary-only output
- `python -m src.simulation.cli 100 --declines` to print decline details

### Issuer Learning CLI

```bash
python -m learning.cli --help
```

## Requirements

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Reports

Demo outputs are written to `reports/` and include an executive summary and
incident-style analyses.

## Project Layout

- `demo.py` demo entry point
- `src/authorization/` authorization pipeline and issuer engine
- `src/simulation/` simulation runner + CLI
- `decisions/` retry, routing, and 3DS decision logic
- `learning/` issuer profile learning and segmentation
- `db/` models and migrations
- `evaluation/` metrics and reporting
- `reports/` demo artifacts
- `docs/SCHEMA.md` database schema details
