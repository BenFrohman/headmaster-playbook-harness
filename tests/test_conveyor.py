#!/usr/bin/env python3
"""Conveyor-belt tests for the Headmaster 4-layer playbook harness. Standard library only."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUN = ROOT / "harness" / "run_playbook.py"
SCAFFOLD = ROOT / "harness" / "scaffold_playbook.py"
PACKAGE = ROOT / "release" / "package_kit.py"
PLAYBOOKS = [
    "01-creative-film",
    "02-token-budget-autopilot",
    "03-prototype-to-shipped-repo",
    "04-truth-gate-kit",
    "05-x-carousel-publisher",
    "06-x-draft-queue",
    "07-relational-invariants",
    "08-dual-sieve-verifier",
]
ENGINEERING = PLAYBOOKS[1:]
ENV = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
WS = "/" + "workspace"
HM = "/" + "home/"
OLD = "ki" + "ra"


def run(*args, cwd=ROOT):
    return subprocess.run([sys.executable, *map(str, args)], cwd=str(cwd), capture_output=True, text=True, env=ENV)


class TmpCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="conveyor-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def copy_root(self) -> Path:
        dst = self.tmp / "root"
        dst.mkdir()
        for d in ("00-core", "harness", "playbooks", "release"):
            shutil.copytree(ROOT / d, dst / d, ignore=shutil.ignore_patterns("__pycache__", "kits", "receipts"))
        return dst


class RegistryTests(TmpCase):
    def test_list_shows_all_eight(self):
        p = run(RUN, "--list")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stdout.split(), PLAYBOOKS)

    def test_all_dry_run_passes_eight_of_eight(self):
        p = run(RUN, "--all", "--dry-run")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("8/8 playbooks passed", p.stdout)

    def test_each_playbook_has_four_file_contract(self):
        for slug in PLAYBOOKS:
            pb = ROOT / "playbooks" / slug
            for name in ("SKILL.md", "manifest.json", "qa_gate.py", "templates"):
                self.assertTrue((pb / name).exists(), f"{slug}/{name}")

    def test_each_engineering_playbook_dry_run_passes_at_zero_cost(self):
        for slug in ENGINEERING:
            p = run(RUN, slug, "--dry-run")
            self.assertEqual(p.returncode, 0, slug + p.stdout)
            self.assertIn("estimated run cost $0.00", p.stdout)
            m = json.loads((ROOT / "playbooks" / slug / "manifest.json").read_text())
            self.assertEqual(m["estimated_run_cost_usd"], 0.0)
            self.assertEqual(m["default_max_cost_usd"], 0.0)
            self.assertTrue(m["repo"].startswith("https://github.com/BenFrohman/"))

    def test_film_dry_run_still_passes(self):
        p = run(RUN, "01-creative-film", "--dry-run")
        self.assertEqual(p.returncode, 0, p.stdout)
        self.assertIn("RESULT: PASS", p.stdout)

    def test_unknown_playbook_exit_three(self):
        self.assertEqual(run(RUN, "99-nope", "--dry-run").returncode, 3)

    def test_core_files_present(self):
        for f in ("relational-invariants.md", "stage-locks.md", "spend-gates.md", "mock-render-spec.md"):
            self.assertTrue((ROOT / "00-core" / f).is_file(), f)
        self.assertIn("default_max_cost_usd = 0.0", (ROOT / "00-core" / "spend-gates.md").read_text())

    def test_dual_sieve_honesty_lock_holds(self):
        pb = ROOT / "playbooks" / "08-dual-sieve-verifier"
        data = json.loads((pb / "templates" / "example_input.json").read_text())
        self.assertEqual(data["formal"]["lean_status"], "skeleton")
        self.assertEqual(data["formal"]["formal_gate"], "SCAFFOLD_ONLY")
        self.assertIn("SCAFFOLD_ONLY", json.loads((pb / "manifest.json").read_text())["honesty_lock"])

    def test_dual_sieve_honesty_lock_rejects_formal_claim_on_skeleton(self):
        root = self.copy_root()
        inp = root / "playbooks/08-dual-sieve-verifier/templates/example_input.json"
        d = json.loads(inp.read_text())
        d["formal"]["formal_gate"] = "FORMAL_OK"
        inp.write_text(json.dumps(d))
        p = run(root / "harness/run_playbook.py", "08-dual-sieve-verifier", "--dry-run", cwd=root)
        self.assertEqual(p.returncode, 1, p.stdout)
        self.assertIn("honesty lock", p.stdout)


class SpendGateTests(TmpCase):
    def test_default_ceiling_is_zero_local_route(self):
        p = run(RUN, "01-creative-film", "--dry-run")
        self.assertIn("active spend ceiling $0.00", p.stdout)
        self.assertIn("local open-weight route", p.stdout)

    def test_paid_cost_above_ceiling_fails_closed_before_stages(self):
        p = run(RUN, "01-creative-film", "--dry-run", "--allow-paid", "--max-cost", "0.10")
        self.assertEqual(p.returncode, 1, p.stdout)
        self.assertIn("before any stage", p.stdout)
        self.assertNotIn("[1/4]", p.stdout)

    def test_paid_opt_in_within_ceiling_passes(self):
        p = run(RUN, "01-creative-film", "--dry-run", "--allow-paid", "--max-cost", "40")
        self.assertEqual(p.returncode, 0, p.stdout)

    def test_allow_paid_without_max_cost_fails_closed(self):
        self.assertEqual(run(RUN, "01-creative-film", "--dry-run", "--allow-paid").returncode, 1)

    def test_max_cost_without_allow_paid_fails_closed(self):
        self.assertEqual(run(RUN, "01-creative-film", "--dry-run", "--max-cost", "40").returncode, 1)

    def test_engineering_paid_manifest_fails_closed_unless_opted_in(self):
        root = self.copy_root()
        mp = root / "playbooks/04-truth-gate-kit/manifest.json"
        m = json.loads(mp.read_text())
        m["estimated_run_cost_usd"] = 5.0
        mp.write_text(json.dumps(m))
        runner = root / "harness/run_playbook.py"
        p = run(runner, "04-truth-gate-kit", "--dry-run", cwd=root)
        self.assertEqual(p.returncode, 1, p.stdout)
        self.assertNotIn("[1/4]", p.stdout)
        self.assertEqual(run(runner, "--all", "--dry-run", cwd=root).returncode, 1)
        p = run(runner, "04-truth-gate-kit", "--dry-run", "--allow-paid", "--max-cost", "5", cwd=root)
        self.assertEqual(p.returncode, 0, p.stdout)
        p = run(runner, "04-truth-gate-kit", "--dry-run", "--allow-paid", "--max-cost", "4.99", cwd=root)
        self.assertEqual(p.returncode, 1)


class PreviewCommitTests(TmpCase):
    def preview(self, *extra):
        out = self.tmp / "preview.json"
        p = run(RUN, "01-creative-film", "--mode", "preview", "--receipt-out", out, *extra)
        self.assertEqual(p.returncode, 0, p.stdout)
        return out, json.loads(out.read_text())

    def approve(self, preview, shots="SH-01,SH-03"):
        out = self.tmp / "approved.json"
        p = run(RUN, "01-creative-film", "--approve-preview", preview, "--approved-shots", shots, "--receipt-out", out)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        return out

    def test_default_media_mode_is_preview(self):
        p = run(RUN, "01-creative-film", "--dry-run", "--receipt-out", self.tmp / "p.json")
        self.assertIn("render=PREVIEW", p.stdout)

    def test_preview_uses_proxy_settings_and_writes_latent_receipt(self):
        _, rec = self.preview("--preview-steps", "6", "--preview-resolution", "512x288")
        self.assertEqual(rec["receipt_type"], "headmaster-preview")
        self.assertEqual(len(rec["shots"]), 16)
        for s in rec["shots"]:
            self.assertEqual(s["denoising_steps"], 6)
            self.assertEqual(s["resolution"], "512x288")
            self.assertIsInstance(s["seed"], int)
            self.assertEqual(len(s["latent_cache_key"]), 64)
        self.assertEqual(rec["approved_shots"], [])
        self.assertEqual(rec["route"], "local-open-weight")
        self.assertEqual(len({s["latent_cache_key"] for s in rec["shots"]}), 16)

    def test_preview_receipt_is_deterministic_and_portable(self):
        a, _ = self.preview()
        first = a.read_text()
        self.preview()
        self.assertEqual(first, a.read_text())
        self.assertNotIn(WS, first)
        self.assertNotIn(HM, first)

    def test_preview_steps_outside_range_rejected(self):
        self.assertEqual(run(RUN, "01-creative-film", "--preview-steps", "12").returncode, 3)

    def test_paid_preview_costs_small_fraction_of_full(self):
        _, rec = self.preview("--allow-paid", "--max-cost", "40")
        self.assertEqual(rec["route"], "paid-cloud")
        self.assertGreater(rec["est_commit_total_usd"], 30)
        self.assertLess(rec["est_preview_total_usd"], 0.05 * rec["est_commit_total_usd"])

    def test_commit_without_receipt_fails_closed(self):
        p = run(RUN, "01-creative-film", "--mode", "commit", "--dry-run")
        self.assertEqual(p.returncode, 1)
        self.assertIn("COMMIT REFUSED", p.stdout)

    def test_commit_with_unapproved_preview_fails_closed(self):
        prev, _ = self.preview()
        p = run(RUN, "01-creative-film", "--mode", "commit", "--approved-preview", prev, "--dry-run")
        self.assertEqual(p.returncode, 1)
        self.assertIn("not approved", p.stdout)

    def test_commit_with_valid_approved_receipt_succeeds_in_dry_run(self):
        prev, _ = self.preview()
        ap = self.approve(prev)
        p = run(RUN, "01-creative-film", "--mode", "commit", "--approved-preview", ap, "--dry-run")
        self.assertEqual(p.returncode, 0, p.stdout)
        self.assertIn("approved preview covers 2 commit shot(s)", p.stdout)

    def test_commit_alias_from_preview_receipt(self):
        prev, _ = self.preview()
        ap = self.approve(prev)
        p = run(RUN, "01-creative-film", "--mode", "commit", "--from-preview-receipt", ap, "--dry-run")
        self.assertEqual(p.returncode, 0, p.stdout)

    def test_commit_shot_without_approved_preview_fails_closed(self):
        prev, _ = self.preview()
        ap = self.approve(prev)
        p = run(RUN, "01-creative-film", "--mode", "commit", "--approved-preview", ap, "--shots", "SH-05", "--dry-run")
        self.assertEqual(p.returncode, 1)
        self.assertIn("no approved preview for: SH-05", p.stdout)

    def test_commit_all_shots_fails_when_not_all_approved(self):
        prev, _ = self.preview()
        ap = self.approve(prev)
        self.assertEqual(run(RUN, "01-creative-film", "--mode", "commit", "--approved-preview", ap, "--all",
                             "--dry-run").returncode, 1)

    def test_commit_with_tampered_receipt_fails_closed(self):
        prev, _ = self.preview()
        ap = self.approve(prev)
        d = json.loads(ap.read_text())
        d["approved_shots"].append("SH-05")
        ap.write_text(json.dumps(d))
        p = run(RUN, "01-creative-film", "--mode", "commit", "--approved-preview", ap, "--dry-run")
        self.assertEqual(p.returncode, 1)
        self.assertIn("does not verify", p.stdout)

    def test_commit_paid_route_respects_spend_ceiling(self):
        prev, _ = self.preview("--allow-paid", "--max-cost", "40")
        ap = self.approve(prev)
        ok = run(RUN, "01-creative-film", "--mode", "commit", "--approved-preview", ap, "--dry-run",
                 "--allow-paid", "--max-cost", "40")
        self.assertEqual(ok.returncode, 0, ok.stdout)
        low = run(RUN, "01-creative-film", "--mode", "commit", "--approved-preview", ap, "--dry-run",
                  "--allow-paid", "--max-cost", "0.50")
        self.assertEqual(low.returncode, 1)

    def test_approve_unknown_shot_refused(self):
        prev, _ = self.preview()
        self.assertEqual(run(RUN, "01-creative-film", "--approve-preview", prev, "--approved-shots", "SH-99").returncode, 1)

    def test_engineering_playbook_rejects_render_mode(self):
        self.assertEqual(run(RUN, "04-truth-gate-kit", "--mode", "commit").returncode, 3)


class ScaffoldTests(TmpCase):
    def test_scaffold_creates_contract_and_runs(self):
        out = self.tmp / "root"
        p = run(SCAFFOLD, "09-demo", "--title", "Demo", "--bot", "Demo Bot", "--output-root", out)
        self.assertEqual(p.returncode, 0, p.stderr)
        pb = out / "playbooks/09-demo"
        for rel in ("SKILL.md", "manifest.json", "qa_gate.py", "templates/example_input.json"):
            self.assertTrue((pb / rel).is_file(), rel)
        m = json.loads((pb / "manifest.json").read_text())
        self.assertEqual(m["default_max_cost_usd"], 0.0)
        self.assertTrue(all(x.startswith("00-core/") for x in m["inherits"]))
        (out / "harness").mkdir()
        shutil.copy(RUN, out / "harness/run_playbook.py")
        self.assertEqual(run(pb / "qa_gate.py", pb / "templates", cwd=out).returncode, 0)
        r = run(out / "harness/run_playbook.py", "09-demo", "--dry-run", cwd=out)
        self.assertEqual(r.returncode, 0, r.stdout)
        (out / "release").mkdir()
        shutil.copy(PACKAGE, out / "release/package_kit.py")
        k = run(out / "release/package_kit.py", "09-demo", cwd=out)
        self.assertEqual(k.returncode, 0, k.stdout)
        self.assertTrue((out / "release/kits/09-demo-kit.zip").is_file())

    def test_scaffold_refuses_existing_and_bad_slug(self):
        self.assertEqual(run(SCAFFOLD, "01-creative-film", "--title", "x", "--bot", "y").returncode, 1)
        self.assertEqual(run(SCAFFOLD, "Bad Slug", "--title", "x", "--bot", "y", "--output-root", self.tmp).returncode, 3)


class PackageTests(TmpCase):
    def test_single_dry_run_preserved(self):
        p = run(PACKAGE, "01-creative-film", "--dry-run")
        self.assertEqual(p.returncode, 0, p.stdout)
        self.assertIn("RESULT: PASS", p.stdout)

    def test_all_packages_and_receipts_verify(self):
        out = self.tmp / "kits"
        p = run(PACKAGE, "--all", "--out", out)
        self.assertEqual(p.returncode, 0, p.stdout)
        for slug in PLAYBOOKS:
            self.assertTrue((out / f"{slug}-kit.zip").is_file(), slug)
            self.assertEqual(run(PACKAGE, "--verify-receipt", out / f"{slug}-kit.receipt.json").returncode, 0)
            self.assertEqual(run(PACKAGE, "--verify-receipt", out / f"{slug}-kit.receipt.json",
                                 "--kit", out / f"{slug}-kit.zip").returncode, 0)

    def test_receipt_and_zip_are_deterministic(self):
        out = self.tmp / "kits"
        run(PACKAGE, "03-prototype-to-shipped-repo", "--out", out)
        rp = out / "03-prototype-to-shipped-repo-kit.receipt.json"
        zp = out / "03-prototype-to-shipped-repo-kit.zip"
        first, zip1 = rp.read_text(), zp.read_bytes()
        run(PACKAGE, "03-prototype-to-shipped-repo", "--out", out)
        self.assertEqual(first, rp.read_text())
        self.assertEqual(zip1, zp.read_bytes())
        rec = json.loads(first)
        self.assertEqual(rec["file_count"], len(rec["files"]))
        self.assertNotIn(WS, first)
        self.assertNotIn(HM, first)

    def test_tampered_kit_fails_verification(self):
        out = self.tmp / "kits"
        run(PACKAGE, "02-token-budget-autopilot", "--out", out)
        with open(out / "02-token-budget-autopilot-kit/KIT_README.md", "a") as f:
            f.write("tampered\n")
        v = run(PACKAGE, "--verify-receipt", out / "02-token-budget-autopilot-kit.receipt.json")
        self.assertEqual(v.returncode, 1)
        self.assertIn("changed: KIT_README.md", v.stdout)

    def test_tampered_receipt_fails_verification(self):
        out = self.tmp / "kits"
        run(PACKAGE, "02-token-budget-autopilot", "--out", out)
        rp = out / "02-token-budget-autopilot-kit.receipt.json"
        d = json.loads(rp.read_text())
        d["version"] = "9.9.9"
        rp.write_text(json.dumps(d))
        self.assertEqual(run(PACKAGE, "--verify-receipt", rp).returncode, 1)

    def test_kits_contain_no_local_paths(self):
        out = self.tmp / "kits"
        run(PACKAGE, "--all", "--out", out)
        for f in out.rglob("*"):
            if f.is_file() and f.suffix in (".md", ".py", ".json"):
                text = f.read_text(errors="replace")
                self.assertNotIn(WS, text, str(f.name))
                self.assertNotIn(HM, text, str(f.name))

    def test_kit_runs_standalone(self):
        out = self.tmp / "kits"
        run(PACKAGE, "08-dual-sieve-verifier", "--out", out)
        kit = out / "08-dual-sieve-verifier-kit"
        p = run(kit / "harness/run_playbook.py", "08-dual-sieve-verifier", "--dry-run", cwd=kit)
        self.assertEqual(p.returncode, 0, p.stdout)


class DryRunScriptTests(unittest.TestCase):
    def test_examples_dry_run_exits_zero(self):
        p = subprocess.run(["bash", str(ROOT / "examples/dry_run.sh")], cwd=str(ROOT), capture_output=True,
                           text=True, env=ENV)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("DRY RUN COMPLETE", p.stdout)
        self.assertIn("8/8 playbooks passed", p.stdout)


class HygieneTests(unittest.TestCase):
    SKIP_DIRS = {".git", "kits", "receipts", "__pycache__"}

    def files(self):
        for f in sorted(ROOT.rglob("*")):
            if f.is_file() and not (set(f.relative_to(ROOT).parts) & self.SKIP_DIRS) \
                    and f.suffix not in (".png", ".zip", ".pyc"):
                yield f

    def test_no_local_paths_old_persona_or_secrets(self):
        pats = [re.escape(WS), re.escape(HM), OLD, "xai-" + "[A-Za-z0-9]{20,}", "gh" + "[pousr]_[A-Za-z0-9]{20,}",
                "AKI" + "A[0-9A-Z]{16}"]
        hits = []
        for f in self.files():
            text = f.read_text(errors="replace")
            for pat in pats:
                if re.search(pat, text, re.IGNORECASE if pat == OLD else 0):
                    hits.append(f"{f.relative_to(ROOT)}: {pat}")
        self.assertEqual(hits, [])

    def test_harness_scripts_are_stdlib_only(self):
        import ast
        stdlib = getattr(sys, "stdlib_module_names", None)
        for script in (RUN, SCAFFOLD, PACKAGE):
            tree = ast.parse(script.read_text())
            mods = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    mods |= {a.name.split(".")[0] for a in node.names}
                elif isinstance(node, ast.ImportFrom) and node.module:
                    mods.add(node.module.split(".")[0])
            if stdlib is not None:
                self.assertTrue(mods <= set(stdlib), f"{script.name}: {mods - set(stdlib)}")



class CharacterLockTests(TmpCase):
    QA = ROOT / "playbooks/01-creative-film/qa_gate.py"
    EX = ROOT / "playbooks/01-creative-film/templates/character_pack/example_project"

    def project(self) -> Path:
        dst = self.tmp / "project"
        shutil.copytree(self.EX, dst)
        return dst

    def edit_shots(self, proj: Path, fn):
        sp = proj / "shots.json"
        d = json.loads(sp.read_text())
        fn(d)
        sp.write_text(json.dumps(d, indent=1))

    def test_example_character_pack_passes(self):
        p = run(self.QA, self.EX, "--json")
        self.assertEqual(p.returncode, 0, p.stdout)
        rep = json.loads(p.stdout)
        self.assertTrue(rep["checks"]["character_lock"]["pass"])
        self.assertEqual(rep["checks"]["expressions"]["found"], 16)

    def test_example_pack_is_synthetic_and_hash_matches(self):
        import hashlib
        pack = self.EX / "example_character_pack.json"
        declared = json.loads((self.EX / "shots.json").read_text())["character_lock"]["character_pack_sha256"]
        self.assertEqual(hashlib.sha256(pack.read_bytes()).hexdigest(), declared)
        self.assertFalse(any(f.suffix.lower() in (".png", ".jpg", ".mp4") for f in pack.parent.rglob("*")))

    def test_projects_without_lock_are_unaffected(self):
        p = run(self.QA, ROOT / "playbooks/01-creative-film/templates/example_project", "--json")
        self.assertEqual(p.returncode, 0)
        self.assertNotIn("character_lock", json.loads(p.stdout)["checks"])

    def test_hash_mismatch_fails_closed(self):
        proj = self.project()
        with open(proj / "example_character_pack.json", "a") as f:
            f.write(" ")
        p = run(self.QA, proj, "--json")
        self.assertEqual(p.returncode, 1)
        self.assertIn("SHA-256 mismatch", p.stdout)

    def test_bad_hash_format_fails_closed(self):
        proj = self.project()
        self.edit_shots(proj, lambda d: d["character_lock"].update(character_pack_sha256="abc123"))
        p = run(self.QA, proj, "--json")
        self.assertEqual(p.returncode, 1)
        self.assertIn("64 lowercase hex", p.stdout)

    def test_invalid_expression_id_fails_closed(self):
        proj = self.project()
        self.edit_shots(proj, lambda d: d["shots"][4].update(expression_id="anchor_a:furious"))
        p = run(self.QA, proj, "--json")
        self.assertEqual(p.returncode, 1)
        self.assertIn("unknown expression_id", p.stdout)

    def test_missing_expression_id_fails_closed(self):
        proj = self.project()
        self.edit_shots(proj, lambda d: d["shots"][2].pop("expression_id"))
        p = run(self.QA, proj, "--json")
        self.assertEqual(p.returncode, 1)
        self.assertIn("missing expression_id", p.stdout)

    def test_missing_pack_manifest_fails_closed(self):
        proj = self.project()
        (proj / "example_character_pack.json").unlink()
        self.assertEqual(run(self.QA, proj).returncode, 1)

    def test_require_character_lock_flag(self):
        self.assertEqual(run(self.QA, ROOT / "playbooks/01-creative-film/templates/example_project",
                             "--require-character-lock").returncode, 1)

    def test_harness_reports_character_lock_failure(self):
        proj = self.project()
        self.edit_shots(proj, lambda d: d["shots"][0].update(expression_id="nope"))
        p = run(RUN, "01-creative-film", "--project", proj, "--dry-run", "--receipt-out", self.tmp / "r.json")
        self.assertEqual(p.returncode, 1)
        self.assertIn("character_lock", p.stdout)

if __name__ == "__main__":
    unittest.main()
