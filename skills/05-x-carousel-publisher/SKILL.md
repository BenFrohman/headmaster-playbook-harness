---
name: 05-x-carousel-publisher
description: Use when running X Carousel & Reply-Chain Publisher (GBS Playbook 04, Sven) through the Headmaster harness with the shared core invariants, the $0.00 default spend gate, and an independent QA gate.
---

# 05-x-carousel-publisher - X Carousel & Reply-Chain Publisher (GBS Playbook 04)

Specialist bot: Sven. Upstream repo: [BenFrohman/x-carousel-publisher](https://github.com/BenFrohman/x-carousel-publisher) (public, MIT).
Inherits `../../00-core/` (relational invariants, stage locks, spend gates, mock-render spec).
Contract: `manifest.json`. Check: `qa_gate.py`. Default run cost: $0.00 (local, standard-library Python).

One-command 4-card native carousel plus link-in-reply drop, with lint and a phone approval queue. Posting happens only after the human approves.

Upstream status: 31/31 tests passing (upstream README).

## Stages (lock each before proceeding)
1. **Draft the main post and reply**. **Lock.**
2. **Lint text and cards**. **Lock.**
3. **Export the approval bundle**. **Lock.**
4. **Human reviews and approves**. **Lock.**
5. **Receipt of the approved post**. **Lock.**

## Non-negotiable rules
- Never skip or unlock stages early.
- Never fabricate results, test counts, or receipts; report exactly what ran.
- Stay at $0.00 per run unless the human opts in to paid routing with `--allow-paid --max-cost <USD>`.
- Never post, publish, send, or delete outside the box without explicit approval for that action.

## Commands
```bash
python3 harness/run_playbook.py 05-x-carousel-publisher --dry-run
python3 playbooks/05-x-carousel-publisher/qa_gate.py playbooks/05-x-carousel-publisher/templates --json
python3 release/package_kit.py 05-x-carousel-publisher --dry-run
# Upstream CLI (clone the repo above first):
#   python3 scripts/x_drop.py --help
```
