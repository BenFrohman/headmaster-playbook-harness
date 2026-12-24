---
name: 06-x-draft-queue
description: Use when running Daily X Draft Queue (GBS Playbook 07, Sven) through the Headmaster harness with the shared core invariants, the $0.00 default spend gate, and an independent QA gate.
---

# 06-x-draft-queue - Daily X Draft Queue (GBS Playbook 07)

Specialist bot: Sven. Upstream repo: [BenFrohman/x-draft-queue](https://github.com/BenFrohman/x-draft-queue) (public, MIT).
Inherits `../../00-core/` (relational invariants, stage locks, spend gates, mock-render spec).
Contract: `manifest.json`. Check: `qa_gate.py`. Default run cost: $0.00 (local, standard-library Python).

Daily research-and-draft routine for X: ranks public posts on your topics, lints each draft for voice and guardrails, and hands passing drafts to the approval pop-up.

Upstream status: 45/45 tests passing (upstream README).

## Stages (lock each before proceeding)
1. **Collect public posts on your topics**. **Lock.**
2. **Rank candidates**. **Lock.**
3. **Draft posts**. **Lock.**
4. **Lint drafts**. **Lock.**
5. **Hand passing drafts to the approval queue**. **Lock.**

## Non-negotiable rules
- Never skip or unlock stages early.
- Never fabricate results, test counts, or receipts; report exactly what ran.
- Stay at $0.00 per run unless the human opts in to paid routing with `--allow-paid --max-cost <USD>`.
- Never post, publish, send, or delete outside the box without explicit approval for that action.

## Commands
```bash
python3 harness/run_playbook.py 06-x-draft-queue --dry-run
python3 playbooks/06-x-draft-queue/qa_gate.py playbooks/06-x-draft-queue/templates --json
python3 release/package_kit.py 06-x-draft-queue --dry-run
# Upstream CLI (clone the repo above first):
#   python3 scripts/x_draft_queue.py --help
```
