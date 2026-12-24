#!/usr/bin/env python3
"""Build the agenTi Hold the Light v2 ComfyUI workflows from the official Comfy-Org templates.

Outputs (same folder):
  agenti_ltx25_workflow.json        LTX-2.5 Distilled I2V + audio, preloaded with v2_sh01
  agenti_ltx25_flf2v_workflow.json  LTX-2.5 first/last-frame variant (optional keyframe pinning)
  agenti_wan22_i2v_workflow.json    Wan 2.2 A14B I2V (silent motion fallback), preloaded with v2_sh01
  shot_prompts.json                 Per-shot first frame, motion prompt + look block, audio cue
"""
import json, copy, os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TPL = os.path.join(HERE, "official_templates")

LOOK = ("Look: dark neo-future cinematic, heavy volumetric rain, wet obsidian glass and rain-slick asphalt with "
        "ray-traced neon reflections, cool cyan and magenta neon with warm 2700K tungsten accents, anamorphic lens, "
        "shallow depth of field, film grain, path-traced Unreal Engine 5 theatrical quality, fluid continuous camera motion.")
TAIL = "Keep the faces, wardrobe and environment exactly as in the start image. No text, no captions, no black frames."

AUDIO = {
    "v2_sh01": "Roaring wind, heavy rain hiss, distant traffic hum far below, low thunder.",
    "v2_sh02": "Rain on water, rushing wind, a deep thunder crack with lightning.",
    "v2_sh03": "Steady rain on glass and steel, muffled city traffic below, wind tugging at fabric.",
    "v2_sh04": "Close rain patter, slow breathing, a low distant rumble.",
    "v2_sh05": "Crowded footsteps splashing, umbrellas rustling, rain roar, city ambience.",
    "v2_sh06": "Electrical buzzing fading as the grid dies, wind-driven rain, a sharp lightning crack.",
    "v2_sh07": "Raindrops sizzling into steam, a soft rising electrical hum as the filament ignites, crackling sparks.",
    "v2_sh08": "Heavy boots splashing through floodwater, rain, a deep pulsing low tone with each step.",
    "v2_sh09": "Footsteps on wet pavement, rain, soft city ambience.",
    "v2_sh10": "Two sets of footsteps in step through rain, crowd passing, neon hum.",
    "v2_sh11": "Wind and rain lashing steel, leather and cloth flapping, distant thunder over the skyline.",
    "v2_sh12": "Driving rain, slow steady breathing, low wind.",
    "v2_sh13": "Metallic clicks as scales lock into place, raindrops hissing into steam, a warm electrical shimmer.",
    "v2_sh14": "Howling wind, rain whipping, lightning cracks, a rising golden energy surge.",
    "v2_sh15": "Rain easing, soft breeze, calm dawn ambience.",
    "v2_sh16": "Gentle wind, rain fading, birds and a warm rising dawn atmosphere over the city.",
}

shots = json.load(open(os.path.join(ROOT, "shots.json")))
manifest = {"look_block": LOOK, "references": shots["R"], "shots": []}
for s in shots["shots"]:
    prompt = f"Use the provided start image as the first frame. {s['motion']} {LOOK} Audio: {AUDIO[s['id']]} {TAIL}"
    manifest["shots"].append({
        "id": s["id"],
        "first_frame": f"{s['id']}.png",
        "first_frame_path": os.path.join(ROOT, f"{s['id']}.png"),
        "refs": [shots["R"][k] for k in s["refs"]],
        "motion": s["motion"],
        "audio": AUDIO[s["id"]],
        "prompt": prompt,
    })
json.dump(manifest, open(os.path.join(HERE, "shot_prompts.json"), "w"), indent=2, ensure_ascii=False)
first = manifest["shots"][0]

def note(nid, title, text, pos, size=(420, 380)):
    return {"id": nid, "type": "MarkdownNote", "pos": pos, "size": list(size), "flags": {}, "order": 0,
            "mode": 0, "inputs": [], "outputs": [], "title": title,
            "properties": {"Node name for S&R": "MarkdownNote"}, "widgets_values": [text]}

USAGE = """## agenTi - Hold the Light v2 (dark neo rainy Austin / Tokyo)

1. Copy `../example_project/v2_sh01.png` ... `v2_sh16.png` into `ComfyUI/input/`.
2. In **Load First Frame**, pick the shot still (starts on `v2_sh01.png`).
3. Paste that shot's `prompt` from `shot_prompts.json` into the prompt box.
4. Queue. Output: `ComfyUI/output/video/hold_the_light_v2/<shot>_*.mp4` (video + synced audio).

Test small first: render 2-4 shots, review for face/wardrobe drift and motion, then batch the rest.
See README.md for model downloads (32 GB INT8 ConvRot vs 48-80 GB BF16)."""

# ---------- LTX-2.5 I2V ----------
w = json.load(open(os.path.join(TPL, "video_ltx2_5_i2v.json")))
for n in w["nodes"]:
    if n["type"] == "LoadImage":
        n["widgets_values"] = [first["first_frame"], "image"]
        n["title"] = "Load First Frame (v2_shXX.png)"
    elif n["type"] == "SaveVideo":
        n["widgets_values"][0] = "video/hold_the_light_v2/v2_sh01"
        n["title"] = "Save Video + Audio"
    elif n["type"].startswith("6e397a2b"):
        wv = n["widgets_values"]
        wv[0] = first["prompt"]
        wv[1] = False   # prompt_enhance off (needs optional 5 GB enhancer)
        wv[2] = 5       # duration seconds
        wv[6] = 24      # fps
        n["title"] = "Image to Video (LTX-2.5 Distilled) - Hold the Light v2"
        n["properties"]["agenti_shot"] = "v2_sh01"
w["nodes"].append(note(900, "agenTi: How to run Hold the Light v2", USAGE, [1420, 7100]))
w["last_node_id"] = max(w["last_node_id"], 900)
w.setdefault("extra", {})["agenti"] = {"project": "Hold the Light v2", "shot_prompts": "shot_prompts.json", "pipeline": "agenTi locked 7-stage"}
json.dump(w, open(os.path.join(HERE, "agenti_ltx25_workflow.json"), "w"), indent=2, ensure_ascii=False)

# ---------- LTX-2.5 FLF2V (optional) ----------
f = json.load(open(os.path.join(TPL, "video_ltx2_5_flf2v.json")))
loads = [n for n in f["nodes"] if n["type"] == "LoadImage"]
loads.sort(key=lambda n: 0 if "first" in (n.get("title") or "").lower() else 1)
for i, n in enumerate(loads[:2]):
    n["widgets_values"] = [first["first_frame"] if i == 0 else "v2_sh02.png", "image"]
for n in f["nodes"]:
    if n["type"] == "SaveVideo":
        n["widgets_values"][0] = "video/hold_the_light_v2/flf2v"
json.dump(f, open(os.path.join(HERE, "agenti_ltx25_flf2v_workflow.json"), "w"), indent=2, ensure_ascii=False)

# ---------- Wan 2.2 I2V ----------
wan = json.load(open(os.path.join(TPL, "video_wan2_2_14B_i2v.json")))
for n in wan["nodes"]:
    if n["type"] == "LoadImage":
        n["widgets_values"] = [first["first_frame"], "image"]
        n["title"] = "Load First Frame (v2_shXX.png)"
    elif n["type"] == "SaveVideo":
        n["widgets_values"][0] = "video/hold_the_light_v2/wan22_v2_sh01"
    elif n["type"].startswith("84e2cf3f"):
        wv = n["widgets_values"]
        # subgraph widget order: prompt, width, height, duration(s), seed, models...
        wv[0] = f"{first['motion']} {LOOK} {TAIL}"
        wv[1], wv[2] = 1280, 720
        wv[3] = 5
        n["title"] = "Image to Video (Wan2.2 A14B) - Hold the Light v2"
wan["nodes"].append(note(901, "agenTi: Wan 2.2 fallback", USAGE.replace("video + synced audio", "silent video; Wan 2.2 I2V has no audio"), [200, 1100]))
wan["last_node_id"] = max(wan.get("last_node_id", 0), 901)
json.dump(wan, open(os.path.join(HERE, "agenti_wan22_i2v_workflow.json"), "w"), indent=2, ensure_ascii=False)
print("built")
