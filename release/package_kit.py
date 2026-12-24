#!/usr/bin/env python3
"""Package a playbook into a self-contained, shareable builder kit.

Copies 00-core/, the playbook folder, the harness, and a kit README into
release/kits/<slug>-kit/, rewrites absolute local paths to kit-relative paths, drops caches and secret-looking files, scans the
result for leaked secrets or local paths, then writes release/kits/<slug>-kit.zip.

Every built kit also gets a deterministic SHA-256 receipt, release/kits/<slug>-kit.receipt.json,
hashed over canonical sorted-key metadata and the kit file hashes (no timestamps, no local paths).

Usage:
  python3 release/package_kit.py <slug> --dry-run     # show the plan, write nothing
  python3 release/package_kit.py <slug> [--out DIR] [--no-zip] [--exclude-media]
  python3 release/package_kit.py --all [--dry-run]    # package every registered playbook
  python3 release/package_kit.py --verify-receipt release/kits/<slug>-kit.receipt.json [--kit PATH]

Exit codes: 0 ok, 1 scan found a leak or receipt mismatch, 3 bad input. Standard library only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEXT_EXT = {".md", ".py", ".json", ".txt", ".sh", ".yml", ".yaml", ".toml", ".cff", ".csv"}
MEDIA_EXT = {".png", ".jpg", ".jpeg", ".webp", ".mp4", ".mov", ".wav", ".mp3"}
SKIP_NAMES = {"__pycache__", ".git", ".DS_Store", ".env", "routing_plan.json", "renders"}
SKIP_SUFFIX = {".pyc", ".pem", ".key", ".log"}
BT = chr(96)
LOCAL_PATH = re.compile(r"(?<![\w.])(/(?:workspace|home|cursor|root|Users)/[^\s\"'" + BT + r")\],;]*)")
SECRET_PATTERNS = [
    ("api key assignment", re.compile(r"(?i)(api[_-]?key|secret|token|password)\s*[:=]\s*['\"][A-Za-z0-9_\-]{16,}['\"]")),
    ("bearer token", re.compile(r"(?i)bearer\s+[A-Za-z0-9_\-\.]{20,}")),
    ("xai key", re.compile(r"xai-[A-Za-z0-9]{20,}")),
    ("openai-style key", re.compile(r"\bsk-[A-Za-z0-9]{20,}")),
    ("github token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}")),
    ("fal key", re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}:[0-9a-f]{32}\b")),
    ("aws key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
]


def skip(p: Path, exclude_media: bool) -> bool:
    if any(part in SKIP_NAMES for part in p.parts):
        return True
    if p.suffix in SKIP_SUFFIX or p.name.startswith(".env"):
        return True
    if exclude_media and p.suffix.lower() in MEDIA_EXT:
        return True
    return False


def collect(slug: str, exclude_media: bool) -> list[tuple[Path, Path]]:
    """Return (source, kit-relative destination) pairs."""
    items: list[tuple[Path, Path]] = []
    for base, dest_base in [(ROOT / "00-core", Path("00-core")),
                            (ROOT / "playbooks" / slug, Path("playbooks") / slug),
                            (ROOT / "harness", Path("harness"))]:
        for src in sorted(base.rglob("*")):
            if src.is_file() and not skip(src.relative_to(ROOT), exclude_media):
                items.append((src, dest_base / src.relative_to(base)))
    rel_pkg = ROOT / "release" / "package_kit.py"
    if rel_pkg.is_file():
        items.append((rel_pkg, Path("release/package_kit.py")))
    return items


def rewrite_paths(text: str, src: Path, slug: str) -> tuple[str, int]:
    """Replace local absolute paths with portable kit-relative equivalents."""
    count = 0
    pb_tpl = ROOT / "playbooks" / slug / "templates"

    def repl(mo: re.Match) -> str:
        nonlocal count
        raw = mo.group(1)
        p = Path(raw)
        count += 1
        try:
            return str(p.relative_to(ROOT))
        except ValueError:
            pass
        parts = p.parts
        if len(parts) >= 3 and parts[1] == "workspace" and parts[2].startswith("hold-the-light"):
            rest = Path(*parts[3:]) if len(parts) > 3 else Path()
            # cast sheets (sibling project) and environment sheets live in example_project/refs
            if parts[2] == "hold-the-light" or (len(rest.parts) == 1 and rest.name.startswith("env_")):
                rest = Path("refs") / rest
            if rest.parts and rest.parts[0] in ("comfyui", "frontier_stack"):
                # these folders are bundled beside the example project under templates/
                base = "templates"
            else:
                base = "templates/example_project"
            try:
                src.relative_to(pb_tpl)
                base = "../example_project"
                if rest.parts and rest.parts[0] in ("comfyui", "frontier_stack"):
                    base = ".."
                if src.parent == pb_tpl:
                    base = "example_project"
            except ValueError:
                pass
            return str(Path(base) / rest) if str(rest) != "." else base
        return "<LOCAL_PATH>/" + p.name

    return LOCAL_PATH.sub(repl, text), count


def scan_text(text: str, label_path: str) -> list[str]:
    findings = []
    for mo in LOCAL_PATH.finditer(text):
        findings.append(f"{label_path}: local path {mo.group(1)}")
    for label, pat in SECRET_PATTERNS:
        if pat.search(text):
            findings.append(f"{label_path}: possible {label}")
    return findings


FENCE = BT * 3
KIT_README = """# {name} - Builder Kit

Self-contained copy of the {slug} playbook from the agenTi Headmaster architecture.
Local paths and secrets were stripped during packaging.

## Quickstart (Python 3.9+, ffprobe recommended, standard library only)

{fence}bash
# Validate the playbook and run its QA gate on the bundled example project (dry-run is the default)
python3 harness/run_playbook.py {slug} --dry-run

# Or point it at your own project
python3 harness/run_playbook.py {slug} --project /path/to/your-project --dry-run

# QA gate on its own (table; add --json for the JSON report)
python3 playbooks/{slug}/qa_gate.py playbooks/{slug}/templates/example_project
{fence}

## Layout
- 00-core/ - shared relational invariants, stage locks, spend gates
- playbooks/{slug}/ - SKILL.md, manifest.json, qa_gate.py, templates/ (ComfyUI workflows, frontier router, example project)
- harness/run_playbook.py - thin runner, dry-run by default
- release/package_kit.py - repackage this kit
- KIT_MANIFEST.json - file list with SHA-256 hashes

Paid rendering needs a provider key supplied from your own secret store as an environment
variable (FAL_KEY or LTX_API_KEY). No keys are included in this kit.
"""


def canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def kit_files_from_dir(kit: Path) -> list[dict]:
    return [{"path": f.relative_to(kit).as_posix(), "bytes": f.stat().st_size,
             "sha256": hashlib.sha256(f.read_bytes()).hexdigest()}
            for f in sorted(kit.rglob("*")) if f.is_file()]


def kit_files_from_zip(zpath: Path, kit_name: str) -> list[dict]:
    out = []
    with zipfile.ZipFile(zpath) as z:
        for name in sorted(z.namelist()):
            if name.endswith("/"):
                continue
            data = z.read(name)
            rel = name[len(kit_name) + 1:] if name.startswith(kit_name + "/") else name
            out.append({"path": rel, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()})
    return sorted(out, key=lambda d: d["path"])


def make_receipt(kit: Path, kit_name: str, slug: str, manifest: dict, leaks: list[str]) -> dict:
    files = sorted(kit_files_from_dir(kit), key=lambda d: d["path"])
    body = {
        "receipt_type": "headmaster-kit",
        "schema_version": "1.0",
        "kit": kit_name,
        "playbook": slug,
        "version": manifest.get("version"),
        "file_count": len(files),
        "files": files,
        "leak_scan": "clean" if not leaks else "findings",
    }
    body["receipt_sha256"] = hashlib.sha256(canonical(body)).hexdigest()
    return body


def verify_receipt(rpath: Path, kit: Path | None) -> int:
    if not rpath.is_file():
        print(f"error: receipt not found: {rpath.name}", file=sys.stderr)
        return 3
    try:
        rec = json.loads(rpath.read_text())
    except json.JSONDecodeError as e:
        print(f"error: receipt is not valid JSON: {e}", file=sys.stderr)
        return 3
    body = {k: v for k, v in rec.items() if k != "receipt_sha256"}
    self_ok = hashlib.sha256(canonical(body)).hexdigest() == rec.get("receipt_sha256")
    kit_name = rec.get("kit", "")
    if kit is None:
        folder = rpath.parent / kit_name
        zp = rpath.parent / f"{kit_name}.zip"
        kit = folder if folder.is_dir() else zp
    if kit.is_dir():
        files = sorted(kit_files_from_dir(kit), key=lambda d: d["path"])
    elif kit.is_file():
        files = kit_files_from_zip(kit, kit_name)
    else:
        print(f"FAIL kit not found for {kit_name}")
        return 1
    expected = {f["path"]: f["sha256"] for f in rec.get("files", [])}
    actual = {f["path"]: f["sha256"] for f in files}
    changed = sorted(p for p in expected if p in actual and expected[p] != actual[p])
    missing = sorted(p for p in expected if p not in actual)
    extra = sorted(p for p in actual if p not in expected)
    recomputed = dict(body)
    recomputed["files"] = files
    recomputed["file_count"] = len(files)
    files_ok = not (changed or missing or extra) and hashlib.sha256(canonical(recomputed)).hexdigest() == rec.get("receipt_sha256")
    print(f"verify receipt | kit={kit_name} | source={kit.name}")
    print(f"  {'PASS' if self_ok else 'FAIL'} receipt self-hash")
    print(f"  {'PASS' if files_ok else 'FAIL'} kit files match receipt ({len(files)} files)")
    for p in changed:
        print(f"   changed: {p}")
    for p in missing:
        print(f"   missing: {p}")
    for p in extra:
        print(f"   extra: {p}")
    ok = self_ok and files_ok and rec.get("leak_scan") == "clean"
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Package a playbook into a shareable builder kit.")
    ap.add_argument("slug", nargs="?")
    ap.add_argument("--all", action="store_true", help="package every registered playbook")
    ap.add_argument("--verify-receipt", metavar="RECEIPT", help="verify a kit against its receipt")
    ap.add_argument("--kit", help="kit folder or zip to verify (default: beside the receipt)")
    ap.add_argument("--dry-run", action="store_true", help="show what would be packaged; write nothing")
    ap.add_argument("--out", default=str(ROOT / "release" / "kits"), help="output directory")
    ap.add_argument("--no-zip", action="store_true")
    ap.add_argument("--exclude-media", action="store_true", help="leave images/video out of the kit")
    a = ap.parse_args(argv)

    if a.verify_receipt:
        return verify_receipt(Path(a.verify_receipt), Path(a.kit) if a.kit else None)
    if a.all:
        slugs = sorted(p.name for p in (ROOT / "playbooks").iterdir() if (p / "manifest.json").is_file())
        worst = 0
        for s in slugs:
            sub = [s] + [x for x in (argv if argv is not None else sys.argv[1:]) if x != "--all"]
            rc = main(sub)
            worst = max(worst, rc)
        print(f"\npackage_kit --all: {len(slugs)} playbook(s), RESULT: {'PASS' if worst == 0 else 'FAIL'}")
        return worst
    if not a.slug:
        ap.print_usage()
        return 3
    slug = a.slug.strip("/")
    pb = ROOT / "playbooks" / slug
    if not (pb / "manifest.json").is_file():
        print(f"error: no playbook with manifest at playbooks/{slug}", file=sys.stderr)
        return 3
    manifest = json.loads((pb / "manifest.json").read_text())
    items = collect(slug, a.exclude_media)
    kit_name = f"{slug}-kit"
    out_dir = Path(a.out).resolve()
    kit = out_dir / kit_name

    total = sum(s.stat().st_size for s, _ in items)
    rewrites = 0
    plan = []
    leaks: list[str] = []
    for src, dest in items:
        n = 0
        if src.suffix.lower() in TEXT_EXT:
            text = src.read_text(encoding="utf-8", errors="replace")
            text, n = rewrite_paths(text, src, slug)
            leaks += scan_text(text, str(dest))
        rewrites += n
        plan.append((dest, src.stat().st_size, n))

    print(f"package_kit | playbook={slug} | mode={'DRY RUN (nothing written)' if a.dry_run else 'BUILD'}")
    print(f"  kit folder: {kit_name}/ (under the output directory)")
    print(f"  {'destination':72} {'bytes':>9}  rewrites")
    for dest, size, n in plan:
        print(f"  {str(dest):72} {size:>9}  {n if n else ''}")
    print("  + KIT_README.md, KIT_MANIFEST.json (generated)")
    print(f"  {len(plan) + 2} files, {total / 1e6:.1f} MB source, {rewrites} local-path reference(s) to rewrite")

    if a.dry_run:
        print(f"  leak scan after rewrite: {'CLEAN' if not leaks else str(len(leaks)) + ' finding(s)'}")
        for l in leaks:
            print("   ", l)
        print("RESULT:", "PASS" if not leaks else "FAIL")
        return 0 if not leaks else 1

    if kit.exists():
        shutil.rmtree(kit)
    kit.mkdir(parents=True)
    for src, dest in items:
        target = kit / dest
        target.parent.mkdir(parents=True, exist_ok=True)
        if src.suffix.lower() in TEXT_EXT:
            text, _ = rewrite_paths(src.read_text(encoding="utf-8", errors="replace"), src, slug)
            target.write_text(text, encoding="utf-8")
        else:
            shutil.copy2(src, target)
        if src.suffix == ".py":
            target.chmod(0o755)
    (kit / "KIT_README.md").write_text(KIT_README.format(name=manifest.get("name", slug), slug=slug, fence=FENCE))
    leaks = []
    for f in sorted(kit.rglob("*")):
        if f.is_file() and f.suffix.lower() in TEXT_EXT:
            leaks += scan_text(f.read_text(encoding="utf-8", errors="replace"), str(f.relative_to(kit)))
    files = [{"path": str(f.relative_to(kit)), "bytes": f.stat().st_size,
              "sha256": hashlib.sha256(f.read_bytes()).hexdigest()}
             for f in sorted(kit.rglob("*")) if f.is_file()]
    (kit / "KIT_MANIFEST.json").write_text(json.dumps(
        {"kit": kit_name, "playbook": slug, "version": manifest.get("version"), "files": files,
         "leak_scan": "clean" if not leaks else leaks}, indent=2) + "\n")
    print(f"  leak scan: {'CLEAN' if not leaks else str(len(leaks)) + ' finding(s)'}")
    for l in leaks:
        print("   ", l)
    if not a.no_zip:
        zpath = out_dir / f"{kit_name}.zip"
        if zpath.exists():
            zpath.unlink()
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted(kit.rglob("*")):
                if f.is_file():
                    info = zipfile.ZipInfo(str(Path(kit_name) / f.relative_to(kit)), date_time=(1980, 1, 1, 0, 0, 0))
                    info.compress_type = zipfile.ZIP_DEFLATED
                    info.external_attr = (0o755 if f.suffix in (".py", ".sh") else 0o644) << 16
                    z.writestr(info, f.read_bytes())
        print(f"  zip: {zpath.name} ({zpath.stat().st_size / 1e6:.1f} MB)")
    receipt = make_receipt(kit, kit_name, slug, manifest, leaks)
    rpath = out_dir / f"{kit_name}.receipt.json"
    rpath.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    print(f"  receipt: {rpath.name} sha256 {receipt['receipt_sha256']}")
    print("RESULT:", "PASS" if not leaks else "FAIL")
    return 0 if not leaks else 1


if __name__ == "__main__":
    sys.exit(main())
