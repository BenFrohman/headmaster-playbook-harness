---
name: 03-prototype-to-shipped-repo
description: Use when running Prototype to Shipped Repo (GBS Playbook 02, Sven) through the Headmaster harness with the shared core invariants, the $0.00 default spend gate, and an independent QA gate.
---

# 03-prototype-to-shipped-repo - Prototype to Shipped Repo (GBS Playbook 02)

Specialist bot: Sven. Upstream repo: [BenFrohman/prototype-to-shipped-repo](https://github.com/BenFrohman/prototype-to-shipped-repo) (public, MIT).
Inherits `../../00-core/` (relational invariants, stage locks, spend gates, mock-render spec).
Contract: `manifest.json`. Check: `qa_gate.py`. Default run cost: $0.00 (local, standard-library Python).

Turn any local folder into a secret-scanned, CI-green, MIT-licensed GitHub release in one repeatable pass.

Upstream status: 20/20 tests passing (upstream README).

## Stages (lock each before proceeding)
1. **Inventory the prototype folder**. **Lock.**
2. **Add license, README, tests and CI**. **Lock.**
3. **Run the pre-ship audit**. **Lock.**
4. **Fix findings and re-run**. **Lock.**
5. **Hand off for the human's publish decision**. **Lock.**

## Non-negotiable rules
- Never skip or unlock stages early.
- Never fabricate results, test counts, or receipts; report exactly what ran.
- Stay at $0.00 per run unless the human opts in to paid routing with `--allow-paid --max-cost <USD>`.
- Never post, publish, send, or delete outside the box without explicit approval for that action.

## Commands
```bash
python3 harness/run_playbook.py 03-prototype-to-shipped-repo --dry-run
python3 playbooks/03-prototype-to-shipped-repo/qa_gate.py playbooks/03-prototype-to-shipped-repo/templates --json
python3 release/package_kit.py 03-prototype-to-shipped-repo --dry-run
# Upstream CLI (clone the repo above first):
#   python3 scripts/preship_audit.py --help
```
