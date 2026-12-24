# Universal Stage-Lock Protocol (Core, Layer 1)

Every multi-stage playbook (films, music videos, animations, image series, research pipelines) locks stages in order.

## The 7 locked stages (creative pipeline)
1. **Story / Song Map** — narrative beats, lyric/timing markers, shot list. **Lock.**
2. **Look** — Frame 0, key frames, reusable look block (lighting, lens, palette, texture, grade). **Lock.**
3. **Stills Board** — cast and environment reference sheets; one still per shot via reference injection. **Lock each still.**
4. **Takes** — model chosen by shot type (lip-sync/performance: MiniMax H3; motion/action/camera: Wan, LTX, Seedance, Kling). Drafts first, review before scaling.
5. **Review Loops** — audit every take for face match, timing, continuity; regenerate drift.
6. **Cut with Shot Numbers** — assemble selected takes in order with tracked shot numbers (`ffmpeg`).
7. **Post + Delivery** — final assembly, audio sync, export, sharing prep.

## Non-negotiable rules
- **Never skip or unlock a stage early.** A stage unlocks only when its lock artifact exists and its QA check passes.
- **Always inject the original ID/look sheets.** Every still and take references the original cast, prop, and environment sheets plus the locked look block.
- **Never feed a prior generation's output back in as a character reference.** Outputs may be start frames for motion, never identity references.
- **Test small first.** Validate with at most 6 stills or 4 takes before any batch run.
- **Prefer open-source tools.** ComfyUI workflows (Wan 2.2, LTX-2.5, MiniMax H3) and `ffmpeg` for assembly.
- **Record locks.** Keep lock state in the project (e.g. `shots.json`, locked stills) so the QA gate can check it independently.

## Machine-checkable mapping (used by `qa_gate.py`)
| Stage | Lock artifact checked |
| --- | --- |
| 2–3 Look / reference sheets | every path in `shots.json` → `R` resolves to an image |
| 3 Stills Board | every `shots[].id` has `<id>.png` (or `.jpg`) |
| 4 Takes | every `shots[].id` has a take in `takes/` with a valid `ffprobe` video stream |
