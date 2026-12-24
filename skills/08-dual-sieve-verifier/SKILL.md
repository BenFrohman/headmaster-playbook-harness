---
name: 08-dual-sieve-verifier
description: Use when running Dual-Sieve Verifier (GBS Playbook 09, Dual-Sieve Verifier) through the Headmaster harness with the shared core invariants, the $0.00 default spend gate, and an independent QA gate.
---

# 08-dual-sieve-verifier - Dual-Sieve Verifier (GBS Playbook 09)

Specialist bot: Dual-Sieve Verifier. Upstream repo: [BenFrohman/dual-sieve-verifier](https://github.com/BenFrohman/dual-sieve-verifier) (public, MIT).
Inherits `../../00-core/` (relational invariants, stage locks, spend gates, mock-render spec).
Contract: `manifest.json`. Check: `qa_gate.py`. Default run cost: $0.00 (local, standard-library Python).

Classify a candidate claim or class as verified, falsified, or still open with Sieve A constructive witnesses, Sieve B obstruction checks on the irreducible remainder, and a formal-status gate.

Upstream status: 99/99 tests passing (upstream README).

## Honesty lock
- HodgeDualSieve.lean is a placeholder skeleton (ResidualClass := Unit, True placeholders) with no Semantics.lean lock: formal status SCAFFOLD_ONLY. The gate never emits VERIFIED_FORMAL for cases that cite it.
- A Sieve A witness alone is reported as a witness, never as a formal proof.

## Stages (lock each before proceeding)
1. **Write the candidate case manifest**. **Lock.**
2. **Sieve A: constructive witness checks**. **Lock.**
3. **Sieve B: obstruction checks on the remainder**. **Lock.**
4. **Formal-status gate**. **Lock.**
5. **Classify and emit the SHA-256 receipt**. **Lock.**

## Non-negotiable rules
- Never skip or unlock stages early.
- Never fabricate results, test counts, or receipts; report exactly what ran.
- Stay at $0.00 per run unless the human opts in to paid routing with `--allow-paid --max-cost <USD>`.
- Never post, publish, send, or delete outside the box without explicit approval for that action.

## Commands
```bash
python3 harness/run_playbook.py 08-dual-sieve-verifier --dry-run
python3 playbooks/08-dual-sieve-verifier/qa_gate.py playbooks/08-dual-sieve-verifier/templates --json
python3 release/package_kit.py 08-dual-sieve-verifier --dry-run
# Upstream CLI (clone the repo above first):
#   python3 scripts/dual_sieve_gate.py --help
```
