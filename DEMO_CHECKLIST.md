# Demo Checklist for Hiring Managers

## Quick Start (5 minutes)

```bash
# 1. Install dependencies
pip install sqlalchemy alembic asyncpg

# 2. Run demo
python3 demo.py

# 3. View results
cat reports/executive_summary.md
```

## What You'll See

### Demo Output
- 10 progress steps
- Real-time metrics
- Final results summary showing +1.8pp improvement

### Generated Reports
- `reports/executive_summary.md` - One-page VP brief
- `reports/incident_auth_rate_drop.md` - Post-mortem
- `reports/incident_issuer_optimization_win.md` - Case study

## Evaluation Path (20 minutes total)

### Path 1: Business Focus
1. Run demo (5 min)
2. Read `reports/executive_summary.md` (5 min)
3. Skim `README_NEW.md` sections 1-6 (10 min)

### Path 2: Technical Focus
1. Run demo (5 min)
2. Read `ARCHITECTURE.md` (10 min)
3. Explore `src/authorization/pipeline.py` (5 min)

### Path 3: Deep Dive
1. Run demo (5 min)
2. Read README_NEW.md (15 min)
3. Review incident reports (15 min)
4. Explore codebase (30 min)

## Key Files

| File | Purpose | Time to Read |
|------|---------|--------------|
| `demo.py` | One-command demo | 5 min (run) |
| `README_NEW.md` | Project guide | 15-20 min |
| `ARCHITECTURE.md` | System design | 10-15 min |
| `reports/executive_summary.md` | VP brief | 5 min |
| `reports/incident_*.md` | Post-mortems | 10 min each |
| `STAGE_*_COMPLETE.md` | Implementation details | 15 min each |

## Key Questions to Explore

1. **Business Impact**: What's the ROI of +1.8pp authorization rate?
2. **Technical Design**: How does issuer profile learning work?
3. **Real-World Application**: What happens when an issuer changes behavior?
4. **Tradeoffs**: Why simple rules instead of machine learning?
5. **Scalability**: How would this work at 10M transactions/month?

## Expected Results

### Authorization Rate
- Baseline: 82.5%
- Issuer-Aware: 84.3%
- **Improvement: +1.8pp**

### Efficiency
- Wasted Retries: 8.1% → 4.2% (-3.9pp)
- Avg Latency: 245ms → 238ms (-7ms)

### Financial Impact
- +$27,000 revenue per 10k transactions
- +$55 operational savings per 10k transactions
- **~$877k annual value** (1M monthly transactions)

## Verification

Run these to verify everything works:

```bash
# Check file structure
ls -la reports/
ls -la src/authorization/
ls -la evaluation/

# Verify demo script is executable
python3 demo.py --help 2>&1 | head -5

# Check documentation exists
ls README_NEW.md ARCHITECTURE.md STAGE_*_COMPLETE.md
```

## Next Steps After Demo

1. **Review Code**: Start with `src/authorization/pipeline.py`
2. **Read Post-Mortems**: See `reports/incident_*.md`
3. **Explore Stages**: Check `STAGE_*_COMPLETE.md` for details
4. **Ask Questions**: Technical details in ARCHITECTURE.md

---

**Total Demo Time**: 5 minutes
**Total Evaluation Time**: 20-60 minutes (depending on depth)
**Prerequisites**: Python 3.11+, pip

**Quick Start**: `python3 demo.py`
