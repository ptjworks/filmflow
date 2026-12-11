# Hand-off to the filmflow CLI (stage 8)

At stage 8 the plan becomes production input. The agent writes the files that the `filmflow` command line reads; from then on the CLI runs drafts, the budget ledger, quality checks, review pages and the rough cut. The CLI reference is `docs/cli.md` in the filmflow repository (or `filmflow <command> --help`); where it differs from this page, it wins.

## Preconditions

- The `filmflow` CLI is installed: `filmflow --version` prints `filmflow <version>`, and so do `ffmpeg -version` and `ffprobe -version`. If the CLI is missing, ask the person, then install it with `pip install "filmflow @ git+https://github.com/ptjworks/filmflow"` (or `pip install -e .` from a checkout).
- `plan/gates.md` records stages 0–7 as passed, including the animatic.
- Every shot has an approved `keyframes/<id>.png`; every `first_last` shot also has `keyframes/<id>_last.png`.
- Every shot has a reviewed video prompt in `plan/07_video_prompts/video_prompts.md`.

## Steps

1. **Initialise.** In a new film folder, run `filmflow init` first. It creates `filmflow.yaml`, a `manifest.yaml` with an empty shot list, and `keyframes/` and `prompts/video/` if they are missing, and adds `.filmflow/` to `.gitignore`; existing files in `plan/` and `keyframes/` are left alone. It refuses to run if `filmflow.yaml` or `manifest.yaml` already exists, so run it **before** writing the manifest. (From another folder: `filmflow --root <film> …` — the global `--root` goes before the command.)
2. **Leave money settings to the person.** `init` configures only the free `fake` provider and budget caps of `0`. Show the person the brief's budget and ask them to set `budget.total`, `budget.per_run_max` and `budget.currency` (Ark Seedance requires `CNY`) and to add their paid provider (`adapter`, `model`, `api_key_env`, and `prices` taken from the provider's current price page; filmflow has no built-in prices, so every command stops with an error until they are set). You may draft the edit for them to confirm, but never fill in prices from memory. Never write an API key into any file; `api_key_env` names an environment variable.
3. **Write the prompts.** For each shot, write `prompts/video/<id>.txt`: the prompt text only, in one language, no IDs or planning notes. Preflight rejects a prompt that is empty, contains `TODO`, contains a banned term, or mentions a time (such as `6 s`) longer than the shot's `gen_seconds`.
4. **Write the manifest.** Replace the shot list in `manifest.yaml`: one entry per shot, **in shot order** (production order is list order). Set `defaults.provider` to the paid provider's ID once it exists; until then shots use `fake`.
5. **Check.** Run `filmflow preflight --json` and `filmflow run --json` (a dry run without `--live`). Show the person the `total_estimate`, each shot's `estimate` and `blocked` reason, the shot order and every warning on stderr. A `chain` shot shows as blocked until its upstream shot has a selected draft; that is expected.
6. **Stop.** The person decides whether and when to run with `--live`. Everything after the dry run (drafts, review, decisions, upgrades, sound, assembly and finishing) follows the `filmflow-production` skill (`skills/filmflow-production/SKILL.md`).

## Mapping a shot card to a manifest entry

| Shot card | Manifest field | Notes |
|---|---|---|
| `shot_id` | `id` | `[A-Za-z0-9_-]+`, unique |
| short form of `purpose` | `title` | a few words; defaults to the id |
| `mode` | `mode` | `first`, `first_last` or `chain` |
| `first_frame` | `first` | `keyframes/<id>.png` for `first` and `first_last`; write `first: null` for `chain` |
| `last_frame` | `last` | `keyframes/<id>_last.png`; `first_last` only |
| `after` | `after` | `chain` only: an **earlier** shot's ID |
| — | `prompt` | `prompts/video/<id>.txt` |
| `gen_seconds` | `gen_seconds` | within provider limits (Ark Seedance: 4–15 s, whole seconds) |
| `edit_seconds` | `edit_seconds` | length used in the cut; defaults to `gen_seconds` |
| — | `audio` | `false` unless the person wants the model's own audio; voice, music and subtitles stay in post |
| derived | `checks` | `static_camera` for locked-off shots, `faces` when faces are visible, `text_regions` when signs or marks are in frame |
| hero-object or sign positions | `text_regions` | optional `[x, y, w, h]` boxes in 0–1 frame coordinates, compared against the keyframe by QA; without boxes the whole frame is compared |
| `risks`, `fallback_plan` | `note` | one line |

Unknown fields are errors, so do not copy other shot-card keys into the manifest.

Example (an invented shot):

```yaml
version: 1
defaults:
  provider: video        # the paid provider's ID in filmflow.yaml; fake until it exists
  ratio: "16:9"
  audio: false
shots:
  - id: SH010
    title: Glasshouse door opens
    mode: first
    first: keyframes/SH010.png
    prompt: prompts/video/SH010.txt
    gen_seconds: 5
    edit_seconds: 3.5
    checks: [static_camera, text_regions]
    text_regions: [[0.62, 0.18, 0.2, 0.12]]   # the painted sign on the door
    note: "door hinge may warp; fallback: cut to the handle insert"
  - id: SH020
    title: Caretaker steps inside
    mode: chain
    first: null
    after: SH010
    prompt: prompts/video/SH020.txt
    gen_seconds: 6
```

## Choosing the mode

- `first`: the default. One approved first frame, the model animates forward.
- `first_last`: when the shot must land on an exact composition (a reveal, a hand-off frame, a match to the next shot). Expect frame 0 to drift slightly from the given first frame and the last few frames to jump in colour. The CLI drops the trailing frames the adapter declares (for Ark, `first_last_tail_frames` in `filmflow.yaml`, default 3) when it chains from or assembles such a take; still check the tail in the edit and never chain from it by hand.
- `chain`: when the next shot stays in the same room at a similar angle. Write `first: null` and set `after` to an **earlier** shot. The shot starts from the last frame of the upstream shot's **selected** draft, which avoids the small changes in light and props that a fresh keyframe would introduce. The CLI uses the last frame the provider returned; when the provider returned none, or the adapter declares trailing frames to drop (a `first_last` upstream on Seedance), it extracts a frame from the video itself and prints a warning. It cannot run until the upstream draft is selected, so it fixes the production order.

## Production order

`filmflow run` without shot IDs takes the next runnable shot in manifest order. Naming shots out of order, or using `--skip-blocked`, requires `--why "<reason>"`, which is recorded. Keep the manifest in the order you intend to produce.

## Upgrades

After drafts are selected, `filmflow quote` writes a quote for the final resolution. A quote is valid for 24 hours and cannot include a draft that expires within one hour; `filmflow due` lists expiry dates. The upgrade spends only with `filmflow promote --quote <id> --live --yes`, which the person runs or explicitly approves.

## After the hand-off

Production belongs to the `filmflow-production` skill: the spending rule, the draft loop, upgrades and the post-production tools. This skill comes back when a redo needs a new input version (a new keyframe or prompt) or the plan changes; reopen the relevant gate and pass it again before the new input goes to the CLI.
