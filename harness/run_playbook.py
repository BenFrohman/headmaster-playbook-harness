#!/usr/bin/env python3
"""agenTi Headmaster harness: run any playbook through the shared core.

Loads 00-core/ + playbooks/<slug>/manifest.json, validates the core invariants and the
manifest contract, runs the playbook's QA gate on a project, prints model routing and a
dry-run cost estimate, and enforces dry-run by default.

Conveyor-belt rules (00-core/spend-gates.md, 00-core/mock-render-spec.md):
  * $0.00 default cost ceiling. Paid cloud routing needs --allow-paid --max-cost <USD>.
    An estimate above the active ceiling exits 1 before any stage runs.
  * Media playbooks default to --mode preview (proxy mock render + preview receipt).
    --mode commit needs an approved preview receipt (--approved-preview) and fails closed.

Usage:
  python3 harness/run_playbook.py <slug> --project <dir> [--dry-run]
  python3 harness/run_playbook.py <slug> --project <dir> --execute --shots SH-01,SH-05 [--confirm-spend]
  python3 harness/run_playbook.py --all --dry-run
  python3 harness/run_playbook.py <slug> --mode preview [--receipt-out PATH]
  python3 harness/run_playbook.py <slug> --approve-preview <receipt.json> --approved-shots SH-01,SH-05 [--receipt-out PATH]
  python3 harness/run_playbook.py <slug> --mode commit --approved-preview <approved.json> [--dry-run]
  python3 harness/run_playbook.py --list

Exit codes: 0 ok, 1 validation, QA, spend-gate or commit-gate failure (fail closed),
2 refused by an execute gate, 3 bad input.
Standard library only. Never prints secret values; reports only whether a key is present.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORE = ROOT / "00-core"
PLAYBOOKS = ROOT / "playbooks"
RECEIPTS = ROOT / "release" / "receipts"

DEFAULT_MAX_COST_USD = 0.0
PREVIEW_STEPS = 8
FULL_STEPS = 40
PREVIEW_RESOLUTIONS = {"512x288": (512, 288), "640x360": (640, 360)}
FULL_PIXELS = {"720p": 1280 * 720, "1080p": 1920 * 1080}
LOCAL_PROVIDERS = {"comfyui-local", "local", "built-in", "stdlib"}

CORE_REQUIREMENTS = {
    "relational-invariants.md": ["sycophan", "herd", "attention", "spend", "fabricat"],
    "stage-locks.md": ["never skip", "reference", "never feed", "test small"],
    "spend-gates.md": ["dry-run", "approval", "vault"],
    "mock-render-spec.md": ["preview", "commit", "latent_cache_key"],
}
MANIFEST_REQUIRED = ["slug", "name", "inherits", "stages", "routing", "test_small_cap", "cost_ceiling_usd", "qa_gate"]


class InputError(Exception):
    pass


def label_of(sid: str) -> str:
    tail = sid.rsplit("sh", 1)[-1]
    return "SH-" + tail if tail.isdigit() else sid


def registered() -> list[str]:
    if not PLAYBOOKS.is_dir():
        return []
    return sorted(p.name for p in PLAYBOOKS.iterdir() if (p / "manifest.json").is_file())


def load_manifest(slug: str) -> dict:
    return json.loads((PLAYBOOKS / slug / "manifest.json").read_text())


def kind_of(m: dict) -> str:
    if m.get("kind"):
        return str(m["kind"])
    return "media" if "shot_routes" in (m.get("routing") or {}) else "engineering"


def check_core() -> tuple[bool, list[str]]:
    lines = []
    ok = True
    for fname, needles in CORE_REQUIREMENTS.items():
        p = CORE / fname
        if not p.is_file():
            lines.append(f"  FAIL 00-core/{fname} missing")
            ok = False
            continue
        text = p.read_text(encoding="utf-8").lower()
        missing = [n for n in needles if n not in text]
        if missing:
            lines.append(f"  FAIL 00-core/{fname} lacks required invariants: {', '.join(missing)}")
            ok = False
        else:
            lines.append(f"  PASS 00-core/{fname}")
    return ok, lines


def check_manifest(slug: str) -> tuple[dict | None, bool, list[str]]:
    pb = PLAYBOOKS / slug
    lines: list[str] = []
    mp = pb / "manifest.json"
    if not mp.is_file():
        return None, False, [f"  FAIL playbooks/{slug}/manifest.json missing"]
    try:
        m = json.loads(mp.read_text())
    except json.JSONDecodeError as e:
        return None, False, [f"  FAIL manifest.json invalid JSON: {e}"]
    ok = True
    missing = [k for k in MANIFEST_REQUIRED if k not in m]
    if missing:
        ok = False
        lines.append(f"  FAIL manifest missing keys: {', '.join(missing)}")
    if m.get("slug") != slug:
        ok = False
        lines.append(f"  FAIL manifest slug '{m.get('slug')}' != folder '{slug}'")
    declared = [m.get("skill", "SKILL.md"), m.get("qa_gate", "qa_gate.py"), *m.get("inherits", []), *m.get("templates", [])]
    for rel in declared:
        target = (ROOT / rel) if str(rel).startswith("00-core/") else (pb / rel)
        if not target.exists():
            ok = False
            lines.append(f"  FAIL declared file missing: {rel}")
    stages = m.get("stages", [])
    if [s.get("n") for s in stages] != list(range(1, len(stages) + 1)):
        ok = False
        lines.append("  FAIL stages are not numbered consecutively from 1")
    cap = m.get("test_small_cap")
    if not isinstance(cap, int) or not 1 <= cap <= 6:
        ok = False
        lines.append(f"  FAIL test_small_cap must be an integer 1..6 (got {cap!r})")
    ceiling = m.get("cost_ceiling_usd")
    if not isinstance(ceiling, (int, float)) or ceiling < 0:
        ok = False
        lines.append(f"  FAIL cost_ceiling_usd must be a non-negative number (got {ceiling!r})")
    models = (m.get("routing") or {}).get("models") or {}
    if not models:
        ok = False
        lines.append("  FAIL routing.models is empty")
    for model in ((m.get("routing") or {}).get("shot_routes") or {}):
        if model not in models:
            ok = False
            lines.append(f"  FAIL shot_routes names unknown model {model}")
    if (m.get("routing") or {}).get("default_model") not in models:
        ok = False
        lines.append("  FAIL routing.default_model is not in routing.models")
    cost = m.get("estimated_run_cost_usd", 0.0)
    if not isinstance(cost, (int, float)) or cost < 0:
        ok = False
        lines.append(f"  FAIL estimated_run_cost_usd must be a non-negative number (got {cost!r})")
    if ok:
        lines.append(f"  PASS manifest contract ({len(stages)} stages, {len(models)} models, "
                     f"test-small cap {cap}, ceiling ${ceiling:.2f})")
        lines.append(f"  PASS declared files present: SKILL.md, {m.get('qa_gate')}, {len(m.get('templates', []))} templates")
    return m, ok, lines


def price_for(spec: dict, res: str) -> float:
    p = spec.get("usd_per_second", 0.0)
    if isinstance(p, dict):
        return float(p.get(res, next(iter(p.values()))))
    return float(p)


def project_for(a, slug: str, m: dict) -> Path:
    pb = PLAYBOOKS / slug
    if a.project:
        return Path(a.project).resolve()
    return (pb / m.get("inputs", {}).get("example_project", "templates/example_project")).resolve()


def project_label(project: Path, slug: str, m: dict) -> str:
    default = (PLAYBOOKS / slug / m.get("inputs", {}).get("example_project", "templates/example_project")).resolve()
    if project == default:
        return "templates/example_project"
    return "custom:" + project.name


def route_shots(m: dict, project: Path, res: str, force: str | None) -> list[dict]:
    routing = m["routing"]
    shots_name = m.get("inputs", {}).get("project_layout", {}).get("shots", "shots.json")
    shots_file = project / shots_name
    shots = json.loads(shots_file.read_text()).get("shots", []) if shots_file.is_file() else []
    by_label: dict[str, str] = {}
    for model, labels in routing.get("shot_routes", {}).items():
        for lb in labels:
            by_label[lb] = model
    rows = []
    for s in shots:
        sid = str(s["id"])
        lb = label_of(sid)
        model = force or by_label.get(lb, routing["default_model"])
        spec = routing["models"][model]
        secs = float(spec.get("seconds", 5))
        rate = price_for(spec, res)
        still = next((project / f"{sid}{e}" for e in (".png", ".jpg") if (project / f"{sid}{e}").is_file()), None)
        rows.append({"shot": lb, "id": sid, "still": still.name if still else None, "model": model,
                     "provider": spec.get("provider"), "seconds": secs, "resolution": res,
                     "est_cost_usd": round(rate * secs, 3), "use": spec.get("use", "")})
    return rows


def print_routing(rows: list[dict], res: str) -> float:
    print(f"\nRouting & dry-run cost estimate ({res}, list prices, estimate only)")
    print(f"  {'shot':6} {'still':13} {'model':22} {'provider':14} {'sec':>3} {'est $':>7}  use")
    total = 0.0
    counts: dict[str, int] = {}
    for r in rows:
        total += r["est_cost_usd"]
        counts[r["model"]] = counts.get(r["model"], 0) + 1
        print(f"  {r['shot']:6} {(r['still'] or 'MISSING'):13} {r['model']:22} {str(r['provider']):14} "
              f"{r['seconds']:>3.0f} {r['est_cost_usd']:>7.2f}  {r['use']}")
    mix = ", ".join(f"{k} x{v}" for k, v in sorted(counts.items()))
    print(f"  {len(rows)} shot(s): {mix} | estimated total ${total:.2f} at {res}")
    return round(total, 2)


def local_model_for(m: dict, a) -> str | None:
    routing = m["routing"]
    if a.local_model:
        return a.local_model
    if m.get("local_model"):
        return m["local_model"]
    default = routing["models"].get(routing["default_model"], {})
    if default.get("provider") in LOCAL_PROVIDERS and price_for(default, "1080p") == 0:
        return routing["default_model"]
    for name, spec in routing["models"].items():
        if spec.get("provider") == "comfyui-local" and price_for(spec, "1080p") == 0:
            return name
    for name, spec in routing["models"].items():
        if spec.get("provider") in LOCAL_PROVIDERS and price_for(spec, "1080p") == 0:
            return name
    return None


# ---------------------------------------------------------------- spend gate
def spend_gate(a) -> tuple[bool, float, str]:
    """Return (paid_allowed, active_ceiling, message). Raises InputError on bad numbers."""
    if a.max_cost is not None and a.max_cost < 0:
        raise InputError("--max-cost must be >= 0")
    if a.allow_paid and a.max_cost is None:
        return False, DEFAULT_MAX_COST_USD, "--allow-paid requires --max-cost <USD>"
    if a.max_cost is not None and not a.allow_paid:
        return False, DEFAULT_MAX_COST_USD, "--max-cost requires the explicit paid opt-in --allow-paid"
    if a.allow_paid:
        return True, float(a.max_cost), f"paid cloud opted in, ceiling ${float(a.max_cost):.2f}"
    return False, DEFAULT_MAX_COST_USD, "local/open-weight default, ceiling $0.00"


def preflight_cost(slug: str, a, paid: bool) -> float:
    """Estimated run cost computed from the manifest before any stage runs."""
    m = load_manifest(slug)
    if kind_of(m) != "media":
        return float(m.get("estimated_run_cost_usd", 0.0))
    project = project_for(a, slug, m)
    res = a.resolution or m["routing"].get("resolution", "1080p")
    if a.model and a.model not in m["routing"]["models"]:
        raise InputError(f"unknown model {a.model}")
    lm = None if paid else local_model_for(m, a)
    force = a.model if paid else lm
    rows = route_shots(m, project, res, force) if project.is_dir() else []
    total = round(sum(r["est_cost_usd"] for r in rows), 2)
    if paid and (a.mode or "preview") == "preview":
        return round(total * preview_fraction(a, res), 2)
    return total


# ---------------------------------------------------------------- receipts
def canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def seal(receipt: dict) -> dict:
    body = {k: v for k, v in receipt.items() if k != "receipt_sha256"}
    receipt["receipt_sha256"] = hashlib.sha256(canonical(body)).hexdigest()
    return receipt


def receipt_ok(receipt) -> bool:
    if not isinstance(receipt, dict) or "receipt_sha256" not in receipt:
        return False
    body = {k: v for k, v in receipt.items() if k != "receipt_sha256"}
    return hashlib.sha256(canonical(body)).hexdigest() == receipt["receipt_sha256"]


def read_receipt(path: str) -> dict:
    p = Path(path)
    if not p.is_file():
        raise InputError(f"receipt not found: {p.name}")
    try:
        return json.loads(p.read_text())
    except json.JSONDecodeError as e:
        raise InputError(f"receipt is not valid JSON: {e}")


def parse_shots(text: str | None) -> list[str]:
    if not text:
        return []
    return sorted({x.strip().upper().replace("V2_", "") for x in text.split(",") if x.strip()})


def sha256_file(p: Path) -> str | None:
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None


def preview_fraction(a, res: str) -> float:
    w, h = PREVIEW_RESOLUTIONS[a.preview_resolution]
    return (a.preview_steps / FULL_STEPS) * (w * h) / FULL_PIXELS[res]


def run_preview(a, slug: str, m: dict, project: Path, paid: bool, rows_paid: list[dict]) -> tuple[dict, Path]:
    res = a.resolution or m["routing"].get("resolution", "1080p")
    lm = local_model_for(m, a)
    local_rows = route_shots(m, project, res, lm) if (not paid and lm) else rows_paid
    frac = preview_fraction(a, res)
    shots = []
    for pr, lr in zip(rows_paid, local_rows):
        row = pr if paid else lr
        still = next((project / f"{pr['id']}{e}" for e in (".png", ".jpg") if (project / f"{pr['id']}{e}").is_file()), None)
        seed = int(hashlib.sha256(f"{slug}|{pr['id']}|{m.get('version', '')}".encode()).hexdigest()[:8], 16)
        key_src = {"playbook": slug, "shot": pr["shot"], "seed": seed, "denoising_steps": a.preview_steps,
                   "resolution": a.preview_resolution, "still_sha256": sha256_file(still) if still else None,
                   "model": row["model"]}
        full = pr["est_cost_usd"] if paid else row["est_cost_usd"]
        shots.append({"shot": pr["shot"], "id": pr["id"], "seed": seed,
                      "latent_cache_key": hashlib.sha256(canonical(key_src)).hexdigest(),
                      "denoising_steps": a.preview_steps, "resolution": a.preview_resolution,
                      "model": row["model"], "provider": row["provider"],
                      "est_preview_cost_usd": round(full * frac, 4),
                      "est_commit_cost_usd": round(full, 3)})
    receipt = seal({
        "receipt_type": "headmaster-preview",
        "schema_version": "1.0",
        "playbook": slug,
        "project": project_label(project, slug, m),
        "route": "paid-cloud" if paid else "local-open-weight",
        "proxy": {"denoising_steps": a.preview_steps, "resolution": a.preview_resolution,
                  "full_denoising_steps": FULL_STEPS, "full_resolution": res,
                  "cost_fraction_model": round(frac, 5)},
        "shots": shots,
        "est_preview_total_usd": round(sum(s["est_preview_cost_usd"] for s in shots), 2),
        "est_commit_total_usd": round(sum(s["est_commit_cost_usd"] for s in shots), 2),
        "approved_shots": [],
        "targets_note": "Design targets: about 80% of final look at about 5% of full cost. Not measured here.",
    })
    out = Path(a.receipt_out) if a.receipt_out else RECEIPTS / f"{slug}-preview.receipt.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    return receipt, out


def approve_preview(a) -> int:
    try:
        rec = read_receipt(a.approve_preview)
    except InputError as e:
        print(f"error: {e}", file=sys.stderr)
        return 3
    if rec.get("receipt_type") != "headmaster-preview" or not receipt_ok(rec):
        print("REFUSED: preview receipt is not a valid, untampered headmaster-preview receipt.")
        return 1
    wanted = parse_shots(a.approved_shots)
    if not wanted:
        print("error: --approve-preview needs --approved-shots SH-01,...", file=sys.stderr)
        return 3
    known = {s["shot"] for s in rec.get("shots", [])}
    unknown = [s for s in wanted if s not in known]
    if unknown:
        print(f"REFUSED: shots not in the preview receipt: {', '.join(unknown)}")
        return 1
    approved = seal({**{k: v for k, v in rec.items() if k != "receipt_sha256"},
                     "receipt_type": "headmaster-preview-approved", "approved_shots": wanted})
    src = Path(a.approve_preview)
    out = Path(a.receipt_out) if a.receipt_out else src.with_name(src.stem.replace(".receipt", "") + ".approved.json")
    out.write_text(json.dumps(approved, indent=2, sort_keys=True) + "\n")
    print(f"Approved preview for {', '.join(wanted)} -> {out.name}")
    print(f"  receipt_sha256 {approved['receipt_sha256']}")
    return 0


def commit_gate(a, slug: str, m: dict, project: Path, rows: list[dict]) -> tuple[bool, list[str], list[dict]]:
    """Check the approved preview receipt. Returns (ok, lines, selected rows)."""
    path = a.approved_preview or a.from_preview_receipt
    if not path:
        return False, ["  FAIL no approved preview receipt supplied (--approved-preview <receipt.json>)"], []
    try:
        rec = read_receipt(path)
    except InputError as e:
        return False, [f"  FAIL {e}"], []
    if not receipt_ok(rec):
        return False, ["  FAIL preview receipt hash does not verify (tampered or unsigned)"], []
    lines = ["  PASS preview receipt SHA-256 verifies"]
    if rec.get("receipt_type") != "headmaster-preview-approved":
        return False, lines + ["  FAIL preview receipt is not approved (approve it with --approve-preview)"], []
    if rec.get("playbook") != slug:
        return False, lines + [f"  FAIL receipt is for playbook {rec.get('playbook')!r}, not {slug!r}"], []
    if rec.get("project") != project_label(project, slug, m):
        return False, lines + ["  FAIL receipt was made for a different project"], []
    approved = set(rec.get("approved_shots") or [])
    if not approved:
        return False, lines + ["  FAIL receipt approves no shots"], []
    previewed = {s["shot"] for s in rec.get("shots", [])}
    if a.shots:
        wanted = set(parse_shots(a.shots))
    elif a.all:
        wanted = {r["shot"] for r in rows}
    else:
        wanted = set(approved)
    known = {r["shot"] for r in rows}
    unknown = sorted(s for s in wanted if s not in known)
    if unknown:
        return False, lines + [f"  FAIL unknown shots: {', '.join(unknown)}"], []
    missing = sorted(s for s in wanted if s not in approved or s not in previewed)
    if missing:
        return False, lines + [f"  FAIL no approved preview for: {', '.join(missing)}"], []
    selected = [r for r in rows if r["shot"] in wanted]
    lines.append(f"  PASS approved preview covers {len(selected)} commit shot(s): {', '.join(sorted(wanted))}")
    return True, lines, selected


# ---------------------------------------------------------------- single run
def run_one(a, slug: str, paid: bool, ceiling: float) -> int:
    pb = PLAYBOOKS / slug
    dry = not a.execute or a.dry_run
    m0 = load_manifest(slug)
    kind = kind_of(m0)
    mode = (a.mode or "preview") if kind == "media" else None
    print(f"agenTi Headmaster harness | playbook={slug} | mode={'DRY RUN (no paid calls)' if dry else 'EXECUTE (gated)'}"
          + (f" | render={mode.upper()}" if mode else ""))

    print("\n[1/4] Core invariants")
    core_ok, lines = check_core()
    print("\n".join(lines))

    print("\n[2/4] Manifest contract")
    m, man_ok, lines = check_manifest(slug)
    print("\n".join(lines))
    if m is None:
        return 1

    project = project_for(a, slug, m)
    print(f"\n[3/4] QA gate on {project}")
    qa_ok = False
    qa_summary: dict = {}
    qa_path = pb / m.get("qa_gate", "qa_gate.py")
    if not project.is_dir():
        print(f"  FAIL project directory not found: {project}")
    elif qa_path.is_file():
        proc = subprocess.run([sys.executable, str(qa_path), str(project), "--json"], capture_output=True, text=True)
        try:
            rep = json.loads(proc.stdout)
        except json.JSONDecodeError:
            rep = {"passed": False, "problems": [proc.stderr.strip() or "QA gate produced no JSON"]}
        for name, c in (rep.get("checks") or {}).items():
            state = "PASS" if c["pass"] else ("FAIL" if c.get("required", True) else "WARN")
            print(f"  {state} {name}: {c['found']}/{c['total']}")
        for w in rep.get("warnings", []):
            print(f"  warning: {w}")
        for p in rep.get("problems", []):
            print(f"  problem: {p}")
        qa_ok = bool(rep.get("passed")) and proc.returncode == 0
        qa_summary = {"passed": qa_ok, "checks": rep.get("checks", {}), "warnings": len(rep.get("warnings", []))}
        print(f"  QA RESULT: {'PASS' if qa_ok else 'FAIL'}")
    else:
        print(f"  FAIL QA gate missing: {qa_path.name}")

    res = a.resolution or m["routing"].get("resolution", "1080p")
    print("\n[4/4] Routing", end="")
    ok = core_ok and man_ok and qa_ok

    if kind != "media":
        est = float(m.get("estimated_run_cost_usd", 0.0))
        print(f"\nEngineering/verification playbook ({m.get('bot', 'unassigned bot')}), local standard-library run")
        print(f"  estimated run cost ${est:.2f} | active ceiling ${ceiling:.2f} | repo {m.get('repo', 'n/a')}")
        if m.get("honesty_lock"):
            print(f"  honesty lock: {m['honesty_lock']}")
        summary = {"playbook": slug, "kind": kind, "mode": "dry-run" if dry else "execute", "core_ok": core_ok,
                   "manifest_ok": man_ok, "qa": qa_summary, "estimated_total_usd": est}
        if dry:
            print("\nDRY RUN complete: nothing was executed, nothing was spent.")
            print("RESULT:", "PASS" if ok else "FAIL")
            if a.json:
                print(json.dumps(summary, indent=2))
            return 0 if ok else 1
        if not ok:
            print("\nRefusing to execute: validation or QA failed.")
            return 1
        print("\nGates passed. Run the playbook's own CLI as described in SKILL.md (the harness never acts externally).")
        return 0

    rows_paid = route_shots(m, project, res, a.model) if project.is_dir() else []
    cloud_total = print_routing(rows_paid, res)
    lm = local_model_for(m, a)
    if paid:
        rows = rows_paid
    else:
        rows = route_shots(m, project, res, lm) if (project.is_dir() and lm) else rows_paid
        local_total = round(sum(r["est_cost_usd"] for r in rows), 2)
        print(f"  local open-weight route ({lm or 'none available'}): estimated ${local_total:.2f} | "
              f"paid cloud list-price route above: ${cloud_total:.2f} (estimate, needs --allow-paid --max-cost)")
    full_total = round(sum(r["est_cost_usd"] for r in rows), 2)
    mceiling = float(m["cost_ceiling_usd"])
    cap = int(m["test_small_cap"])
    threshold = float(m.get("approval_threshold_usd", 5.0))
    print(f"  manifest cost ceiling ${mceiling:.2f} | active spend ceiling ${ceiling:.2f}"
          f" | approval threshold ${threshold:.2f} | test-small cap {cap} takes")
    secrets = m.get("secrets", [])
    if secrets:
        print("  keys present: " + "  ".join(f"{k}={'yes' if os.environ.get(k) else 'no'}" for k in secrets))

    commit_rows = rows
    if mode == "preview":
        rec, out = run_preview(a, slug, m, project, paid, rows_paid)
        print(f"\n[preview] mock render plan: {a.preview_steps} denoising steps (full {FULL_STEPS}), "
              f"proxy {a.preview_resolution} (full {res}), route {rec['route']}")
        print(f"  {'shot':6} {'seed':>10} {'steps':>5} {'proxy':8} {'prev $':>7} {'commit $':>8}  latent_cache_key")
        for s in rec["shots"]:
            print(f"  {s['shot']:6} {s['seed']:>10} {s['denoising_steps']:>5} {s['resolution']:8} "
                  f"{s['est_preview_cost_usd']:>7.3f} {s['est_commit_cost_usd']:>8.2f}  {s['latent_cache_key'][:16]}...")
        print(f"  preview estimate ${rec['est_preview_total_usd']:.2f} | projected commit ${rec['est_commit_total_usd']:.2f}")
        try:
            shown = str(out.resolve().relative_to(ROOT))
        except ValueError:
            shown = out.name
        print(f"  preview receipt: {shown} (unapproved; approve with --approve-preview)")
    else:
        print("\n[commit] checking approved preview receipt")
        c_ok, lines, commit_rows = commit_gate(a, slug, m, project, rows)
        print("\n".join(lines))
        if not c_ok:
            print("\nCOMMIT REFUSED (fail closed): full render not authorized.")
            print("RESULT: FAIL")
            return 1
        ctotal = round(sum(r["est_cost_usd"] for r in commit_rows), 2)
        if ctotal > ceiling + 1e-9 or ctotal > mceiling + 1e-9:
            print(f"  FAIL commit estimate ${ctotal:.2f} exceeds the active ceiling ${min(ceiling, mceiling):.2f}")
            print("\nCOMMIT REFUSED (fail closed).")
            print("RESULT: FAIL")
            return 1
        print(f"  PASS commit estimate ${ctotal:.2f} within active ceiling ${min(ceiling, mceiling):.2f}")

    summary = {"playbook": slug, "project": str(project), "mode": "dry-run" if dry else "execute",
               "render_mode": mode, "core_ok": core_ok, "manifest_ok": man_ok, "qa": qa_summary,
               "estimated_total_usd": full_total, "resolution": res, "within_ceiling": full_total <= mceiling}

    if dry:
        print("\nDRY RUN complete: nothing was rendered, nothing was spent.")
        print("RESULT:", "PASS" if ok else "FAIL")
        if a.json:
            print(json.dumps(summary, indent=2))
        return 0 if ok else 1

    if not ok:
        print("\nRefusing to execute: validation or QA failed.")
        return 1
    if mode == "preview":
        selected = rows
        if a.shots:
            wanted = set(parse_shots(a.shots))
            selected = [r for r in rows if r["shot"] in wanted]
        print(f"\nPreview gates passed for {len(selected)} shot(s). Render proxies with the playbook's ComfyUI workflows "
              "using the proxy settings in the preview receipt.")
        return 0
    selected = commit_rows
    sel_total = round(sum(r["est_cost_usd"] for r in selected), 2)
    if len(selected) > cap and not (a.all and a.confirm_spend):
        print(f"\nRefusing: {len(selected)} shots exceeds the test-small cap of {cap}. Review a pilot, then use --all --confirm-spend.")
        return 2
    if sel_total > mceiling:
        print(f"\nRefusing: estimate ${sel_total:.2f} exceeds the cost ceiling ${mceiling:.2f}.")
        return 2
    if sel_total > 0 and not a.confirm_spend:
        print(f"\nRefusing: estimated ${sel_total:.2f} for {len(selected)} shot(s) needs explicit approval (--confirm-spend).")
        return 2
    paid_rows = [r for r in selected if r["est_cost_usd"] > 0]
    if paid_rows and not any(os.environ.get(k) for k in secrets):
        print("\nRefusing: no provider key present in the environment (add FAL_KEY or LTX_API_KEY to the Vault). Nothing was sent.")
        return 2
    print(f"\nGates passed for {len(selected)} shot(s), estimate ${sel_total:.2f}. "
          "Delegate rendering to templates/frontier_stack/render_frontier.py or the ComfyUI workflows.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Run a playbook through the agenTi Headmaster harness.")
    ap.add_argument("slug", nargs="?", help="playbook folder name, e.g. 01-creative-film")
    ap.add_argument("--project", help="project workspace (default: the playbook's templates/example_project)")
    ap.add_argument("--dry-run", action="store_true", help="validate, QA, route, estimate; never calls a paid API (default)")
    ap.add_argument("--execute", action="store_true", help="leave dry-run mode (still gated)")
    ap.add_argument("--shots", help="comma list for a pilot, e.g. SH-01,SH-05")
    ap.add_argument("--all", action="store_true", help="with a slug: select every shot (needs --confirm-spend beyond the cap); "
                    "without a slug: validate and dry-run every registered playbook")
    ap.add_argument("--confirm-spend", action="store_true", help="human confirmed the shown estimate")
    ap.add_argument("--model", help="force one model for all selected shots")
    ap.add_argument("--local-model", help="local open-weight model for the $0 default route")
    ap.add_argument("--resolution", choices=["720p", "1080p"], help="default: manifest resolution")
    ap.add_argument("--json", action="store_true", help="also print a JSON summary at the end")
    ap.add_argument("--list", action="store_true", help="list playbooks")
    ap.add_argument("--allow-paid", action="store_true", help="opt in to paid cloud routing (requires --max-cost)")
    ap.add_argument("--max-cost", type=float, help="paid cost ceiling in USD (requires --allow-paid)")
    ap.add_argument("--mode", choices=["preview", "commit"], help="media playbooks: preview (default) or commit")
    ap.add_argument("--preview-steps", type=int, default=PREVIEW_STEPS, help="preview denoising steps, 6-8 (default 8)")
    ap.add_argument("--preview-resolution", choices=sorted(PREVIEW_RESOLUTIONS), default="640x360")
    ap.add_argument("--receipt-out", help="where to write the preview or approved receipt")
    ap.add_argument("--approved-preview", help="approved preview receipt required by --mode commit")
    ap.add_argument("--from-preview-receipt", help="alias of --approved-preview")
    ap.add_argument("--approve-preview", help="approve shots in a preview receipt (with --approved-shots)")
    ap.add_argument("--approved-shots", help="comma list of shots to approve, e.g. SH-01,SH-05")
    return ap


def main(argv: list[str] | None = None) -> int:
    ap = build_parser()
    a = ap.parse_args(argv)

    if a.list:
        for name in registered():
            print(name)
        return 0
    if a.approve_preview:
        return approve_preview(a)
    if not 6 <= a.preview_steps <= 8:
        print("error: --preview-steps must be between 6 and 8", file=sys.stderr)
        return 3

    try:
        paid, ceiling, gate_msg = spend_gate(a)
    except InputError as e:
        print(f"error: {e}", file=sys.stderr)
        return 3

    if a.all and not a.slug:
        slugs = registered()
        print(f"agenTi Headmaster conveyor | --all | {len(slugs)} registered playbook(s) | spend gate: {gate_msg}")
        results = []
        for slug in slugs:
            print("\n" + "=" * 72)
            sub = argparse.Namespace(**vars(a))
            sub.project = None
            sub.all = False
            rc = run_guarded(sub, slug, paid, ceiling, gate_msg)
            results.append((slug, rc))
        print("\n" + "=" * 72)
        print("Conveyor summary")
        for slug, rc in results:
            print(f"  {'PASS' if rc == 0 else 'FAIL'} {slug} (exit {rc})")
        bad = [s for s, rc in results if rc != 0]
        print(f"  {len(results) - len(bad)}/{len(results)} playbooks passed")
        print("RESULT:", "PASS" if not bad and results else "FAIL")
        return 0 if not bad and results else 1

    if not a.slug:
        ap.print_usage()
        return 3
    slug = a.slug.strip("/")
    if not (PLAYBOOKS / slug).is_dir():
        print(f"error: unknown playbook '{slug}'. Use --list.", file=sys.stderr)
        return 3
    return run_guarded(a, slug, paid, ceiling, gate_msg)


def run_guarded(a, slug: str, paid: bool, ceiling: float, gate_msg: str) -> int:
    """Spend gate first: refuse before any stage runs if the estimate exceeds the active ceiling."""
    try:
        m = load_manifest(slug)
    except (OSError, json.JSONDecodeError) as e:
        print(f"agenTi Headmaster harness | playbook={slug}\n  FAIL manifest unreadable: {e}")
        return 1
    kind = kind_of(m)
    if kind != "media" and (a.mode or a.approved_preview or a.from_preview_receipt):
        print(f"error: {slug} is not a media/render playbook; --mode preview|commit does not apply", file=sys.stderr)
        return 3
    if not paid and gate_msg.startswith("--"):
        print(f"agenTi Headmaster harness | playbook={slug} | SPEND GATE")
        print(f"  FAIL {gate_msg}. Nothing ran.")
        print("RESULT: FAIL")
        return 1
    try:
        est = preflight_cost(slug, a, paid)
    except InputError as e:
        print(f"error: {e}", file=sys.stderr)
        return 3
    mceil = float(m.get("cost_ceiling_usd", ceiling))
    # A manifest ceiling of 0 means "local/$0 only"; with explicit paid opt-in, --max-cost is the ceiling.
    active = (min(ceiling, mceil) if mceil > 0 else ceiling) if paid else ceiling
    if est > active + 1e-9:
        print(f"agenTi Headmaster harness | playbook={slug} | SPEND GATE (before any stage)")
        print(f"  spend gate: {gate_msg}")
        print(f"  FAIL estimated run cost ${est:.2f} exceeds the active ceiling ${active:.2f}. "
              + ("Lower the estimate or raise --max-cost with the human." if paid
                 else "Paid cloud routing needs explicit opt-in: --allow-paid --max-cost <USD>."))
        print("  No stage ran, nothing was rendered, nothing was spent.")
        print("RESULT: FAIL")
        return 1
    return run_one(a, slug, paid, active)


if __name__ == "__main__":
    sys.exit(main())
