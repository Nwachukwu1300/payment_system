# Manual Testing Guide

This guide focuses on validating the CLI simulation flow and outputs.

## Prerequisites

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Ensure PostgreSQL is available and `DATABASE_URL` is set in `.env` or your shell.

## 1) Run the Demo

```bash
python3 demo.py
```

Verify:
- The demo completes without errors
- Reports are written to `reports/`
- The final summary prints baseline vs issuer-aware metrics

## 2) Run the Simulation CLI

```bash
python -m src.simulation.cli 100
```

Verify:
- Output includes totals, approvals, declines, and approval rate

### Quiet Mode

```bash
python -m src.simulation.cli 100 --quiet
```

Verify:
- Output is a compact summary

### Decline Details

```bash
python -m src.simulation.cli 100 --declines
```

Verify:
- Declines are grouped into soft vs hard
- Decline response codes and reasons are printed

## 3) Issuer Learning CLI

```bash
python -m learning.cli --help
```

Verify:
- Help output shows available commands and options

## 4) Validate Reports

After a demo run, open the report files:
- `reports/executive_summary.md`
- `reports/incident_auth_rate_drop.md`
- `reports/incident_issuer_optimization_win.md`

Verify:
- Metrics and comparisons match the demo output
- Issuer-aware strategy shows improved outcomes vs baseline
