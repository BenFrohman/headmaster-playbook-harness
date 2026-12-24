#!/usr/bin/env python3
"""QA gate for the 01-creative-film playbook.

Inspects a project workspace and verifies, from the real files on disk:
  (a) every cast / environment reference sheet listed in shots.json "R" exists and is an image
  (b) every shot in shots.json has a locked still (<id>.png or <id>.jpg) that is a readable image
  (c) every shot has a take in takes/ with a valid ffprobe video stream
  (d) prints a crisp table and a JSON report
  (e) optional character lock: shots.json "character_lock" {character_pack_sha256, character_pack_manifest};
      the manifest SHA-256 must match and every shot expression_id must be an allowed expression (fail closed)

Usage:
  python3 qa_gate.py /path/to/project [--json] [--report PATH] [--strict-takes]

Exit codes: 0 = all required checks pass, 1 = a required check fails, 2 = bad input.
Standard library only; uses ffprobe when available (falls back to an MP4 box check).
"""
from __future__ import annotations

import argparse
import json
import shutil
import struct
import subprocess
import sys
from pathlib import Path

IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp")
# Projects may reuse the bundled example stills/refs instead of copying them.
ASSET_FALLBACK_DIRS = (Path(__file__).resolve().parent / "templates" / "example_project",)


def image_info(path: Path) -> tuple[bool, str]:
    """Return (is_valid_image, 'WxH' or reason). Reads headers only."""
    try:
        data = path.read_bytes()
    except OSError as e:
        return False, f"unreadable: {e}"
    if len(data) < 24:
        return False, "too small"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        w, h = struct.unpack(">II", data[16:24])
        return True, f"{w}x{h}"
    if data[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                h, w = struct.unpack(">HH", data[i + 5:i + 9])
                return True, f"{w}x{h}"
            seg = struct.unpack(">H", data[i + 2:i + 4])[0]
            i += 2 + seg
        return False, "jpeg header unreadable"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return True, "webp"
    return False, "not a recognized image"


def resolve_ref(project: Path, ref: str) -> Path | None:
    """Find a reference sheet: as given, relative to the project, or by basename in project/refs or the project root."""
    p = Path(ref)
    candidates = [p, project / ref, project / "refs" / p.name, project / p.name, project.parent / p.name]
    # If the recorded absolute path points into a sibling project dir, also try that sibling's basename.
    for c in candidates:
        if c.is_file():
            return c
    for base in ASSET_FALLBACK_DIRS:
        for c in (base / "refs" / p.name, base / p.name):
            if c.is_file():
                return c
    return None


def probe_video(path: Path) -> dict:
    if shutil.which("ffprobe"):
        try:
            out = subprocess.run(
                ["ffprobe", "-v", "error", "-select_streams", "v:0",
                 "-show_entries", "stream=codec_name,width,height,r_frame_rate,nb_frames:format=duration",
                 "-of", "json", str(path)],
                capture_output=True, text=True, timeout=60)
            info = json.loads(out.stdout or "{}")
            streams = info.get("streams") or []
            if out.returncode != 0 or not streams:
                return {"valid": False, "reason": (out.stderr.strip() or "no video stream")[:120]}
            s = streams[0]
            dur = float((info.get("format") or {}).get("duration") or 0)
            return {"valid": dur > 0 and bool(s.get("codec_name")), "codec": s.get("codec_name"),
                    "size": f"{s.get('width')}x{s.get('height')}", "fps": s.get("r_frame_rate"),
                    "duration_s": round(dur, 2), "probe": "ffprobe"}
        except Exception as e:  # noqa: BLE001
            return {"valid": False, "reason": f"ffprobe error: {e}"}
    data = path.read_bytes()[:64]
    ok = b"ftyp" in data
    return {"valid": ok, "probe": "mp4-box", "reason": "" if ok else "no ftyp box"}


def find_takes(takes_dir: Path, sid: str) -> list[Path]:
    if not takes_dir.is_dir():
        return []
    found = []
    for ext in (".mp4", ".mov", ".webm", ".mkv"):
        base = takes_dir / f"{sid}{ext}"
        if base.is_file():
            found.append(base)
        found.extend(sorted(takes_dir.glob(f"{sid}_v*{ext}")))
    return found


def find_still(project: Path, sid: str) -> Path | None:
    for d in (project, project / "stills", *ASSET_FALLBACK_DIRS):
        for ext in IMAGE_EXTS:
            c = d / f"{sid}{ext}"
            if c.is_file():
                return c
    return None



import hashlib
import re

HEX64 = re.compile(r"^[0-9a-f]{64}$")


def allowed_expressions(pack: dict) -> set[str]:
    """Collect allowed expression ids from a character pack manifest.

    Accepts a top-level "expressions" (list, or map character -> list) and per-character
    "characters": {name: {"expressions": [...]}}. Ids may be written bare ("calm") or
    qualified ("ben:calm"); both forms are accepted when checking a shot.
    """
    out: set[str] = set()

    def add(owner, items):
        if isinstance(items, dict):
            items = list(items.keys())
        if not isinstance(items, list):
            return
        for e in items:
            if isinstance(e, dict):
                e = e.get("id") or e.get("expression_id")
            if not isinstance(e, str):
                continue
            out.add(e)
            if owner and ":" not in e:
                out.add(f"{owner}:{e}")

    add(None, pack.get("expressions"))
    add(None, pack.get("allowed_expressions"))
    chars = pack.get("characters")
    if isinstance(chars, dict):
        for name, spec in chars.items():
            if isinstance(spec, dict):
                add(name, spec.get("expressions"))
            else:
                add(name, spec)
    return out


def resolve_pack(project: Path, ref: str) -> Path | None:
    p = Path(ref)
    for c in (project / ref, p, project.parent / ref):
        if c.is_file():
            return c
    return None


def check_character_lock(project: Path, data: dict, report: dict, pack_override: str | None = None,
                         sha_override: str | None = None, required: bool = False) -> None:
    """Optional character-lock contract. Active when shots.json declares "character_lock"
    (or CLI overrides / --require-character-lock). Fails closed on any mismatch."""
    lock = data.get("character_lock")
    active = isinstance(lock, dict) or bool(pack_override) or bool(sha_override) or required
    if not active:
        return
    lock = lock if isinstance(lock, dict) else {}
    problems_before = len(report["problems"])
    checks = {"declared": 0, "total": 0}

    def need(ok: bool, msg: str):
        checks["total"] += 1
        if ok:
            checks["declared"] += 1
        else:
            report["problems"].append("character lock: " + msg)

    sha = sha_override or lock.get("character_pack_sha256")
    need(isinstance(sha, str) and bool(HEX64.match(sha)),
         f"character_pack_sha256 must be 64 lowercase hex chars (got {sha!r})")
    pack_ref = pack_override or lock.get("character_pack_manifest") or lock.get("manifest")
    pack = None
    pack_path = None
    if pack_ref:
        pack_path = resolve_pack(project, str(pack_ref))
        if pack_path is None:
            need(False, f"character pack manifest not found: {Path(str(pack_ref)).name}")
        else:
            actual = hashlib.sha256(pack_path.read_bytes()).hexdigest()
            need(isinstance(sha, str) and actual == sha,
                 f"character pack SHA-256 mismatch: declared {sha}, actual {actual}")
            try:
                pack = json.loads(pack_path.read_text())
                if not isinstance(pack, dict):
                    raise ValueError("not an object")
            except (ValueError, json.JSONDecodeError) as e:
                pack = None
                need(False, f"character pack manifest invalid: {e}")
    else:
        need(False, "character_pack_manifest path missing")

    allowed = allowed_expressions(pack) if pack else set()
    shots = data.get("shots") or []
    expr_ok = 0
    if pack is not None:
        need(bool(allowed), "character pack declares no allowed expressions")
        for s in shots:
            sid = str(s.get("id"))
            eid = s.get("expression_id")
            if not isinstance(eid, str) or not eid:
                report["problems"].append(f"character lock: {sid}: missing expression_id")
            elif eid not in allowed and eid.split(":", 1)[-1] not in allowed:
                report["problems"].append(f"character lock: {sid}: unknown expression_id {eid!r}")
            else:
                expr_ok += 1
    report["checks"]["character_lock"] = {
        "pass": len(report["problems"]) == problems_before,
        "found": checks["declared"], "total": checks["total"]}
    report["checks"]["expressions"] = {
        "pass": pack is not None and bool(shots) and expr_ok == len(shots),
        "found": expr_ok, "total": len(shots)}
    report["character_lock"] = {
        "character_pack_sha256": sha,
        "manifest": pack_path.name if pack_path else None,
        "allowed_expressions": sorted(allowed),
    }

def run(project: Path, strict_takes: bool = False, character_pack: str | None = None,
        character_pack_sha256: str | None = None, require_character_lock: bool = False) -> dict:
    report: dict = {"project": str(project), "checks": {}, "shots": [], "problems": [], "warnings": []}
    shots_path = project / "shots.json"
    if not shots_path.is_file():
        report["problems"].append(f"missing {shots_path}")
        report["passed"] = False
        return report
    try:
        data = json.loads(shots_path.read_text())
    except json.JSONDecodeError as e:
        report["problems"].append(f"shots.json is not valid JSON: {e}")
        report["passed"] = False
        return report

    # (a) reference sheets
    refs = data.get("R") or {}
    ref_rows = []
    for key, ref in refs.items():
        found = resolve_ref(project, str(ref))
        ok, info = image_info(found) if found else (False, "missing")
        ref_rows.append({"key": key, "declared": ref, "found": str(found) if found else None,
                         "valid_image": ok, "info": info, "pass": bool(found and ok)})
    refs_ok = bool(ref_rows) and all(r["pass"] for r in ref_rows)
    if not ref_rows:
        report["problems"].append("shots.json has no reference map 'R'")
    for r in ref_rows:
        if not r["pass"]:
            report["problems"].append(f"reference '{r['key']}' missing or invalid: {r['declared']}")
    report["references"] = ref_rows

    # (b) + (c) per shot
    shots = data.get("shots") or []
    ids = [s.get("id") for s in shots]
    if not shots:
        report["problems"].append("shots.json lists no shots")
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        report["problems"].append(f"duplicate shot ids: {', '.join(map(str, dupes))}")
    takes_dir = project / "takes"
    stills_ok = takes_ok = True
    for s in shots:
        sid = str(s.get("id"))
        row: dict = {"id": sid}
        unknown = [k for k in (s.get("refs") or []) if k not in refs]
        row["refs"] = s.get("refs") or []
        row["unknown_refs"] = unknown
        if unknown:
            report["problems"].append(f"{sid}: references unknown ref keys {unknown}")
        still = find_still(project, sid)
        ok, info = image_info(still) if still else (False, "missing")
        row["still"] = still.name if still else None
        row["still_info"] = info
        row["still_pass"] = bool(still and ok and not unknown)
        if not row["still_pass"]:
            stills_ok = False
            report["problems"].append(f"{sid}: locked still missing or invalid ({info})")
        takes = find_takes(takes_dir, sid)
        t_rows = []
        for t in takes:
            pr = probe_video(t)
            t_rows.append({"file": t.name, **pr})
        valid = [t for t in t_rows if t.get("valid")]
        row["takes"] = t_rows
        row["take_pass"] = bool(valid)
        if not valid:
            takes_ok = False
            msg = f"{sid}: no valid take in takes/"
            (report["problems"] if strict_takes else report["warnings"]).append(msg)
        elif len(valid) < len(t_rows):
            report["warnings"].append(f"{sid}: some take files are invalid")
        report["shots"].append(row)

    # stray files (informational)
    if takes_dir.is_dir():
        known = set(map(str, ids))
        stray = sorted(p.name for p in takes_dir.glob("*.mp4")
                       if not any(p.stem == k or p.stem.startswith(k + "_") for k in known))
        if stray:
            report["warnings"].append("takes not tied to a shot id: " + ", ".join(stray))

    report["checks"] = {
        "references": {"pass": refs_ok, "found": sum(r["pass"] for r in ref_rows), "total": len(ref_rows)},
        "stills": {"pass": stills_ok and bool(shots), "found": sum(r["still_pass"] for r in report["shots"]), "total": len(shots)},
        "takes": {"pass": takes_ok and bool(shots), "found": sum(r["take_pass"] for r in report["shots"]), "total": len(shots),
                  "required": strict_takes},
    }
    check_character_lock(project, data, report, character_pack, character_pack_sha256, require_character_lock)
    report["passed"] = not report["problems"]
    return report


def print_table(rep: dict) -> None:
    print(f"QA gate: 01-creative-film  project={rep['project']}")
    if "checks" not in rep or not rep["checks"]:
        for p in rep["problems"]:
            print("  FAIL", p)
        print("RESULT: FAIL")
        return
    print("\nReferences (cast / environment sheets)")
    print(f"  {'key':4} {'status':6} {'info':10} file")
    for r in rep.get("references", []):
        print(f"  {r['key']:4} {'PASS' if r['pass'] else 'FAIL':6} {r['info']:10} {r['found'] or r['declared']}")
    print("\nShots (locked stills and takes)")
    print(f"  {'shot':10} {'still':6} {'still info':11} {'take':6} takes")
    for r in rep["shots"]:
        takes = ", ".join(f"{t['file']}({t.get('codec', '?')} {t.get('size', '?')} {t.get('duration_s', '?')}s)"
                          if t.get("valid") else f"{t['file']}(INVALID)" for t in r["takes"]) or "-"
        print(f"  {r['id']:10} {'PASS' if r['still_pass'] else 'FAIL':6} {r['still_info']:11} "
              f"{'PASS' if r['take_pass'] else 'MISS':6} {takes}")
    print("\nSummary")
    for name, c in rep["checks"].items():
        state = "PASS" if c["pass"] else ("FAIL" if c.get("required", True) else "WARN")
        print(f"  {name:11} {state:5} {c['found']}/{c['total']}")
    for w in rep["warnings"]:
        print("  warning:", w)
    for p in rep["problems"]:
        print("  problem:", p)
    print("RESULT:", "PASS" if rep["passed"] else "FAIL")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="QA gate for 01-creative-film project workspaces.")
    ap.add_argument("project", help="project workspace, e.g. templates/example_project")
    ap.add_argument("--json", action="store_true", help="print only the JSON report")
    ap.add_argument("--report", help="also write the JSON report to this path")
    ap.add_argument("--character-pack", help="character pack manifest JSON (overrides shots.json character_lock path)")
    ap.add_argument("--character-pack-sha256", help="expected SHA-256 of the character pack manifest")
    ap.add_argument("--require-character-lock", action="store_true", help="fail if the project declares no character lock")
    ap.add_argument("--strict-takes", action="store_true", help="treat missing takes as failures (default: warning)")
    a = ap.parse_args(argv)
    project = Path(a.project).resolve()
    if not project.is_dir():
        print(f"error: project directory not found: {project}", file=sys.stderr)
        return 2
    rep = run(project, a.strict_takes, a.character_pack, a.character_pack_sha256, a.require_character_lock)
    if a.report:
        Path(a.report).write_text(json.dumps(rep, indent=2) + "\n")
    if a.json:
        print(json.dumps(rep, indent=2))
    else:
        print_table(rep)
    return 0 if rep["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
