# Headmaster Playbook & Harness Conveyor Belt

Repository: [BenFrohman/headmaster-playbook-harness](https://github.com/BenFrohman/headmaster-playbook-harness) (MIT).

One shared core, one four-file contract per playbook, one thin harness, one release packager.
Any bot can pick up any playbook cold and run it the same way: dry-run first, **$0.00 per run by default**.

MIT License. Author: Benjamin Stanley Frohman. Python 3.9+, standard library only.

## The four layers

| Layer | Folder | What lives here | Why |
| --- | --- | --- | --- |
| 1. Core invariants | `00-core/` | `relational-invariants.md`, `stage-locks.md`, `spend-gates.md`, `mock-render-spec.md` | Written once, inherited by every playbook and bot |
| 2. Standardized playbooks | `playbooks/<slug>/` | `SKILL.md`, `manifest.json`, `qa_gate.py`, `templates/` | Same four-file contract everywhere, so handoffs never drift |
| 3. Execution harness | `harness/run_playbook.py`, `harness/scaffold_playbook.py` | Loads core + manifest, enforces the spend gate, runs the QA gate, plans preview/commit renders, scaffolds new playbooks | No ad-hoc scripts, no surprise spend |
| 4. Builder distribution | `release/package_kit.py` | Packages one or every playbook into self-contained kits with deterministic SHA-256 receipts | Turns a locked playbook into a shareable open-source kit |

Flow: **Brief -> Core invariants -> Manifest + dry-run -> Spend gate ($0.00 default) -> QA gate -> Preview (media) -> Approve -> Commit -> Public kit.**

## $0.00 cost philosophy

Everyone from broke to billionaire should be able to run these tools. The harness default ceiling is
`default_max_cost_usd = 0.0`: media playbooks are costed on their local open-weight route (ComfyUI LTX-2.5 / Wan 2.2)
and engineering/verification playbooks run on standard-library Python. Paid cloud routing is an explicit opt-in,
`--allow-paid --max-cost <USD>`. If the estimated run cost exceeds the active ceiling, the harness exits `1`
before any stage runs. See `00-core/spend-gates.md`.

## Mock-render preview and commit switch

Media playbooks default to `--mode preview`: a mock render at 6-8 denoising steps and proxy 512x288 or 640x360,
with a per-shot cached latent key and seed written to a preview receipt. The design target is about 80% of the
final look at about 5% of the cost (about $0/clip on a local or rented GPU). `--mode commit` fires full-resolution
renders only with an approved preview receipt (`--approved-preview <receipt.json>`), and fails closed (exit `1`)
when a shot has no approved preview or the estimate exceeds the active ceiling. See `00-core/mock-render-spec.md`.

Cost-tier reference (estimates, 16 shots at 1080p): Seedance 2.5 cloud baseline $34, of which Seedance 2.5 is
$23.28 (68%); Kling 4.0 / LTX-2.5 cloud $12-$15; ComfyUI LTX-2.5 / Wan 2.2 on a local or rented GPU near $0 per clip.

## Registered playbooks

| Folder | Playbook | Specialist bot | Upstream repo | Local run cost |
| --- | --- | --- | --- | --- |
| `01-creative-film` | agenTi Locked 7-Stage Creative Film Pipeline | agenTi | bundled (open-weight ComfyUI LTX-2.5 / Wan 2.2) | $0.00 |
| `02-token-budget-autopilot` | Token-Budget Autopilot (GBS Playbook 01) | Sven | [BenFrohman/token-budget-autopilot](https://github.com/BenFrohman/token-budget-autopilot) | $0.00 |
| `03-prototype-to-shipped-repo` | Prototype to Shipped Repo (GBS Playbook 02) | Sven | [BenFrohman/prototype-to-shipped-repo](https://github.com/BenFrohman/prototype-to-shipped-repo) | $0.00 |
| `04-truth-gate-kit` | Executable Truth-Gate Verification Kit (GBS Playbook 03) | Sven | [BenFrohman/truth-gate-kit](https://github.com/BenFrohman/truth-gate-kit) | $0.00 |
| `05-x-carousel-publisher` | X Carousel & Reply-Chain Publisher (GBS Playbook 04) | Sven | [BenFrohman/x-carousel-publisher](https://github.com/BenFrohman/x-carousel-publisher) | $0.00 |
| `06-x-draft-queue` | Daily X Draft Queue (GBS Playbook 07) | Sven | [BenFrohman/x-draft-queue](https://github.com/BenFrohman/x-draft-queue) | $0.00 |
| `07-relational-invariants` | Relational Invariants Playbook (GBS Playbook 08) | Sven | [BenFrohman/relational-invariants-playbook](https://github.com/BenFrohman/relational-invariants-playbook) | $0.00 |
| `08-dual-sieve-verifier` | Dual-Sieve Verifier (GBS Playbook 09) | Dual-Sieve Verifier | [BenFrohman/dual-sieve-verifier](https://github.com/BenFrohman/dual-sieve-verifier) | $0.00 |

Folder numbers are conveyor slots, not GBS playbook numbers; each manifest records its `gbs_label`.
GBS Playbooks 05 (Grok Bot Field Guide) and 06 (X Card Deck Studio) are not registered yet; add them with the scaffolder.

Honesty lock: `HodgeDualSieve.lean` in BenFrohman/Hodge-Dual-Sieve is a placeholder skeleton, so
`08-dual-sieve-verifier` records its formal status as `SCAFFOLD_ONLY`, and its QA gate fails if a skeleton is
marked formally verified.

## 30-second offline quickstart

```bash
git clone https://github.com/BenFrohman/headmaster-playbook-harness
cd headmaster-playbook-harness
bash examples/dry_run.sh
```

Or step by step:

```bash
# Validate and dry-run every registered playbook
python3 harness/run_playbook.py --all --dry-run

# One playbook (dry-run is the default; media playbooks preview by default)
python3 harness/run_playbook.py 01-creative-film --dry-run
python3 harness/run_playbook.py 08-dual-sieve-verifier --dry-run

# Preview -> approve -> commit (media)
python3 harness/run_playbook.py 01-creative-film --mode preview --receipt-out preview.json
python3 harness/run_playbook.py 01-creative-film --approve-preview preview.json --approved-shots SH-01,SH-03 --receipt-out approved.json
python3 harness/run_playbook.py 01-creative-film --mode commit --approved-preview approved.json --dry-run

# Paid cloud is opt-in only
python3 harness/run_playbook.py 01-creative-film --mode commit --approved-preview approved.json --allow-paid --max-cost 40 --dry-run

# Package kits and verify receipts
python3 release/package_kit.py --all
python3 release/package_kit.py --verify-receipt release/kits/01-creative-film-kit.receipt.json
```

## Character-pack SHA-256 QA lock (01-creative-film)

`playbooks/01-creative-film/qa_gate.py` supports an optional character-lock contract so a locked cast keeps the
same identity sheets and expressions across builds. A project opts in by adding a `character_lock` block to its
`shots.json` and an `expression_id` to every shot:

```json
"character_lock": {
  "character_pack_sha256": "<64 lowercase hex chars: SHA-256 of the character pack manifest file>",
  "character_pack_manifest": "example_character_pack.json"
}
```

When the lock is active, the QA gate fails closed (exit `1`) if:

- `character_pack_sha256` is missing or not 64 lowercase hex characters;
- the character pack manifest is missing, or its SHA-256 does not equal `character_pack_sha256`;
- the pack declares no allowed expressions (top-level `expressions`, or `characters.<name>.expressions`);
- any shot has no `expression_id`, or an `expression_id` that is not an allowed expression (bare `calm` or qualified `anchor_a:calm`).

`--character-pack PATH` and `--character-pack-sha256 HEX` override the paths in `shots.json`, and
`--require-character-lock` fails a project that declares no lock. Projects without a lock behave as before.
Because the harness runs this QA gate, a failed lock also fails `run_playbook.py` for that project.

```bash
python3 playbooks/01-creative-film/qa_gate.py playbooks/01-creative-film/templates/character_pack/example_project
```

The bundled example pack is synthetic: it contains sheet hashes of placeholder strings and expression lists,
with no images or personal likeness photos. The example project reuses the bundled example stills and reference
sheets. agenTi's v4 "The Baton" pack manifest uses `sheets` and `source_anchors` hash maps and does not yet list
expressions, so add an `expressions` list (or per-character `expressions`) before locking `expression_id`s against it.

## Add a new playbook in one command

```bash
python3 harness/scaffold_playbook.py 09-my-playbook --title "My Playbook" --bot "My Bot"
python3 harness/run_playbook.py 09-my-playbook --dry-run
python3 release/package_kit.py 09-my-playbook
```

## Tests

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```

Unit tests (`PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v`): 52 tests, 52 passed, 0 failed, 0 skipped, verified on Python 3.9, 3.12 and 3.13.

## Safety defaults

- Dry-run unless you pass `--execute`; the $0.00 spend gate runs before any stage.
- Commit renders need an approved preview receipt.
- Secrets are read only from environment variables. Nothing is printed, logged, or packaged.
- Kits strip local paths and scan for leaks; receipts are deterministic (no timestamps, no local paths).
