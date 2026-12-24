#!/usr/bin/env python3
"""Scaffold a new Headmaster playbook that follows the 4-file contract.

Creates playbooks/<slug>/ with SKILL.md, manifest.json, templates/example_input.json and
qa_gate.py. The new playbook inherits 00-core/ (including the $0.00 default spend gate),
runs immediately with `harness/run_playbook.py <slug> --dry-run`, and packages with
`release/package_kit.py <slug>`.

Usage:
  python3 harness/scaffold_playbook.py <slug> --title "..." --bot "..." [--output-root DIR] [--force]

Exit codes: 0 created, 1 refused (exists), 3 bad input. Standard library only.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
CORE = ["00-core/relational-invariants.md", "00-core/stage-locks.md", "00-core/spend-gates.md",
        "00-core/mock-render-spec.md"]

SKILL = """---
name: {slug}
description: Use when running the {title} playbook ({bot}) through the Headmaster harness with the shared core invariants, the $0.00 default spend gate, and an independent QA gate.
---

# {slug} - {title}

Specialist bot: {bot}. Inherits `../../00-core/` (relational invariants, stage locks, spend gates, mock-render spec).
Contract: `manifest.json`. Check: `qa_gate.py`. Default run cost: $0.00 (local, standard library only).

## Stages (lock each before proceeding)
1. **Brief** - record the goal, inputs, and success checks in `templates/example_input.json` or your own input. **Lock.**
2. **Plan** - dry-run the harness and read the cost estimate. **Lock.**
3. **Small pilot** - run the smallest useful unit locally. **Lock.**
4. **Independent QA** - run `qa_gate.py`; fix every failure before continuing. **Lock.**
5. **Deliver** - hand off the result and receipt; external, paid, or irreversible actions stop at a decision gate.

## Non-negotiable rules
- Never skip or unlock stages early.
- Never fabricate results; report exactly what ran.
- Stay at $0.00 per run unless the human opts in to paid routing with `--allow-paid --max-cost <USD>`.
- Never post, publish, send, or delete outside the box without explicit approval for that action.

## Commands
```bash
python3 harness/run_playbook.py {slug} --dry-run
python3 playbooks/{slug}/qa_gate.py playbooks/{slug}/templates --json
python3 release/package_kit.py {slug} --dry-run
```
"""

QA_GATE = '''#!/usr/bin/env python3
"""QA gate for the {slug} playbook.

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
SLUG = "{slug}"
REQUIRED_INPUT = ["brief", "inputs", "success_checks"]


def run(project: Path) -> dict:
    rep: dict = {{"playbook": SLUG, "checks": {{}}, "problems": [], "warnings": []}}

    contract = ["SKILL.md", "manifest.json", "qa_gate.py", "templates"]
    present = [c for c in contract if (PLAYBOOK / c).exists()]
    for c in contract:
        if c not in present:
            rep["problems"].append(f"contract file missing: {{c}}")
    rep["checks"]["contract"] = {{"pass": len(present) == len(contract), "found": len(present), "total": len(contract)}}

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
        rep["problems"].append(f"manifest.json unreadable: {{e}}")
    for name, ok in man_checks:
        if not ok:
            rep["problems"].append(f"manifest: {{name}} failed")
    rep["checks"]["manifest"] = {{"pass": bool(man_checks) and all(ok for _, ok in man_checks),
                                "found": sum(ok for _, ok in man_checks), "total": 4}}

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
                rep["problems"].append(f"input {{inp.name}}: missing or empty '{{k}}'")
    except (OSError, json.JSONDecodeError) as e:
        rep["problems"].append(f"input file missing or invalid in {{project.name}}: {{e}}")
    rep["checks"]["input"] = {{"pass": len(got) == len(REQUIRED_INPUT), "found": len(got), "total": len(REQUIRED_INPUT)}}

    rep["passed"] = not rep["problems"]
    return rep


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=f"QA gate for {{SLUG}}.")
    ap.add_argument("project", help="project directory containing example_input.json")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    project = Path(a.project).resolve()
    if not project.is_dir():
        print(f"error: project directory not found: {{project.name}}", file=sys.stderr)
        return 2
    rep = run(project)
    if a.json:
        print(json.dumps(rep, indent=2))
    else:
        print(f"QA gate: {{SLUG}}  project={{project.name}}")
        for name, c in rep["checks"].items():
            print(f"  {{name:10}} {{'PASS' if c['pass'] else 'FAIL':5}} {{c['found']}}/{{c['total']}}")
        for p in rep["problems"]:
            print("  problem:", p)
        print("RESULT:", "PASS" if rep["passed"] else "FAIL")
    return 0 if rep["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
'''


def manifest(slug: str, title: str, bot: str) -> dict:
    return {
        "schema_version": "1.0",
        "slug": slug,
        "name": title,
        "version": "1.0.0",
        "kind": "engineering",
        "bot": bot,
        "inherits": CORE,
        "skill": "SKILL.md",
        "qa_gate": "qa_gate.py",
        "inputs": {"example_project": "templates", "required_files": ["example_input.json"]},
        "stages": [
            {"n": 1, "name": "Brief", "lock_artifact": "example_input.json"},
            {"n": 2, "name": "Plan", "lock_artifact": "dry-run estimate"},
            {"n": 3, "name": "Small pilot", "lock_artifact": "pilot output"},
            {"n": 4, "name": "Independent QA", "lock_artifact": "QA report"},
            {"n": 5, "name": "Deliver", "lock_artifact": "handoff + receipt"},
        ],
        "routing": {
            "default_model": "local-stdlib",
            "models": {"local-stdlib": {"provider": "stdlib", "use": "local standard-library Python run",
                                        "usd_per_second": 0, "seconds": 0}},
        },
        "test_small_cap": 4,
        "cost_ceiling_usd": 0.0,
        "estimated_run_cost_usd": 0.0,
        "default_max_cost_usd": 0.0,
        "secrets": [],
        "templates": ["templates/example_input.json"],
    }


def example_input(slug: str, title: str) -> dict:
    return {
        "playbook": slug,
        "brief": f"Run the {title} playbook locally at $0.00 and report exactly what passed.",
        "inputs": ["templates/example_input.json"],
        "success_checks": ["4-file contract present", "manifest valid", "QA gate passes"],
    }


def scaffold(slug: str, title: str, bot: str, root: Path, force: bool = False) -> Path:
    pb = root / "playbooks" / slug
    if pb.exists() and not force:
        raise FileExistsError(f"playbooks/{slug} already exists (use --force to overwrite generated files)")
    (pb / "templates").mkdir(parents=True, exist_ok=True)
    (pb / "SKILL.md").write_text(SKILL.format(slug=slug, title=title, bot=bot))
    (pb / "manifest.json").write_text(json.dumps(manifest(slug, title, bot), indent=2) + "\n")
    (pb / "templates" / "example_input.json").write_text(
        json.dumps(example_input(slug, title), indent=2) + "\n")
    qa = pb / "qa_gate.py"
    qa.write_text(QA_GATE.format(slug=slug))
    qa.chmod(0o755)
    return pb


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Scaffold a new Headmaster playbook (4-file contract).")
    ap.add_argument("slug", help="folder name, lowercase letters, digits and hyphens, e.g. 09-my-playbook")
    ap.add_argument("--title", required=True)
    ap.add_argument("--bot", required=True)
    ap.add_argument("--output-root", default=str(ROOT), help="harness root that holds playbooks/ (default: this repo)")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)
    slug = a.slug.strip("/")
    if not SLUG.match(slug):
        print(f"error: invalid slug {slug!r}; use lowercase letters, digits and hyphens", file=sys.stderr)
        return 3
    root = Path(a.output_root).resolve()
    for core in CORE:
        if not (root / core).is_file() and (ROOT / core).is_file():
            (root / core).parent.mkdir(parents=True, exist_ok=True)
            (root / core).write_text((ROOT / core).read_text())
    try:
        pb = scaffold(slug, a.title, a.bot, root, a.force)
    except FileExistsError as e:
        print(f"refused: {e}", file=sys.stderr)
        return 1
    print(f"Scaffolded playbooks/{slug} ({a.title}; bot {a.bot}); inherits 00-core/ and the $0.00 spend gate.")
    for f in sorted(pb.rglob("*")):
        if f.is_file():
            print(f"  {f.relative_to(root)}")
    print(f"Next: python3 harness/run_playbook.py {slug} --dry-run")
    return 0


if __name__ == "__main__":
    sys.exit(main())
