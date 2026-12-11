# filmflow design notes

For contributors. This note explains the rules filmflow is built on, how the parts fit together, and where to make a change. Users want the [workflow](workflow.md) and the [CLI reference](cli.md) instead.

## 1. What filmflow is

A workflow for making short AI films (30 s – 10 min) with a coding agent:

1. **Plan** with an agent skill (`skills/create-storyboard`): brief, script, bible, storyboard, prompts, keyframes, animatic.
2. **Produce** with a command line (`filmflow`): a manifest of shots, preflight checks, a budget ledger, image-to-video submissions, automatic quality checks, review pages, a rough cut, and local post-production tools. A second skill (`skills/filmflow-production`) guides an agent through these stages.
3. **Gate** every paid step behind a human decision.

Audience: solo creators and small teams who use a coding agent (Claude Code, Codex, Gemini CLI, …), cloud image-to-video APIs, and ffmpeg.

## 2. Rules every change keeps

1. **Nothing personal or organisational.** Examples, prompts, test data and docs are written new and invented. No real names, paths, machine names, account or vault names.
2. **Spending is opt-in.** `run` spends only with `--live`; `promote` only with `--live --yes`. Without them a command prints the request and the estimated cost. Payment flags must be spelled in full (`allow_abbrev=False` on every parser). Caps are checked against estimates before a run and again immediately before each submission.
3. **Tests are offline.** They never touch the network and never read API keys; `tests/conftest.py` makes any attempt fail.
4. **No binary media in the repository.** Tests synthesise frames and videos at run time (Pillow, ffmpeg) in a temporary folder. `.gitignore` excludes common media types.
5. **No moderation evasion.** An input rejected by an image filter may be resubmitted byte for byte unchanged, up to `rules.filter_resubmits` times (default 5). Nothing in filmflow alters, re-encodes, adds noise to or resizes an image to get past a filter.
6. **Checks warn, people decide.** QA never rejects, selects or upgrades a take on its own.
7. **Language.** Code, comments, identifiers and CLI messages in English. User-facing docs (`README`, `docs/workflow.md`, `docs/post.md`, `docs/upscaling.md`) also in Simplified Chinese (`*.zh-CN.md`); keep both in step.

## 3. Stages and gates

| # | Stage | Output | Gate (a person must approve) | Spend | Part |
|---|---|---|---|---|---|
| 0 | Brief | length, aspect ratio, taboos, budget | lock | none | skill |
| 1 | Script | script, scene analysis | lock | none | skill |
| 2 | Bible | characters, places, props, style, continuity | lock before any prompt | none | skill |
| 3 | Storyboard | shot cards, hand-off matrix, edit points | lock | none | skill |
| 4 | Image prompts | one prompt per keyframe, languages kept separate | spot check | none | skill |
| 5 | Keyframes | one clean first frame per shot | hands, faces, cause and effect, text, identity | images (small) | skill |
| 6 | Animatic | keyframes + temporary voice, timed | no video budget until it passes | none or small | skill |
| 7 | Video prompts | one prompt per shot, written against the locked keyframe | review | none | skill |
| 8 | Drafts | low-resolution takes, QA report, review page, ledger | per shot: select / redo / post / reject; after the redo limit, change the input | main spend | CLI |
| 9 | Upgrade | final resolution of selected drafts | a person approves a written quote | second spend | CLI |
| 10 | Sound | voice, effects, music (optional) | listen-through | small | documented |
| 11 | Assembly | rough cut with explicit colour tags | cuts and colour | local | CLI |
| 12 | Finishing | grade, seams, lettering; upscaling and lip-sync optional | fix in the edit first; re-generation is capped | only on re-generation | documented |
| 13 | Delivery | subtitles, master, rights notes | final review | none | documented |

The skill hands off to the CLI at stage 8 by writing `manifest.yaml` and `prompts/video/<id>.txt` (`skills/create-storyboard/references/filmflow_handoff.md`).

## 4. Repository layout

```text
README.md, README.zh-CN.md      overview, install, links
docs/workflow.md (+ .zh-CN)     the stages for users
docs/cli.md                     command and file reference
docs/post.md (+ .zh-CN)         post-production by problem
docs/upscaling.md (+ .zh-CN)    fitting an external upscaler
docs/design.md                  this note
.claude-plugin/                 Claude Code plugin and marketplace manifests (the two skills only)
skills/create-storyboard/       the planning skill (derived from an MIT skill by Tate Zhou; see its LICENSE and NOTICE.md)
skills/filmflow-production/     the production skill: stages 8–13 with the CLI
src/filmflow/                   the CLI
  cli.py                        argument parsing, root lookup, locking, dispatch
  config.py                     filmflow.yaml loading, strict YAML, machine ID
  manifest.py                   manifest.yaml and manifest.d/ loading
  project.py, templates/        `init`
  events.py                     event log, replay into state, claims, locks
  preflight.py                  shot states, input checks, requests, caps
  workflow.py                   run, promote, resume, reconciliation, downloads
  money.py                      decisions, quotes, ledger, due dates, status
  providers/                    adapters: base protocol, fake, ark_seedance
  media/                        probe, QA, contact sheets, review pages, assembly
  post/                         local post-production commands; never contact a provider
    common.py                   --out and --force rules, JSON reports, optional imports
    audio/                      align, lipsync, pitch, measure, verify, mix
    video/                      colour and frames commands
    stills/                     still patch and fill
    preview/                    animatic and boards
tests/                          pytest, offline
examples/demo-30s/              an invented three-shot planning package
```

## 5. Project files

A film folder holds the skill's `plan/` (layout in `skills/create-storyboard/assets/production_package_spec.md`), approved `keyframes/`, `prompts/video/`, `filmflow.yaml`, `manifest.yaml` and the CLI's `.filmflow/` runtime folder. The two YAML files are documented field by field in [cli.md](cli.md).

Loading is strict on purpose: unknown keys, duplicate keys and paths that leave the project folder are errors, so a typo cannot silently change what is paid for.

## 6. State: an append-only event log

- Every recording command appends JSON lines to `.filmflow/events/<machine>.jsonl`, flushed and fsynced per event. Each machine writes only its own log; state (takes, decisions, quotes, claims, costs) is rebuilt by replaying every machine's log.
- A per-machine lock file (`.filmflow/.lock.<machine>`, `fcntl.flock`) keeps two processes on one machine from writing at once. One project-level lock (`.filmflow/lock`) is held across the budget check, the intent write and the POST of every live submission, so processes sharing one checkout cannot spend against the same remaining budget at once, whatever their machine IDs. These locks are why the CLI is POSIX-only for now.
- A take is recorded as an *intent* before the request is posted, so a crash between posting and the response leaves a take marked uncertain rather than forgotten; its estimate stays reserved. The intent carries the request's fields and digests of its first frame and content. `resume` adopts a task from the provider's list only when exactly one unclaimed task fits the time window, every request field the listing exposes matches (model, length, resolution, ratio, audio, mode, digests), and the listing is complete: all those fields plus at least one digest. Otherwise the reservation stays and a person runs `resume --assign TAKE TASK` or `--release`.
- `submitted` and `assigned` events embed a copy of the intent. If an intent line is corrupt, replay rebuilds the paid take from that copy (or, for older logs, from the take ID and the manifest) as an *orphan*. `resume --repair` keeps these receipts instead of quarantining them. An orphan counts against the budget, is listed by `status`, cannot itself be decided on, and blocks its shot (no new draft, quote or upgrade) until `resume --assign` confirms its task or `--release` closes it.
- Other corrupt lines block recording until `resume --repair` moves them to a quarantine file. Sync-conflict copies of logs, settings or the manifest also block recording.
- Each decision carries a `decision_id` and `supersedes`: the latest decision on that take the writer had seen. Replay picks the decision nothing supersedes; only between concurrent decisions does it fall back to the timestamp, then the decision ID. A machine with a wrong clock therefore cannot undo a later decision.
- Shots are claimed for 45 minutes during a live run so that other machines skip them.
- **Known limit:** separate copies of a project kept in step by a file-sync tool do not share the lock. With delayed sync, two machines can each spend against a ledger that does not yet show the other's submissions. The docs tell users to run paid submissions from one machine.

## 7. Providers

An adapter (`providers/base.py`) declares `Capabilities` (length range, whole seconds, resolutions, cheap draft resolution, first+last support, whether it returns a last frame, trailing frames to drop from first+last takes, final resolution and draft lifetime for upgrades, maximum tasks in flight; for Ark, `filmflow.yaml` can override the trailing frames as `first_last_tail_frames` and the tasks in flight as `max_in_flight`) and implements `price`, `submit`, `poll`, `list_recent` and `download`. The core never hard-codes one vendor's behaviour.

Provider errors are classified, and the core handles each class the same way for every adapter:

| Category | Handling |
|---|---|
| `filter_image` | resubmit the byte-identical request, up to `rules.filter_resubmits` times (drafts only; `0` stops at the first rejection) |
| `filter_text`, `param` | stop this shot |
| `auth_or_balance` | stop the run |
| `rate` | wait (provider hint, at most 120 s) and retry, up to 5 times |
| `uncertain` | never resubmit; reconcile against the task list (a redirected POST is also `uncertain`) |

To add a provider: write an adapter module in `providers/`, register its `adapter` name in `providers/__init__.py`, read its prices from `filmflow.yaml` if it charges (there is no built-in price table; a missing price is an error that names the provider's price page), and test it offline with the network blocked: request bodies, error classification, response parsing (see the Ark tests in `tests/test_project.py` and `tests/test_review_regressions.py`). Block its network calls in `tests/conftest.py` too. Document its capabilities in `docs/cli.md`.

**Ark transport.** Authenticated API calls go through an opener that never follows redirects: a redirected POST is recorded as `uncertain` and never resubmitted blindly, a redirected GET is a parameter error. The key is checked before use (non-empty, no whitespace or control characters) and kept out of exception chains, CLI output and logs. Result downloads use presigned URLs without an auth header and may follow redirects.

## 8. Money

- Costs are `Decimal` sums. An estimate is computed per request from the prices in `filmflow.yaml`; a settled cost uses the usage the provider reports, when it does. While a task is open it counts at the higher of its estimate and its reported usage.
- A settled charge can exceed its estimate. filmflow keeps the actual charge, warns when it is more than 10% above the estimate, and stops submitting for the rest of the run once the run's costs or the project's costs are over a cap.
- A run is refused if its estimates exceed the per-run cap (`per_run_max`, or a lower `--max-spend`) or the project total minus settled costs and reservations for tasks in flight. `_guard` repeats the check, and verifies that inputs and prices are unchanged, right before every submission.
- Redo limit: `redo` and `reject` decisions together are counted per input fingerprint (keyframes, prompt, settings, provider); at the limit the shot is blocked until its input changes or `--force` is given.
- Upgrades need a quote: valid 24 hours, only for drafts made on this machine with at least one hour of draft life left, one accepted upgrade per item, re-validated against current prices at submission.

## 9. Media and QA

- ffmpeg and ffprobe do all decoding and encoding. Every rendered file carries explicit BT.709 tags, because untagged material can be converted silently during concatenation.
- Downloads are staged and validated before they are recorded. A video must match its `Content-Length` when one is given and pass an ffprobe check; a failed video download stays retryable through `resume`. A provider last frame must decode as an image; a damaged or missing one falls back to local extraction with a warning.
- QA (`media/qa.py`) writes `report.json` and a contact sheet per take and only ever warns: duration, aspect, audio presence, camera drift for `static_camera` shots, first/last-frame similarity, `text_regions` similarity, extracted last frames, loudness.
- `assemble` uses the selected draft's final, else the selected draft, trimmed to the chosen range or `edit_seconds`; shots without a selection become stills of their keyframes, which also makes a silent animatic. 24 fps, the first shot's aspect ratio, generated audio kept.

## 10. Tests

```bash
pip install -e ".[dev]"
pytest
```

The suite runs offline in seconds. It sets `FILMFLOW_MACHINE` so machine IDs are stable, uses the `fake` provider (scriptable outcomes: accept, filter_image, filter_text, rate, lost, failed, param, auth_or_balance) for workflow paths, and synthesises every image and video it needs. A change that adds a flag, a field or a behaviour adds a test and updates `docs/cli.md`.

## 11. Known gaps

- Native Windows is not supported (POSIX file locks); WSL works.
- One paid adapter (`ark_seedance`). Others come as further adapters.
- Sound (stage 10), finishing (12) and delivery (13) are documented, not automated.
