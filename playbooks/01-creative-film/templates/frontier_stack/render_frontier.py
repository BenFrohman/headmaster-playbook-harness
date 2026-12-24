#!/usr/bin/env python3
"""agenTi frontier multi-model router for Hold the Light v2.

Reads ../shots.json (locked stills + motion prompts) and routes each shot to a
frontier image-to-video model:

  kling-4.0     multi-keyframe continuous camera sweeps   SH-01, SH-02, SH-14, SH-16
  seedance-2.5  high-motion human / crowd shots           SH-05, SH-08, SH-10, SH-11
  ltx-2.5       everything else (audio + video scenes)    SH-03, SH-04, SH-06, SH-07,
                                                          SH-09, SH-12, SH-13, SH-15

Providers (keys are read from environment variables only, never printed):
  FAL_KEY       fal.ai  -> kling/v4/image-to-video, bytedance/seedance-2.5/image-to-video,
                           lightricks/ltx-2.5/image-to-video/fast
  LTX_API_KEY   LTX API -> https://api.ltx.io/v2/image-to-video (ltx-2-5-pro), used for
                           LTX shots when FAL_KEY is not set

Usage:
  python3 render_frontier.py --dry-run                 # routing table + cost estimate, no API calls
  python3 render_frontier.py --dry-run --shots SH-01,SH-02
  python3 render_frontier.py --shots SH-01,SH-02       # small test batch (max 4 shots)
  python3 render_frontier.py --all --confirm-spend     # full 16-shot batch, only after tests pass

Standard library only.
"""
from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SHOTS_JSON = ROOT / "shots.json"
if not SHOTS_JSON.is_file() and (ROOT / "example_project" / "shots.json").is_file():
    ROOT = ROOT / "example_project"  # bundled layout: templates/{frontier_stack,example_project}
    SHOTS_JSON = ROOT / "shots.json"
OUT_DIR = HERE / "renders"

MAX_TEST_SHOTS = 4  # agenTi film pipeline rule: test small first (<= 4 takes)

KLING_SHOTS = {"SH-01", "SH-02", "SH-14", "SH-16"}
SEEDANCE_SHOTS = {"SH-05", "SH-08", "SH-10", "SH-11"}

LOOK = ("Look: dark neo-future cinematic, heavy volumetric rain, wet obsidian glass and rain-slick asphalt "
        "with ray-traced neon reflections, cool cyan and magenta neon with warm 2700K tungsten accents, "
        "anamorphic lens, shallow depth of field, film grain, path-traced Unreal Engine 5 theatrical quality, "
        "fluid continuous camera motion. Keep faces, wardrobe and environment exactly as in the start image. "
        "No text, no captions, no black frames.")

AUDIO = {
    "SH-01": "Roaring wind, heavy rain hiss, distant traffic hum far below, low thunder.",
    "SH-02": "Rain on water, rushing wind, a deep thunder crack with lightning.",
    "SH-03": "Steady rain on glass and steel, muffled city traffic below, wind tugging at fabric.",
    "SH-04": "Close rain patter, slow breathing, a low distant rumble.",
    "SH-05": "Crowded footsteps splashing, umbrellas rustling, rain roar, city ambience.",
    "SH-06": "Electrical buzzing fading as the grid dies, wind-driven rain, a sharp lightning crack.",
    "SH-07": "Raindrops sizzling into steam, a soft rising electrical hum as the filament ignites, crackling sparks.",
    "SH-08": "Heavy boots splashing through floodwater, rain, a deep pulsing low tone with each step.",
    "SH-09": "Footsteps on wet pavement, rain, soft city ambience.",
    "SH-10": "Two sets of footsteps in step through rain, crowd passing, neon hum.",
    "SH-11": "Wind and rain lashing steel, leather and cloth flapping, distant thunder over the skyline.",
    "SH-12": "Driving rain, slow steady breathing, low wind.",
    "SH-13": "Metallic clicks as scales lock into place, raindrops hissing into steam, a warm electrical shimmer.",
    "SH-14": "Howling wind, rain whipping, lightning cracks, a rising golden energy surge.",
    "SH-15": "Rain easing, soft breeze, calm dawn ambience.",
    "SH-16": "Gentle wind, rain fading, warm rising dawn atmosphere over the city.",
}

# Per-second prices in USD from the providers' public pricing pages (checked Dec 24, 2026).
# Estimates only; the provider's invoice is authoritative.
PRICES = {
    ("kling-4.0", "fal", "720p"): 0.157,
    ("kling-4.0", "fal", "1080p"): 0.235,
    ("kling-4.0", "fal", "4k"): 0.549,
    ("seedance-2.5", "fal", "480p"): 0.2205,
    ("seedance-2.5", "fal", "720p"): 0.4730,
    ("seedance-2.5", "fal", "1080p"): 1.164,
    ("seedance-2.5", "fal", "4k"): 1.840,
    ("ltx-2.5", "fal", "720p"): 0.09,
    ("ltx-2.5", "fal", "1080p"): 0.13,
    ("ltx-2.5", "fal", "1440p"): 0.19,
    ("ltx-2.5", "fal", "2160p"): 0.30,
    ("ltx-2.5", "ltx", "720p"): 0.12,   # ltx-2-5-pro
    ("ltx-2.5", "ltx", "1080p"): 0.17,
    ("ltx-2.5", "ltx", "1440p"): 0.25,
    ("ltx-2.5", "ltx", "2160p"): 0.39,
}

FAL_ENDPOINTS = {
    "kling-4.0": "kling/v4/image-to-video",
    "seedance-2.5": "bytedance/seedance-2.5/image-to-video",
    "ltx-2.5": "lightricks/ltx-2.5/image-to-video/fast",
}
LTX_API_URL = "https://api.ltx.io/v2/image-to-video"
LTX_API_RES = {"720p": "1280x720", "1080p": "1920x1080", "1440p": "2560x1440", "2160p": "3840x2160"}


def shot_label(still_id: str) -> str:
    """v2_sh07 -> SH-07"""
    return "SH-" + still_id.rsplit("sh", 1)[-1]


def route(label: str, force: str | None) -> tuple[str, str]:
    if force:
        return force, "forced by --model"
    if label in KLING_SHOTS:
        return "kling-4.0", "multi-keyframe continuous camera sweep"
    if label in SEEDANCE_SHOTS:
        return "seedance-2.5", "high-motion human / crowd"
    return "ltx-2.5", "audio + video scene"


def provider_for(model: str, fal_key: bool, ltx_key: bool) -> str:
    if model == "ltx-2.5" and ltx_key and not fal_key:
        return "ltx"
    return "fal"


def gen_seconds(model: str, requested: float) -> float:
    """Clamp to each model's allowed durations."""
    if model == "ltx-2.5":  # fal fast: 6,8,...,20
        for d in (6, 8, 10, 12):
            if requested <= d:
                return float(d)
        return 12.0
    if model == "seedance-2.5":  # 4..30
        return float(min(30, max(4, round(requested))))
    return float(min(30, max(3, round(requested))))  # kling 3..30


def load_shots() -> list[dict]:
    data = json.loads(SHOTS_JSON.read_text())
    refs = data.get("R", {})
    out = []
    for s in data["shots"]:
        out.append({
            "label": shot_label(s["id"]),
            "id": s["id"],
            "still": ROOT / (s["id"] + ".png"),
            "refs": [refs.get(k, k) for k in s.get("refs", [])],
            "motion": s["motion"],
        })
    return out


def build_prompt(shot: dict) -> str:
    return (f"Use the provided start image as the first frame. {shot['motion']} {LOOK} "
            f"Audio: {AUDIO.get(shot['label'], 'Rain and city ambience.')}")


def parse_selection(arg: str | None, shots: list[dict]) -> list[dict]:
    if not arg:
        return shots
    wanted = []
    for tok in arg.split(","):
        t = tok.strip().upper().replace("_", "-")
        if not t:
            continue
        if t.startswith("V2-"):
            t = t[3:]
        if t.startswith("SH") and not t.startswith("SH-"):
            t = "SH-" + t[2:]
        if t.isdigit():
            t = "SH-" + t
        if "-" in t:
            head, num = t.split("-", 1)
            t = f"{head}-{num.zfill(2)}"
        wanted.append(t)
    labels = {s["label"] for s in shots}
    bad = [w for w in wanted if w not in labels]
    if bad:
        sys.exit(f"Unknown shot(s): {', '.join(bad)}. Valid: SH-01 .. SH-{len(shots):02d}")
    return [s for s in shots if s["label"] in wanted]


def data_uri(path: Path) -> str:
    mime = mimetypes.guess_type(path.name)[0] or "image/png"
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode()


def http_json(url: str, payload: dict | None, headers: dict, method: str = "POST", timeout: int = 120) -> dict:
    body = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=body, method=method,
                                 headers={"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:500]
        raise RuntimeError(f"HTTP {e.code} from {url.split('?')[0]}: {detail}") from None


def download(url: str, dest: Path) -> None:
    with urllib.request.urlopen(url, timeout=600) as r, open(dest, "wb") as f:
        while chunk := r.read(1 << 20):
            f.write(chunk)


def render_fal(model: str, shot: dict, prompt: str, seconds: float, res: str, key: str, dest: Path) -> None:
    img = data_uri(shot["still"])
    if model == "kling-4.0":
        payload = {"prompt": prompt, "start_image_url": img, "duration": int(seconds),
                   "resolution": res if res in ("720p", "1080p", "4k") else "1080p"}
    elif model == "seedance-2.5":
        payload = {"prompt": prompt, "image_url": img, "duration": str(int(seconds)),
                   "resolution": res if res in ("480p", "720p", "1080p", "4k") else "1080p",
                   "generate_audio": True}
    else:
        payload = {"prompt": prompt, "image_url": img, "duration": int(seconds),
                   "resolution": res if res in ("720p", "1080p", "1440p", "2160p") else "1080p",
                   "aspect_ratio": "16:9", "fps": 24, "generate_audio": True}
    hdr = {"Authorization": f"Key {key}"}
    sub = http_json(f"https://queue.fal.run/{FAL_ENDPOINTS[model]}", payload, hdr)
    status_url, response_url = sub["status_url"], sub["response_url"]
    deadline = time.time() + 1800
    while True:
        st = http_json(status_url, None, hdr, method="GET")
        if st.get("status") == "COMPLETED":
            break
        if st.get("status") in ("FAILED", "ERROR"):
            raise RuntimeError(f"fal job failed: {json.dumps(st)[:400]}")
        if time.time() > deadline:
            raise RuntimeError("fal job timed out after 30 min")
        time.sleep(5)
    result = http_json(response_url, None, hdr, method="GET")
    download(result["video"]["url"], dest)


def render_ltx_api(shot: dict, prompt: str, seconds: float, res: str, key: str, dest: Path) -> None:
    hdr = {"Authorization": f"Bearer {key}"}
    payload = {"image_uri": data_uri(shot["still"]), "prompt": prompt, "model": "ltx-2-5-pro",
               "duration": int(seconds), "resolution": LTX_API_RES.get(res, "1920x1080"),
               "fps": 24, "generate_audio": True}
    job = http_json(LTX_API_URL, payload, hdr)
    jid = job["id"]
    deadline = time.time() + 1800
    while True:
        st = http_json(f"{LTX_API_URL}/{jid}", None, hdr, method="GET")
        status = st.get("status")
        if status == "completed":
            download(st["result"]["video_url"], dest)
            return
        if status in ("failed", "error"):
            raise RuntimeError(f"LTX job failed: {json.dumps(st)[:400]}")
        if time.time() > deadline:
            raise RuntimeError("LTX job timed out after 30 min")
        time.sleep(5)


def usd(x: float) -> str:
    return "$%.2f" % x


def main() -> int:
    ap = argparse.ArgumentParser(description="Route Hold the Light v2 shots to frontier video models.")
    ap.add_argument("--dry-run", action="store_true", help="print routing table and cost estimate; never calls an API")
    ap.add_argument("--shots", help="comma list, e.g. SH-01,SH-02 (also accepts v2_sh01 or 1)")
    ap.add_argument("--all", action="store_true", help=f"allow more than {MAX_TEST_SHOTS} shots (needs --confirm-spend)")
    ap.add_argument("--confirm-spend", action="store_true", help="confirm paid rendering of a full batch")
    ap.add_argument("--model", choices=["ltx-2.5", "seedance-2.5", "kling-4.0"],
                    help="override routing for all selected shots")
    ap.add_argument("--resolution", default="1080p", help="720p, 1080p (default), 1440p/4k where supported")
    ap.add_argument("--seconds", type=float, default=5.0, help="target generated length per shot (default 5)")
    args = ap.parse_args()

    fal_key = bool(os.environ.get("FAL_KEY"))
    ltx_key = bool(os.environ.get("LTX_API_KEY"))

    shots = load_shots()
    selected = parse_selection(args.shots, shots)
    res = args.resolution.lower()

    plan = []
    for s in selected:
        model, why = route(s["label"], args.model)
        prov = provider_for(model, fal_key, ltx_key)
        secs = gen_seconds(model, args.seconds)
        price = PRICES.get((model, prov, res))
        cost = round(price * secs, 3) if price is not None else None
        plan.append({"shot": s["label"], "still": s["still"].name, "still_exists": s["still"].exists(),
                     "model": model, "provider": prov,
                     "endpoint": FAL_ENDPOINTS[model] if prov == "fal" else "api.ltx.io/v2/image-to-video",
                     "reason": why, "seconds": secs, "resolution": res, "est_cost_usd": cost,
                     "prompt": build_prompt(s)})

    print("Hold the Light v2 - frontier routing plan" + ("  [DRY RUN: no API calls]" if args.dry_run else ""))
    print(f"Keys present: FAL_KEY={'yes' if fal_key else 'no'}  LTX_API_KEY={'yes' if ltx_key else 'no'}")
    print()
    hdr = (f"{'Shot':6} {'Still':14} {'OK':3} {'Model':13} {'Provider':8} {'Endpoint':44} "
           f"{'Sec':>4} {'Res':6} {'Est $':>7}  Reason")
    print(hdr)
    print("-" * len(hdr))
    total = 0.0
    for p in plan:
        c = p["est_cost_usd"]
        total += c or 0.0
        cost_s = usd(c) if c is not None else "n/a"
        print(f"{p['shot']:6} {p['still']:14} {'yes' if p['still_exists'] else 'NO':3} {p['model']:13} "
              f"{p['provider']:8} {p['endpoint']:44} {p['seconds']:>4.0f} {p['resolution']:6} {cost_s:>7}  {p['reason']}")
    print("-" * len(hdr))
    by_model: dict[str, int] = {}
    for p in plan:
        by_model[p["model"]] = by_model.get(p["model"], 0) + 1
    print(f"{len(plan)} shot(s): " + ", ".join(f"{m} x{n}" for m, n in sorted(by_model.items()))
          + f" | estimated total {usd(total)} at {res} (list prices, estimate only)")
    missing = [p["still"] for p in plan if not p["still_exists"]]
    if missing:
        print("WARNING missing stills: " + ", ".join(missing))

    if args.dry_run:
        (HERE / "routing_plan.json").write_text(json.dumps(plan, indent=2))
        print(f"Plan written to {HERE / 'routing_plan.json'}")
        return 0

    # ---- paid path ----
    if not args.shots and not args.all:
        print("\nNo --shots given. Pick a small test batch first, e.g. --shots SH-01,SH-05, "
              "or pass --all --confirm-spend.")
        return 2
    if len(plan) > MAX_TEST_SHOTS and not (args.all and args.confirm_spend):
        print(f"\nRefusing to render {len(plan)} shots: test small first (max {MAX_TEST_SHOTS}). "
              "Use --shots SH-01,SH-02 for a test batch, or --all --confirm-spend after the tests pass review.")
        return 2
    need_fal = any(p["provider"] == "fal" for p in plan)
    need_ltx = any(p["provider"] == "ltx" for p in plan)
    if need_fal and not fal_key:
        print("\nFAL_KEY is not set. Add it to Grok Bot's Vault (see README.md). Nothing was sent.")
        return 3
    if need_ltx and not ltx_key:
        print("\nLTX_API_KEY is not set. Nothing was sent.")
        return 3

    OUT_DIR.mkdir(exist_ok=True)
    by_label = {s["label"]: s for s in shots}
    failures = 0
    for p in plan:
        shot = by_label[p["shot"]]
        dest = OUT_DIR / f"{shot['id']}_{p['model']}.mp4"
        print(f"Rendering {p['shot']} on {p['model']} via {p['provider']} -> {dest.name} ...", flush=True)
        try:
            if p["provider"] == "fal":
                render_fal(p["model"], shot, p["prompt"], p["seconds"], res, os.environ["FAL_KEY"], dest)
            else:
                render_ltx_api(shot, p["prompt"], p["seconds"], res, os.environ["LTX_API_KEY"], dest)
            print(f"  saved {dest}")
        except Exception as e:  # keep going, report at the end
            failures += 1
            print(f"  FAILED {p['shot']}: {e}")
    print("Review every take for face match, wardrobe, tungsten-scale material and fluid motion before scaling up.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
