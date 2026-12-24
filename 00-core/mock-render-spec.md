# Mock-Render Preview Mode & Commit Switch (Core, Layer 1)

Goal: let anyone, from broke to billionaire, see what a render will look like before spending anything on the
full-resolution version. Preview cheap, approve explicitly, then commit.

Applies to media/render playbooks (manifest `"kind": "media"`, e.g. `01-creative-film`). Engineering and
verification playbooks have no render step; asking them for `--mode preview|commit` is refused as bad input.

## Phase 1: preview (`--mode preview`, the default for media playbooks)

| Setting | Preview (mock render) | Commit (full render) |
| --- | --- | --- |
| Denoising steps | early stop at 6-8 (default 8) | full schedule, 30-50 (default 40) |
| Resolution | proxy 512x288 or 640x360 (default 640x360) | 1280x720 or 1920x1080 (default 1080p) |
| Route | local open-weight ComfyUI LTX-2.5 / Wan 2.2 unless paid is opted in | same route rules, spend gate applies |
| Target | about 80% of the final visual look | final look |
| Target cost | about 5% of the full render cost (about $0/clip on a local or rented GPU) | full cost of the chosen tier |

The harness writes a **preview receipt** (`<slug>-preview.receipt.json`) that records, per shot:
`shot`, `seed`, `latent_cache_key`, `denoising_steps`, `resolution`, plus the route, the preview cost estimate,
and the projected commit cost. `latent_cache_key` is a deterministic SHA-256 over the playbook, shot, seed,
proxy settings, and the SHA-256 of the locked still, so a later commit can reuse the cached latent and seed.
The receipt hash covers canonical sorted-key JSON and excludes timestamps and local paths.

The harness itself plans and receipts the preview; it does not call ComfyUI or any paid API. Rendering is
delegated to the playbook's ComfyUI workflows with the proxy settings from the receipt.

A preview receipt starts **unapproved** (`approved_shots: []`). Approval is an explicit human step:

```bash
python3 harness/run_playbook.py 01-creative-film --approve-preview <receipt.json> --approved-shots SH-01,SH-05 --receipt-out <approved.json>
```

## Phase 2: commit (`--mode commit`)

A commit render fires only when all of these hold; otherwise the harness exits `1` before any stage runs:

1. An approved preview receipt is supplied with `--approved-preview <receipt.json>` (alias `--from-preview-receipt`).
2. The receipt hash verifies (no tampering) and the receipt belongs to this playbook and this project.
3. Every shot selected for commit (`--shots`, or every shot with `--all`) is listed in the receipt's `approved_shots`.
   With no selection, the commit covers exactly the approved shots. A shot with no approved preview is refused.
4. The commit cost estimate is within the active spend ceiling ($0.00 by default; paid needs `--allow-paid --max-cost <USD>`).

In `--execute` mode the existing approval rules still apply (`--confirm-spend`, test-small cap).

## Cost-tier reference (estimates, 16 shots at 1080p)

| Tier | Estimated run cost | Notes |
| --- | --- | --- |
| Seedance 2.5 cloud baseline | $34 total, of which Seedance 2.5 is $23.28 (68% of the bill) | per-clip cloud API pricing |
| Kling 4.0 / LTX-2.5 cloud | $12-$15 | cheaper cloud swap |
| ComfyUI LTX-2.5 / Wan 2.2 on local or rented GPU | near $0 per clip | open weights; rented GPU is billed by the hour, not per clip |

For comparison, the harness list-price routing for the bundled example (mixed Kling 4.0 / Seedance 2.5 / LTX-2.5
at 1080p) estimates $34.22. Preview fractions (about 5% of cost, about 80% of look) are design targets, not
measured benchmarks; measure them on your own GPU before quoting them as results.

The preview cost model scales a paid per-shot price by `(preview_steps / full_steps) x (proxy_pixels / full_pixels)`.
Local open-weight routes are $0.00.
