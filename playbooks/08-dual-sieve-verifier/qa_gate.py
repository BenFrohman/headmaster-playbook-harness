#!/usr/bin/env python3
"""QA gate for the 08-dual-sieve-verifier playbook.

Checks, from the real files on disk:
  (a) the playbook keeps the 4-file contract (SKILL.md, manifest.json, qa_gate.py, templates/)
  (b) manifest.json is valid, names this folder, inherits 00-core/, and declares $0.00 run cost
  (c) the project input (example_input.json) is valid JSON with the required fields

Usage: python3 qa_gate.py <project_dir> [--json]
Exit codes: 0 pass, 1 fail, 2 bad input. Standard library only.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PLAYBOOK = Path(__file__).resolve().parent
SLUG = "08-dual-sieve-verifier"
REQUIRED_INPUT = ["brief", "inputs", "success_checks"]


def run(project: Path) -> dict:
    rep: dict = {"playbook": SLUG, "checks": {}, "problems": [], "warnings": []}

    contract = ["SKILL.md", "manifest.json", "qa_gate.py", "templates"]
    present = [c for c in contract if (PLAYBOOK / c).exists()]
    for c in contract:
        if c not in present:
            rep["problems"].append(f"contract file missing: {c}")
    rep["checks"]["contract"] = {"pass": len(present) == len(contract), "found": len(present), "total": len(contract)}

    man_checks = []
    try:
        m = json.loads((PLAYBOOK / "manifest.json").read_text())
        man_checks = [
            ("slug matches folder", m.get("slug") == PLAYBOOK.name),
            ("inherits 00-core", all(str(x).startswith("00-core/") for x in m.get("inherits", [])) and bool(m.get("inherits"))),
            ("zero-cost default", float(m.get("default_max_cost_usd", 0.0)) == 0.0),
            ("stages numbered", [s.get("n") for s in m.get("stages", [])] == list(range(1, len(m.get("stages", [])) + 1))),
        ]
    except (OSError, json.JSONDecodeError, ValueError, TypeError) as e:
        rep["problems"].append(f"manifest.json unreadable: {e}")
    for name, ok in man_checks:
        if not ok:
            rep["problems"].append(f"manifest: {name} failed")
    rep["checks"]["manifest"] = {"pass": bool(man_checks) and all(ok for _, ok in man_checks),
                                "found": sum(ok for _, ok in man_checks), "total": 4}

    inp = project / "example_input.json"
    if not inp.is_file():
        cands = sorted(project.glob("*.json"))
        inp = cands[0] if cands else inp
    got = []
    try:
        data = json.loads(inp.read_text())
        got = [k for k in REQUIRED_INPUT if data.get(k)]
        for k in REQUIRED_INPUT:
            if k not in got:
                rep["problems"].append(f"input {inp.name}: missing or empty '{k}'")
    except (OSError, json.JSONDecodeError) as e:
        rep["problems"].append(f"input file missing or invalid in {project.name}: {e}")
    rep["checks"]["input"] = {"pass": len(got) == len(REQUIRED_INPUT), "found": len(got), "total": len(REQUIRED_INPUT)}

    # (d) honesty lock: a skeleton Lean file is SCAFFOLD_ONLY and is never reported as formally verified
    lock = []
    try:
        data = json.loads(inp.read_text())
        formal = data.get("formal") or {}
        man = json.loads((PLAYBOOK / "manifest.json").read_text())
        lock = [
            ("skeleton maps to SCAFFOLD_ONLY",
             formal.get("lean_status") != "skeleton" or formal.get("formal_gate") == "SCAFFOLD_ONLY"),
            ("no formal claim on a skeleton",
             not (formal.get("lean_status") == "skeleton" and formal.get("formal_gate") == "FORMAL_OK")),
            ("manifest carries the honesty lock", "SCAFFOLD_ONLY" in str(man.get("honesty_lock", ""))),
        ]
    except (OSError, json.JSONDecodeError):
        pass
    for name, ok in lock:
        if not ok:
            rep["problems"].append(f"honesty lock: {name} failed")
    rep["checks"]["honesty_lock"] = {"pass": bool(lock) and all(ok for _, ok in lock),
                                    "found": sum(ok for _, ok in lock), "total": 3}

    rep["passed"] = not rep["problems"]
    return rep


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=f"QA gate for {SLUG}.")
    ap.add_argument("project", help="project directory containing example_input.json")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    project = Path(a.project).resolve()
    if not project.is_dir():
        print(f"error: project directory not found: {project.name}", file=sys.stderr)
        return 2
    rep = run(project)
    if a.json:
        print(json.dumps(rep, indent=2))
    else:
        print(f"QA gate: {SLUG}  project={project.name}")
        for name, c in rep["checks"].items():
            print(f"  {name:10} {'PASS' if c['pass'] else 'FAIL':5} {c['found']}/{c['total']}")
        for p in rep["problems"]:
            print("  problem:", p)
        print("RESULT:", "PASS" if rep["passed"] else "FAIL")
    return 0 if rep["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
