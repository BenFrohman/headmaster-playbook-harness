---
name: 04-truth-gate-kit
description: Use when running Executable Truth-Gate Verification Kit (GBS Playbook 03, Sven) through the Headmaster harness with the shared core invariants, the $0.00 default spend gate, and an independent QA gate.
---

# 04-truth-gate-kit - Executable Truth-Gate Verification Kit (GBS Playbook 03)

Specialist bot: Sven. Upstream repo: [BenFrohman/truth-gate-kit](https://github.com/BenFrohman/truth-gate-kit) (public, MIT).
Inherits `../../00-core/` (relational invariants, stage locks, spend gates, mock-render spec).
Contract: `manifest.json`. Check: `qa_gate.py`. Default run cost: $0.00 (local, standard-library Python).

Force every README, benchmark and write-up to match live build and test proof before it ships; writes a SHA-256 stamped receipt and fails closed on drift.

Upstream status: 25/25 tests passing (upstream README).

## Stages (lock each before proceeding)
1. **Write the gate manifest**. **Lock.**
2. **Run every declared check**. **Lock.**
3. **Compare executed values with the docs**. **Lock.**
4. **Verify the receipt**. **Lock.**
5. **Deliver pass/fail**. **Lock.**

## Non-negotiable rules
- Never skip or unlock stages early.
- Never fabricate results, test counts, or receipts; report exactly what ran.
- Stay at $0.00 per run unless the human opts in to paid routing with `--allow-paid --max-cost <USD>`.
- Never post, publish, send, or delete outside the box without explicit approval for that action.

## Commands
```bash
python3 harness/run_playbook.py 04-truth-gate-kit --dry-run
python3 playbooks/04-truth-gate-kit/qa_gate.py playbooks/04-truth-gate-kit/templates --json
python3 release/package_kit.py 04-truth-gate-kit --dry-run
# Upstream CLI (clone the repo above first):
#   python3 scripts/truth_gate.py --help
```
