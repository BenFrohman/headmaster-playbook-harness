---
name: 02-token-budget-autopilot
description: Use when running Token-Budget Autopilot (GBS Playbook 01, Sven) through the Headmaster harness with the shared core invariants, the $0.00 default spend gate, and an independent QA gate.
---

# 02-token-budget-autopilot - Token-Budget Autopilot (GBS Playbook 01)

Specialist bot: Sven. Upstream repo: [BenFrohman/token-budget-autopilot](https://github.com/BenFrohman/token-budget-autopilot) (public, MIT).
Inherits `../../00-core/` (relational invariants, stage locks, spend gates, mock-render spec).
Contract: `manifest.json`. Check: `qa_gate.py`. Default run cost: $0.00 (local, standard-library Python).

Drop-in Grok Bot skill plus the tg-budget wrapper around token-gatekeeper that tracks and compacts token spend.

Upstream status: 28/28 tests passing (upstream README).

## Stages (lock each before proceeding)
1. **Measure current token usage**. **Lock.**
2. **Set the budget and compaction policy**. **Lock.**
3. **Run a small pilot through tg-budget**. **Lock.**
4. **Check the budget report**. **Lock.**
5. **Deliver the report**. **Lock.**

## Non-negotiable rules
- Never skip or unlock stages early.
- Never fabricate results, test counts, or receipts; report exactly what ran.
- Stay at $0.00 per run unless the human opts in to paid routing with `--allow-paid --max-cost <USD>`.
- Never post, publish, send, or delete outside the box without explicit approval for that action.

## Commands
```bash
python3 harness/run_playbook.py 02-token-budget-autopilot --dry-run
python3 playbooks/02-token-budget-autopilot/qa_gate.py playbooks/02-token-budget-autopilot/templates --json
python3 release/package_kit.py 02-token-budget-autopilot --dry-run
# Upstream CLI (clone the repo above first):
#   python3 tg-budget --help
```
