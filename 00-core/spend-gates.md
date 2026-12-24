# Spend Gates (Core, Layer 1)

## Rules
1. **Dry-run first.** Before any paid API call, run the router in dry-run mode and show the per-shot routing and estimated total. `harness/run_playbook.py` is dry-run by default.
2. **Test small.** Paid pilots are capped at the manifest `test_small_cap` (4 takes for film). Larger batches need the pilot reviewed and `--all --confirm-spend`.
3. **Explicit approval thresholds.**
   | Estimated spend | Gate |
   | --- | --- |
   | $0 (built-in tools, local, dry-run) | run freely |
   | up to $5 pilot within cap | show estimate; proceed only after the human OKs the pilot |
   | above $5, or any full batch | explicit human approval of the estimate for that run, plus `--confirm-spend` |
   | above the manifest `cost_ceiling_usd` | refuse; revise the plan or raise the ceiling with the human |
4. **Vault-only secrets.** API keys (`FAL_KEY`, `LTX_API_KEY`, etc.) live in the Vault and reach commands only as environment variables. Never print, echo, log, write to files, or package them. Report only whether a key is present.
5. **Estimates are estimates.** Label list-price estimates as such; the provider invoice is authoritative.
6. **No silent retries of paid calls.** A failed paid call is reported, not re-fired in a loop.

## 7. Zero-cost default (conveyor-belt rule)
The harness default cost ceiling is **$0.00 per run** (`default_max_cost_usd = 0.0`). Every playbook is expected to run
locally with open-weight models (ComfyUI LTX-2.5 / Wan 2.2 for creative film) or standard-library Python
(engineering and verification playbooks), so community builders pay nothing per run by default.

1. **Local is the default route.** Media playbooks are costed on their local open-weight route unless paid cloud
   routing is explicitly opted into. The paid cloud list-price estimate is still shown for comparison, labelled as an estimate.
2. **Paid cloud is opt-in.** Paid routing requires both `--allow-paid` and `--max-cost <USD>` on the same command.
   `--allow-paid` without `--max-cost`, or `--max-cost` without `--allow-paid`, is refused.
3. **Fail closed.** If the estimated run cost exceeds the active ceiling, `harness/run_playbook.py` exits `1`
   before any stage runs and before any QA gate or renderer is invoked. Dry-run mode is checked the same way.
4. **The manifest ceiling still applies.** With paid opt-in, the active ceiling is the lower of `--max-cost` and the
   manifest `cost_ceiling_usd`.
5. **Preview before commit.** Media playbooks preview first (see `mock-render-spec.md`); full-resolution commit
   renders need an approved preview receipt and must pass this spend gate.
