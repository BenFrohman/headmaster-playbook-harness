# Hold the Light v2: Cloud Frontier Multi-Model Router

`render_frontier.py` reads `../shots.json` and sends each locked still to the frontier image-to-video model that suits that shot type. It uses only the Python standard library, so there is nothing to install.

| Model | Used for | Shots | Endpoint |
|---|---|---|---|
| **kling-4.0** | multi-keyframe continuous camera sweeps | SH-01, SH-02, SH-14, SH-16 | fal `kling/v4/image-to-video` |
| **seedance-2.5** | high-motion human / crowd shots | SH-05, SH-08, SH-10, SH-11 | fal `bytedance/seedance-2.5/image-to-video` |
| **ltx-2.5** | audio + video scenes (everything else) | SH-03, SH-04, SH-06, SH-07, SH-09, SH-12, SH-13, SH-15 | fal `lightricks/ltx-2.5/image-to-video/fast`, or LTX API `https://api.ltx.io/v2/image-to-video` (`ltx-2-5-pro`) when only `LTX_API_KEY` is set |

Each request uses the locked still `../v2_shXX.png` as the first frame. The prompt is built from that shot's `motion` text in `shots.json`, plus the shared dark-neo rainy look block and a per-shot audio cue. Audio the models generate is ambience only. The soundtrack (Suno Original Take 1) goes on in the ffmpeg cut.

## Commands
```bash
cd <project_dir>/frontier_stack

# Routing table + cost estimate. Never calls an API and needs no keys.
python3 render_frontier.py --dry-run
python3 render_frontier.py --dry-run --shots SH-01,SH-02
python3 render_frontier.py --dry-run --resolution 720p

# Paid renders (need a key):
python3 render_frontier.py --shots SH-01,SH-05      # small test batch, max 4 shots
python3 render_frontier.py --all --confirm-spend    # all 16, only after the test takes pass review

# Options: --model ltx-2.5|seedance-2.5|kling-4.0 (override routing), --seconds 5, --resolution 1080p
```
`--shots` accepts `SH-01`, `SH01`, `v2_sh01` or `1`.
`--dry-run` also writes `routing_plan.json`, which holds the per-shot route, endpoint, length, estimated cost and full prompt.
Renders are saved to `renders/v2_shXX_<model>.mp4`.

## Safety rails (test small first)
- A paid run with no `--shots` stops and asks for a test batch.
- A paid run of more than 4 shots stops unless you pass both `--all` and `--confirm-spend`.
- If a required key is missing, the script exits before sending anything.
- Generated lengths are clamped to what each model accepts: LTX-2.5 fast starts at 6 s, Seedance 2.5 at 4 s, Kling 4.0 at 3 s. The edit uses about 2 s windows per shot (`../edit_windows.json`), so the extra footage leaves room to pick the best moment.

## Cost estimate (list prices, checked Dec 24, 2026)
| Model | 720p / s | 1080p / s |
|---|---|---|
| LTX-2.5 fast (fal) | $0.09 | $0.13 |
| LTX-2.5 pro (LTX API) | $0.12 | $0.17 |
| Kling 4.0 (fal) | $0.157 | $0.235 |
| Seedance 2.5 (fal) | $0.473 | $1.164 |

Full 16-shot pass at default lengths: about **$34.22 at 1080p** or **$16.92 at 720p** through fal. A 2-shot test (SH-01, SH-02 on Kling) is about $2.35 at 1080p. These are estimates, and the provider's bill is what counts.

## Adding keys to Grok Bot's Vault
1. Get a key: **fal.ai** dashboard, then API Keys (`FAL_KEY`), and/or **LTX API** (`LTX_API_KEY`). `FAL_KEY` alone covers all three models.
2. Ask Grok Bot to save it as a secret named exactly `FAL_KEY` or `LTX_API_KEY`. Grok Bot stores it in the Vault, and it shows up as an environment variable in shell commands. Never paste a key into chat or into a file.
3. Check that the key is visible without printing it:
   ```bash
   python3 render_frontier.py --dry-run | sed -n 2p
   # Keys present: FAL_KEY=yes  LTX_API_KEY=no
   ```
4. Launch a small paid test batch, **after Benjamin approves the spend**:
   ```bash
   python3 render_frontier.py --shots SH-01,SH-05
   ```
5. Review those takes (face match, wardrobe, tungsten scales matte gunmetal and never chrome, fluid motion, Claudia framed as an equal teammate). Only then run `--all --confirm-spend`.

## Status
Dry-run verified on Dec 24, 2026 with no keys present. No API calls have been made and nothing has been spent. The live request code follows each provider's published input schema but has not been exercised against the real APIs yet, so the first paid test batch is also the integration check.
