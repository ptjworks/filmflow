# The filmflow workflow

filmflow splits a short AI film (30 s – 10 min) into 14 stages. An agent plans with the `create-storyboard` skill, the `filmflow` command line produces (with the agent following the `filmflow-production` skill), and a person approves every step before the next one starts. Money is spent in three places only, and never before the step that needs it has been approved.

## At a glance

```text
PLAN   agent + skills/create-storyboard                        spend
  [0 Brief] -> [1 Script] -> [2 Bible] -> [3 Storyboard]       none
    -> [4 Image prompts] -> [5 Keyframes]                      images (small)
    -> [6 Animatic]                                            none or small
  ===== the video budget opens only after the animatic passes =====
    -> [7 Video prompts] -> hand-off: manifest.yaml + prompts/video/

PRODUCE   filmflow CLI + skills/filmflow-production
  [8 Drafts] -> [9 Upgrade]                                    main spend, then a quoted second spend

FINISH   people, an editor, filmflow's post-production tools
  [10 Sound] -> [11 Assembly] -> [12 Finishing] -> [13 Delivery]

Every arrow is a gate: a person approves before the next stage starts.
```

## Who does what

- **The skill** (an agent following `skills/create-storyboard/SKILL.md`): stages 0–7 and the hand-off. It writes text files, generates images once a person has approved the prompts, and never spends on video. It records each approval in `plan/gates.md`.
- **The CLI** (`filmflow`): stages 8, 9 and 11. It checks the manifest, estimates cost, keeps a budget ledger, submits image-to-video jobs, runs automatic quality checks, builds review pages and a rough cut. Its local [post-production tools](post.md) help at stages 6 and 10–12 and never spend. Every paid command needs `--live` (upgrades need `--live --yes`); without it the command is a dry run that prints the request and the estimated cost. All commands and files are in [cli.md](cli.md).
- **The production skill** (an agent following [`skills/filmflow-production/SKILL.md`](../skills/filmflow-production/SKILL.md)): stages 8–13 with the CLI. It shows every dry-run estimate and runs nothing with `--live` without the person's approval for that run, reviews takes with them, and maps each finishing problem to a post-production command.
- **A person**: every gate. They lock the plan, review keyframes, watch the animatic, choose takes, approve quotes, listen to the sound and sign off the cut. Checks warn; people decide.

## Stages

| # | Stage | Produces | Gate (a person) | Spend | Who |
|---|---|---|---|---|---|
| 0 | Brief | length, aspect ratio, tone, taboos, budget | lock | none | skill |
| 1 | Script | script, scene and beat analysis | lock | none | skill |
| 2 | Bible | characters, places, props (hero objects marked), style, continuity | lock before any prompt | none | skill |
| 3 | Storyboard | shot list, shot cards, hand-off matrix, edit boundaries, risks | lock | none | skill |
| 4 | Image prompts | reference-sheet prompts, one first-frame prompt per shot; one language per file | spot check | none | skill |
| 5 | Keyframes | reference sheets, one clean first frame per shot in `keyframes/` | hands, faces, cause and effect, stray text, identity | images (small) | skill + person |
| 6 | Animatic | keyframes held for their edit length, cut against a temporary voice | no video budget until it passes | none or small | skill + person |
| 7 | Video prompts | one prompt per shot, written against its locked keyframe | review | none | skill |
| 8 | Drafts | low-resolution takes, QA report, review page, ledger | per shot: select / redo / post / reject; after the redo limit, change the input | main spend | CLI + person |
| 9 | Upgrade | final resolution of the selected drafts | a person confirms a written quote | second spend | CLI + person |
| 10 | Sound | voice, effects, music (optional) | listen-through | small | person, CLI post tools |
| 11 | Assembly | rough cut with explicit colour tags | cuts and colour | local | CLI + person |
| 12 | Finishing | grade, seams, lettering; upscaling and lip-sync optional | fix in the edit first; re-generation is capped | only on re-generation | person, CLI post tools, an upscaler |
| 13 | Delivery | subtitles as a separate layer, master file, rights notes | final review | none | person |

### Plan (stages 0–7)

Start a film folder with the skill's scaffold script (path shown from a filmflow checkout), then work through the stages with your agent:

```bash
python3 skills/create-storyboard/scripts/create_storyboard_package.py my-film --root . --duration 30s --aspect 16:9
```

- **0–3** are text only. The storyboard is where most of the film is decided: one shot per generation, each with a clear action start and end, and a designed hand-off to the next shot.
- **4–5** produce images. Reference sheets come first (characters, places, every recurring "hero" object), then one first frame per shot. Each frame is checked before it is approved: anatomy, faces, direction, cause and effect, stray text, identity against the sheets.
- **6** is the cheapest place to fix the film. The approved keyframes play for their planned length against a temporary voice. If the story does not work here, no video take will save it. Any editor or a short ffmpeg command builds it; once a manifest exists, `filmflow animatic` builds it from the keyframes and the temporary voice, and `filmflow boards` draws one review board per shot.
- **7** comes after the animatic on purpose: each video prompt describes motion from a frame that exists.

At the hand-off, in a new project, the agent first runs `filmflow init`. It creates `filmflow.yaml` and a `manifest.yaml` with an empty shot list, and refuses to run if either file already exists, so it comes before the manifest is written. The agent then writes one `prompts/video/<id>.txt` per shot, replaces the empty shot list in `manifest.yaml`, and shows a dry-run estimate. `init` sets up only the free `fake` provider and budget caps of `0`: you set `budget.total` and `budget.per_run_max` and add your paid provider in `filmflow.yaml`. The agent does not run anything with `--live`. From here on it follows the [`filmflow-production` skill](../skills/filmflow-production/SKILL.md).

### Produce (stages 8–9)

- `filmflow run --live` makes a draft of the next shot in manifest order at the provider's cheapest draft resolution. Going out of order needs `--why`, which is recorded. One paid take at a time is the default; `--next N` runs more.
- Each finished take gets an automatic QA report (warnings only; `filmflow qa <take-id>` re-runs it).
- Then a person reviews: `filmflow review` builds a static HTML page for the shots awaiting a decision, with each take's video, contact sheet, QA warnings and the `decide` commands to copy. Watch the takes, not only the warnings.
- The person decides with `filmflow decide`: `select` (into the cut, optionally trimmed), `redo`, `post` (keep it for work outside filmflow) or `reject`. After the redo limit (`rules.redo_limit` in `filmflow.yaml`), the input has to change: a new keyframe, a new prompt or a different shot design.
- If a provider's content filter rejects an image, the draft may be resubmitted unchanged, up to `rules.filter_resubmits` times (default 5). Images are never altered to get past a filter.
- Only selected drafts are upgraded, and only after a person has approved a written quote (`filmflow quote`, valid 24 hours; then `filmflow promote --quote <id> --live --yes`). Drafts can be upgraded only for a limited time; `filmflow due` lists the dates.

### Finish (stages 10–13)

Each problem in these stages has a command in [post.md](post.md), and the [production skill](../skills/filmflow-production/SKILL.md) gives an agent the same map.

- **Sound**: the final voice, effects and music. Voice lines are never sped up to fit; the picture or the line changes instead. `filmflow audio align` and `lipsync` move whole voice-over phrases onto the picture, `audio verify` checks the rendered dialogue, and `audio mix` lays score and effects under it.
- **Assembly**: `filmflow assemble` builds a rough cut in manifest order with explicit colour tags, so concatenation does not shift the colours. Shots without a selected draft appear as stills. `filmflow colour` matches shots whose colour jumps.
- **Finishing**: grade, seams, lettering. Fix length, drift and jitter in the edit (trim, stabilise) before paying for a new take. `filmflow frames` repairs repeated frames, stabilises locked-off shots, aligns takes and eases seams at cuts; `filmflow still` fixes one area of a keyframe.
- **Delivery**: subtitles stay a separate layer, never burned in. Keep rights notes: which tools and models made each asset, and the licences of music and fonts.

## Where the money goes

1. **Keyframes (stage 5)**: image generation for reference sheets and a few candidates per shot. Small.
2. **Drafts (stage 8)**: the main spend. Capped by `budget.total` and `budget.per_run_max` in `filmflow.yaml`, estimated by every dry run, recorded in the ledger.
3. **Upgrade (stage 9)**: final resolution for selected drafts only, after a written quote.

Small optional costs: text-to-speech or music, cloud upscaling or lip-sync. Re-generation during finishing is capped and is the last resort.

## Optional steps

- **Upscaling** (stage 12): only if the delivery resolution needs it. filmflow has no upscaler; [upscaling.md](upscaling.md) explains how to test one and repair what it breaks. Upscalers can make detail "breathe" from frame to frame; measure per-frame detail (`filmflow frames qa`) before accepting.
- **Lip-sync** (stage 12): only for on-camera dialogue whose mouth movement does not hold. Video prompts already make the character speak the line in time with the voice-over, which is often enough. `filmflow audio lipsync` moves the voice onto measured mouth openings; re-animating mouths needs an external tool.
- **Several machines**: for example, plan on a laptop and upscale on a GPU machine. Keep one film folder as the source of truth, keep its text files in version control and sync the media separately, and run paid submissions from one machine: with delayed sync, two machines can each spend against a ledger that does not yet show the other's work. See [cli.md](cli.md#several-machines).
- **Storyboard boards**: per-shot review boards, if your team wants them. `filmflow boards` draws simple ones from the manifest; the skill describes fuller ones. They are never a video input.

## A film folder

```text
my-film/
├── plan/              the skill's files, stages 0-7 (plan/gates.md records every approval)
├── keyframes/         approved first and last frames
├── prompts/video/     one prompt per shot, written at hand-off
├── manifest.yaml      the shot list the CLI reads, written at hand-off
├── filmflow.yaml      project settings: budget, providers, rules
└── .filmflow/         CLI runtime state (not in version control)
```

## Before you start

- Read `skills/create-storyboard/references/pitfalls.md`. Each rule there cost someone money or days to learn.
- Nothing is paid for without `--live`, and nothing is generated before its gate.
- When something looks wrong in a take, try the edit first.
