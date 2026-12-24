#!/usr/bin/env bash
# Offline 30-second conveyor demo. Nothing is rendered, posted, or spent.
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONDONTWRITEBYTECODE=1
PY="${PYTHON:-python3}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
step() { printf '\n=== %s\n' "$1"; }
expect_fail() {
  local label="$1"; shift
  local rc=0
  "$@" >"$TMP/out.txt" 2>&1 || rc=$?
  if [ "$rc" -eq 0 ]; then echo "UNEXPECTED PASS: $label"; cat "$TMP/out.txt"; exit 1; fi
  echo "fail-closed as expected: $label (exit $rc)"
  grep -E 'FAIL|REFUSED' "$TMP/out.txt" | head -3 || true
}

step "1. Dry-run every registered playbook"
"$PY" harness/run_playbook.py --all --dry-run | sed -n '/Conveyor summary/,$p'

step "2. Spend gate: without paid opt-in the film playbook stays on the local route"
"$PY" harness/run_playbook.py 01-creative-film --dry-run | grep -E 'local open-weight route|active spend ceiling'

step "3. Spend gate fails closed on a paid-cost override above the ceiling"
expect_fail "paid preview with --max-cost 0.10" "$PY" harness/run_playbook.py 01-creative-film --dry-run --allow-paid --max-cost 0.10
expect_fail "--allow-paid without --max-cost" "$PY" harness/run_playbook.py 01-creative-film --dry-run --allow-paid
TMPROOT="$TMP/paidroot"; mkdir -p "$TMPROOT"
cp -R 00-core harness playbooks "$TMPROOT/"
"$PY" - "$TMPROOT" <<'PYEOF'
import json, pathlib, sys
p = pathlib.Path(sys.argv[1]) / "playbooks/04-truth-gate-kit/manifest.json"
m = json.loads(p.read_text()); m["estimated_run_cost_usd"] = 5.0
p.write_text(json.dumps(m, indent=2))
PYEOF
expect_fail "engineering manifest with a 5.00 USD paid estimate" "$PY" "$TMPROOT/harness/run_playbook.py" 04-truth-gate-kit --dry-run
"$PY" "$TMPROOT/harness/run_playbook.py" 04-truth-gate-kit --dry-run --allow-paid --max-cost 5 | tail -1 | sed 's/^/  with --allow-paid --max-cost 5: /'

step "4. Mock-render preview writes a cached-latent preview receipt"
"$PY" harness/run_playbook.py 01-creative-film --mode preview --receipt-out "$TMP/preview.json" | sed -n '/\[preview\]/,/receipt/p' | head -3
"$PY" -c 'import json,sys; r=json.load(open(sys.argv[1])); s=r["shots"][0]; print("  receipt:", r["receipt_type"], "|", len(r["shots"]), "shots | first:", s["shot"], "steps", s["denoising_steps"], s["resolution"], "seed", s["seed"])' "$TMP/preview.json"

step "5. Commit without an approved preview fails closed"
expect_fail "commit with no receipt" "$PY" harness/run_playbook.py 01-creative-film --mode commit --dry-run
expect_fail "commit with an unapproved preview receipt" "$PY" harness/run_playbook.py 01-creative-film --mode commit --approved-preview "$TMP/preview.json" --dry-run

step "6. Approve two previewed shots, then commit them"
"$PY" harness/run_playbook.py 01-creative-film --approve-preview "$TMP/preview.json" --approved-shots SH-01,SH-03 --receipt-out "$TMP/approved.json"
"$PY" harness/run_playbook.py 01-creative-film --mode commit --approved-preview "$TMP/approved.json" --dry-run | sed -n '/\[commit\]/,$p'
expect_fail "commit of SH-05 with no approved preview" "$PY" harness/run_playbook.py 01-creative-film --mode commit --approved-preview "$TMP/approved.json" --shots SH-05 --dry-run

step "7. Scaffold a fresh playbook and run its QA gate"
"$PY" harness/scaffold_playbook.py 09-demo-playbook --title "Demo Playbook" --bot "Demo Bot" --output-root "$TMP/scaffold"
mkdir -p "$TMP/scaffold/harness" && cp harness/run_playbook.py "$TMP/scaffold/harness/"
"$PY" "$TMP/scaffold/playbooks/09-demo-playbook/qa_gate.py" "$TMP/scaffold/playbooks/09-demo-playbook/templates"
(cd "$TMP/scaffold" && "$PY" harness/run_playbook.py 09-demo-playbook --dry-run | tail -1)

step "8. Package every kit and verify deterministic receipts"
"$PY" release/package_kit.py --all --out "$TMP/kits" | grep -E 'receipt:|--all'
for r in "$TMP"/kits/*.receipt.json; do "$PY" release/package_kit.py --verify-receipt "$r" | tail -1 | sed "s|^|  $(basename "$r"): |"; done
cp "$TMP"/kits/02-token-budget-autopilot-kit.receipt.json "$TMP/first.json"
"$PY" release/package_kit.py 02-token-budget-autopilot --out "$TMP/kits" >/dev/null
cmp "$TMP/first.json" "$TMP"/kits/02-token-budget-autopilot-kit.receipt.json && echo "  receipt is deterministic across rebuilds"
echo 'tampered' >> "$TMP"/kits/02-token-budget-autopilot-kit/KIT_README.md
expect_fail "tampered kit file" "$PY" release/package_kit.py --verify-receipt "$TMP/kits/02-token-budget-autopilot-kit.receipt.json"

printf '\nDRY RUN COMPLETE: all conveyor checks behaved as expected.\n'
