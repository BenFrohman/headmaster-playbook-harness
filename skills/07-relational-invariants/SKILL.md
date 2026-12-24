---
name: 07-relational-invariants
description: Use when running Relational Invariants Playbook (GBS Playbook 08, Sven) through the Headmaster harness with the shared core invariants, the $0.00 default spend gate, and an independent QA gate.
---

# 07-relational-invariants - Relational Invariants Playbook (GBS Playbook 08)

Specialist bot: Sven. Upstream repo: [BenFrohman/relational-invariants-playbook](https://github.com/BenFrohman/relational-invariants-playbook) (public, MIT).
Inherits `../../00-core/` (relational invariants, stage locks, spend gates, mock-render spec).
Contract: `manifest.json`. Check: `qa_gate.py`. Default run cost: $0.00 (local, standard-library Python).

Operational human-agent relational invariants and recursive self-reflection, checked by a deterministic invariant gate.

Upstream status: 120/120 tests passing (upstream README).

## Stages (lock each before proceeding)
1. **Record the turn and claims**. **Lock.**
2. **Check honesty and evidence**. **Lock.**
3. **Check decision gates**. **Lock.**
4. **Run the invariant gate**. **Lock.**
5. **Deliver the receipt**. **Lock.**

## Non-negotiable rules
- Never skip or unlock stages early.
- Never fabricate results, test counts, or receipts; report exactly what ran.
- Stay at $0.00 per run unless the human opts in to paid routing with `--allow-paid --max-cost <USD>`.
- Never post, publish, send, or delete outside the box without explicit approval for that action.

## Commands
```bash
python3 harness/run_playbook.py 07-relational-invariants --dry-run
python3 playbooks/07-relational-invariants/qa_gate.py playbooks/07-relational-invariants/templates --json
python3 release/package_kit.py 07-relational-invariants --dry-run
# Upstream CLI (clone the repo above first):
#   python3 scripts/invariant_gate.py --help
```
