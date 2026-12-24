---
name: 01-creative-film
description: Use when producing music videos, films, animations, or image series to enforce the locked 7-stage agenTi consistency pipeline with multi-model takes and an independent QA gate.
---

# 01-creative-film — Locked 7-Stage Creative Pipeline

Inherits `../../00-core/` (relational invariants, stage locks, spend gates). Contract: `manifest.json`. Check: `qa_gate.py`.

## Stages (lock each before proceeding)
1. **Story / Song Map** — narrative beats, lyrics/timing markers, shot list (`shots.json`). **Lock.**
2. **Look** — Frame 0, key frames, reusable look block (lighting, lens, palette, texture, grading). **Lock.**
3. **Stills Board** — cast/prop/environment reference sheets; one still per shot using reference injection. **Lock each still.**
4. **Takes** — pick the model by shot type:
   - Lip-sync / sung performance: MiniMax H3
   - Keyframe-pinned camera sweeps: Kling 4.0 or Grok Imagine keyframe pinning
   - High-motion humans / crowds / physics: Seedance 2.5
   - Audio+video scenes, open weights: LTX-2.5
   - Open-weight motion: Wan 2.2 A14B
   - Generate a pilot of ≤4 takes first, then review before scaling.
5. **Review Loops** — audit every take for face match, timing, continuity; regenerate drift.
6. **Cut with Shot Numbers** — assemble selected takes in sequence with tracked shot numbers (`ffmpeg`), beat-locked cuts.
7. **Post + Delivery** — final assembly, audio sync, export, sharing prep (draft posts, package workflows/skills/prompts).

## Non-negotiable rules
- Never skip or unlock stages early.
- Always inject original ID/look sheets and the locked look block. Never feed a previous generation's output back in as a character reference.
- Test small first: ≤6 stills or ≤4 takes before batch runs.
- Dry-run cost estimate before any paid render; spend gates apply.
- Prefer open-source tools (ComfyUI + `ffmpeg`).

## Commands
```bash
python3 harness/run_playbook.py 01-creative-film --project <project_dir> --dry-run
python3 playbooks/01-creative-film/qa_gate.py <project_dir> --json
python3 playbooks/01-creative-film/templates/frontier_stack/render_frontier.py --dry-run   # run from a copy beside the project
```

## Templates
- `templates/comfyui/agenti_ltx25_workflow.json` — LTX-2.5 image-to-video + synced audio
- `templates/comfyui/agenti_ltx25_flf2v_workflow.json` — LTX-2.5 first/last-frame pinning
- `templates/comfyui/agenti_wan22_i2v_workflow.json` — Wan 2.2 A14B image-to-video
- `templates/frontier_stack/render_frontier.py` — Kling 4.0 / Seedance 2.5 / LTX-2.5 router (dry-run, ≤4 test guard)
- `templates/example_project/` — Hold the Light v2 shot list, locked stills, and reference sheets
