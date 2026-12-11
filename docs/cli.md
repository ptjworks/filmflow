# filmflow command line

The `filmflow` command runs stages 8, 9 and 11 of the [workflow](workflow.md): drafts, upgrades and the rough cut. It reads two files in the film folder, `filmflow.yaml` and `manifest.yaml`, and keeps its own state in `.filmflow/`.

## Running it

```bash
pip install -e .          # from a checkout; puts `filmflow` on your PATH
filmflow --help
python -m filmflow --help # same thing without the console script
```

Requirements: Python 3.10+, ffmpeg and ffprobe on `PATH`. The CLI uses POSIX file locks, so it runs on macOS, Linux and WSL, not on native Windows.

**Project root.** Every command except `init` and `probe` needs a `filmflow.yaml`. filmflow looks for it in the current folder and then in each parent folder. To point at a project explicitly, put the global `--root DIR` **before** the command:

```bash
filmflow --root films/my-film status     # works
filmflow status --root films/my-film     # error: unrecognized arguments
```

**Money.** Nothing is paid for unless you ask for it explicitly:

- `run` sends requests only with `--live`; without it, it is a dry run that prints each request and its estimated cost.
- `promote` spends only with both `--live` and `--yes`.
- These flags must be spelled in full. No option accepts an abbreviation, so `--l` or `--y` is a usage error and nothing is sent.
- Right before each paid submission, its estimate is checked against `budget.per_run_max` (or a lower `--max-spend`) and `budget.total`.
- A settled charge can exceed its estimate. filmflow keeps the actual charge, warns when it is more than 10% above the estimate, and stops submitting for the rest of the run once spending is over a cap.

## A typical session

```bash
filmflow init my-film && cd my-film
# set budget caps and add a paid provider in filmflow.yaml; write manifest.yaml,
# keyframes/ and prompts/video/ (the create-storyboard skill does this at hand-off)
filmflow preflight                 # check every pending shot, estimate cost
filmflow run                       # dry run of the next shot in order
filmflow run --live                # submit it, wait, download, run QA
filmflow review                    # static review page for takes awaiting a decision
filmflow decide TAKE select        # or redo / post / reject
filmflow run --live                # next shot
filmflow quote --all-selected      # written quote for upgrading the selected drafts
filmflow promote --quote QID --live --yes
filmflow assemble                  # rough cut in manifest order
```

If a run is interrupted or a response is lost, run `filmflow resume`.

## Commands

### `init [DIR]`

Creates `filmflow.yaml`, `manifest.yaml`, `keyframes/`, `prompts/video/`, and adds `.filmflow/` to `.gitignore`, in `DIR`, in the global `--root` folder, or in the current folder (give `DIR` or `--root`, not both). Existing folders and files are left alone, but `init` refuses to run if `filmflow.yaml` or `manifest.yaml` already exists.

The new `filmflow.yaml` has only the free `fake` provider and budget caps of `0`. Before any paid work, a person sets `budget.total` and `budget.per_run_max` and adds a paid provider (see [filmflow.yaml](#filmflowyaml)). The project name is the folder name.

### `preflight [ID…] [--next N] [--from ID] [--to ID] [--force] [--skip-blocked] [--max-spend AMOUNT]`

Validates shots and prints each request and its estimated cost. Never sends anything. Without IDs or `--next`, it checks every shot in the section that is waiting for a draft (`todo`, `redo` or `blocked`); a shot that cannot run yet (for example a `chain` shot whose upstream has no selected draft) is reported as an error. See [Preflight checks](#preflight-checks).

| Option | Meaning |
|---|---|
| `ID…` | these shots only (cannot be combined with `--next`, `--from`, `--to`) |
| `--next N` | the next N runnable shots in manifest order |
| `--from ID`, `--to ID` | limit to a section of the manifest, inclusive |
| `--force` | ignore the redo limit, or another machine's claim on a shot you named explicitly |
| `--skip-blocked` | continue past blocked shots instead of stopping at the first |
| `--max-spend AMOUNT` | lower the per-run cap for this check |

### `run [ID…] [--next N] [--from ID] [--to ID] [--force] [--skip-blocked] [--max-spend AMOUNT] [--why TEXT] [--live]`

Generates drafts. Without `--live` it is a dry run. Without IDs it takes the **next** runnable shot in manifest order (`--next N` for more).

- Production order is manifest order. Naming shots that are not next in order, or using `--skip-blocked`, requires `--why TEXT`; the reason is recorded.
- With `--live`, each shot is claimed for this machine (claims last 45 minutes), submitted, polled, downloaded and checked by QA. Before a download is recorded, the video must pass an ffprobe check (and match `Content-Length` when the provider sends one); a failed download can be retried with `resume`. The last frame is taken from the provider when it returns one that decodes as an image; otherwise it is extracted locally, with a warning.
- Submissions per provider are limited to its maximum in flight; extra shots wait.
- Content-filter rejections of an image (`filter_image`) on a draft are resubmitted with byte-identical input, up to `rules.filter_resubmits` times (default 5; `0` stops at the first rejection); rate limits are retried up to 5 times; text-filter and parameter errors stop that shot; an authentication or balance error stops the run; a lost response is reconciled against the provider's task list, never resubmitted blindly.
- Exit status is 1 if any shot could not be submitted or finished.

Options are those of `preflight`, plus:

| Option | Meaning |
|---|---|
| `--why TEXT` | reason for leaving production order or skipping blocked shots |
| `--live` | allow paid submissions |

### `resume [--assign TAKE TASK] [--release TAKE…] [--repair]`

Recovers after an interruption: reconciles takes whose response was lost, polls tasks in flight, finishes interrupted downloads and QA.

| Option | Meaning |
|---|---|
| `--assign TAKE TASK` | attach a provider task ID you have verified (for example in the provider console) to an uncertain take; for an orphan take, confirm the task ID it already records |
| `--release TAKE…` | mark uncertain takes that you have verified were never created; for an orphan take, stop tracking it (its charge stays in the ledger) |
| `--repair` | move corrupt lines in this machine's event log to a quarantine file |

**Lost responses.** When a submission's response is lost, its estimate stays reserved and filmflow looks for the task in the provider's recent task list. It adopts a task automatically only when exactly one unclaimed task falls in the take's time window, the listing shows every request field filmflow compares (model, length, resolution, ratio, audio, mode) plus a request digest, and all of them match. Otherwise the reservation stays until you check with the provider and run `--assign` or `--release`. filmflow sends no digest to Ark, so a lost Ark response is always settled this way. Reconciliation is also manual when other machines have event history, or when more than one submission is waiting for a confirmed response.

**Orphan takes.** If a take's intent line in the event log is corrupt but later lines show that it was submitted, filmflow rebuilds the take from those lines as an orphan, and `--repair` keeps those lines instead of quarantining them. An orphan take counts against the budget, `status` lists it, the take itself cannot be decided on, and its shot gets no new draft, quote or upgrade until you run `resume --assign TAKE TASK` or `resume --release TAKE`.

### `status [--all]`

One line per shot: state, number of takes, latest take, cost so far, draft expiry. A shot with an orphan take gets an extra line, `blocked: orphan take <id>, run resume --assign/--release`. `--all` adds the reason for the state and every take with its kind, status and verdict. Also prints this machine's ID.

Shot states: `todo`, `redo` (a new draft was requested), `blocked` (redo limit reached, a chain upstream without a selection, or an orphan take), `claimed` (another machine holds the shot), `running`, `review` (latest draft needs a decision), `selected`, `post`, `final_running`, `final_ready`.

### `decide TAKE {select,redo,post,reject} [--range A-B] [--reason TEXT]`

Records a person's decision on a successful draft.

| Verdict | Meaning |
|---|---|
| `select` | this draft goes into the cut and can be quoted for an upgrade; `--range A-B` (seconds) keeps only that part |
| `redo` | try again; counts toward `rules.redo_limit` for the same input |
| `post` | keep the draft for work outside filmflow; the shot stops asking for drafts (the rough cut shows a still for it, because only selected drafts are used) |
| `reject` | discard; the shot needs a new draft; also counts toward `rules.redo_limit` for the same input |

`--range` is allowed only with `select`. `--reason` is free text, kept in the log. A new decision on a take replaces the earlier one.

### `quote [ID…] [--all-selected]`

Writes a quote for upgrading selected drafts to the provider's final resolution and prints it with each draft's expiry. Give shot IDs or `--all-selected`. Only drafts produced on this machine can be quoted. A quote is valid for 24 hours; a draft that expires within one hour cannot be quoted. Each quote item authorises one accepted upgrade.

### `promote --quote QID [--live] [--yes] [--max-spend AMOUNT]`

Upgrades the drafts in a quote. Without both `--live` and `--yes` it is a dry run. Prices, resolution and the selected draft are checked again against the quote; if anything changed, request a new quote.

### `ledger`

Paid costs per day, drafts and finals, settled costs (estimated where the provider has not yet reported usage), reservations for tasks in flight, and the budget remaining.

### `due`

Expiry date of every selected or undecided draft that has no successful final, flagged `≤72h`, `≤48h`, `≤24h`, `expired`, or `scheduled` when further away.

### `probe FILE`

Prints duration, size, aspect, frame rate, audio presence and colour tags of a local video as JSON. Works outside a project; with global `--root`, `FILE` is relative to it.

### `qa TAKE…`

Runs the warning-only quality checks again on successful takes and writes `.filmflow/qa/<take>/<machine>/report.json`. QA runs automatically after each download. See [QA checks](#qa-checks).

### `sheet TAKE [--times T1,T2,…] [--out FILE]`

Contact sheet of a take with a timestamp on each frame. By default 2–8 evenly spaced frames; `--times` takes up to 24 times in seconds. `--out` must be a new `.jpg` or `.jpeg` inside the project; the default is `.filmflow/qa/<take>/<machine>/contact.jpg`.

### `review [ID…] [--batch N]`

Builds a static HTML review page in `.filmflow/review/` and prints its path. Without IDs it includes shots whose latest draft needs a decision. `--batch` limits the number of shots (default 10).

### `assemble [--from ID] [--to ID] [--out FILE]`

Renders a rough cut in manifest order and prints its path (default `.filmflow/cuts/<machine>-<random>.mp4`; `--out` must be a new `.mp4` inside the project).

- Each shot uses its selected draft's successful final if there is one, otherwise the selected draft, trimmed to the `--range` chosen in `decide` or to `edit_seconds`.
- A shot without a selected draft is shown as a still of its keyframe for `edit_seconds` (for `chain` shots, the upstream frame), so `assemble` also works as a silent animatic.
- In `first_last` takes the trailing frames that tend to jump in colour are dropped (for Ark, `first_last_tail_frames`, default 3).
- Output: 24 fps, the first shot's aspect ratio with 1080 pixels on the short side, generated audio kept (silence where there is none), explicit BT.709 colour tags.

## filmflow.yaml

```yaml
project: my-film               # required; init uses the folder name
budget:
  currency: CNY                # required; the provider's billing currency (Ark requires CNY)
  total: 200                   # required, ≥ 0: hard cap for the whole project
  per_run_max: 50              # required, ≥ 0: hard cap for one run or promote
providers:                     # required: at least one; the keys are provider IDs
  fake:
    adapter: fake              # free and offline
  video:
    adapter: ark_seedance
    model: "<provider model ID>"
    api_key_env: VIDEO_API_KEY # name of the environment variable holding the key
    max_in_flight: 1           # optional, integer ≥ 1, default 1
    first_last_tail_frames: 3  # optional, integer ≥ 0, default 3; 0 keeps the tail
    prices:                    # required: numbers from the provider's price page
      480p:
        tokens_per_second: "<from the provider's price page>"
        per_million_tokens: "<from the provider's price page>"
      1080p:
        tokens_per_second: "<from the provider's price page>"
        per_million_tokens: "<from the provider's price page>"
rules:
  redo_limit: 2                # optional, default 2
  filter_resubmits: 5          # optional, integer ≥ 0, default 5
  banned_terms:                # optional: term -> suggested replacement, or null
    "example term": "replacement"
```

`init` writes this `video` block commented out, without `first_last_tail_frames`; `examples/demo-30s/filmflow.yaml` has the same keys under the provider ID `seedance`. Replace every placeholder with a number before use: a placeholder left in place is an error. Unknown keys are errors. API keys are never written to this file: the adapter reads the environment variable named in `api_key_env`, and only when it contacts the provider.

`rules.redo_limit`: after this many `redo` or `reject` decisions, together, on the same input (same keyframes, prompt and settings), the shot is blocked until the input changes or `--force` is given.

`rules.filter_resubmits`: how many times a draft whose image was rejected by the provider's content filter is resubmitted with byte-identical input. `0` stops at the first rejection. Images are never altered to pass a filter.

`rules.banned_terms`: a prompt containing any term (case-insensitive) fails preflight; the replacement, if given, is shown as a suggestion.

### Providers

| | `fake` | `ark_seedance` (Volcengine Ark, Seedance) |
|---|---|---|
| Cost | free | priced per token from `prices` in `filmflow.yaml`; estimate = seconds × `tokens_per_second` × `per_million_tokens` / 1,000,000; settled from reported usage |
| Clip length | 0.25–30 s | 4–15 s, whole seconds |
| Draft / final resolution | 480p / 1080p | 480p / 1080p |
| First+last frame | yes | yes |
| Returns last frame | yes (configurable) | yes |
| Trailing frames dropped in first+last takes | 0 | `first_last_tail_frames`, default 3 |
| Draft lifetime for upgrades | 14 days | 14 days |
| Tasks in flight | 3 | `max_in_flight`, default 1 |
| Options | `script`, `polls`, `last_frame` | `model`, `api_key_env`, `prices` (required); `max_in_flight`, `first_last_tail_frames` |

**Ark prices.** filmflow has no built-in price table: every Ark provider needs `prices` for both `480p` and `1080p`, each with `tokens_per_second` and `per_million_tokens` (CNY per million tokens), as finite numbers ≥ 0. Take the figures from the provider's public price page, https://www.volcengine.com/docs/82379/1099320 (it redirects to Ark's model pricing page), and check them again before each project. Until they are set, every command that loads the project stops with one of these errors:

```text
Error: Missing providers.<id>.<key> in filmflow.yaml. See Volcengine Ark pricing at https://www.volcengine.com/docs/82379/1099320
Error: providers.<id>.prices must be a mapping
Error: providers.<id>.prices.<resolution> must be a mapping
Error: providers.<id>.prices.<resolution>.<field> must be a finite number ≥ 0
Error: providers.<id>.max_in_flight must be an integer ≥ 1
Error: providers.<id>.first_last_tail_frames must be an integer ≥ 0
```

In the first error, `<key>` is the path of the missing key below the provider, for example `prices.1080p.per_million_tokens`.

**Ark transport.** Authenticated API calls never follow redirects: a redirected submission is recorded as uncertain and reconciled, never resubmitted blindly. The key must be non-empty, without whitespace or control characters, and never appears in error messages, CLI output or the event log. Result downloads use the presigned URLs Ark returns, without the key, and may follow redirects.

The `fake` adapter renders small test videos locally with ffmpeg. Its options make failure paths testable:

- `script`: a list of outcomes, one per submission, from `accept`, `filter_image`, `filter_text`, `rate`, `lost`, `failed`, `param`, `auth_or_balance`; after the list is used up, every submission is accepted;
- `polls`: how many polls before a task finishes (default 1);
- `last_frame`: whether a last frame is returned (default `true`).

## manifest.yaml

```yaml
version: 1                     # required, must be 1
defaults:                      # optional: provider, ratio, audio
  provider: video
  ratio: "16:9"
  audio: false
shots:                         # required list (may be empty); production order is list order
  - id: SH010                  # required, unique, [A-Za-z0-9_-]+
    title: Glasshouse at dawn  # default: the id
    mode: first                # required: first | first_last | chain
    first: keyframes/SH010.png # required for first and first_last; must be null for chain
    last: null                 # required for first_last only
    after: null                # required for chain only: an earlier shot
    prompt: prompts/video/SH010.txt   # required: a UTF-8 text file in the project
    gen_seconds: 5             # required: requested length, within provider limits
    edit_seconds: 3.5          # default: gen_seconds
    audio: false               # default: manifest default, then false
    checks: [static_camera]    # optional: static_camera, faces, text_regions
    text_regions: []           # optional: [x, y, w, h] boxes in 0–1 frame coordinates
    note: ""                   # optional
```

- `provider` defaults to `defaults.provider`, or to the only configured provider. With several providers and no default, every shot must name one. `ratio` defaults to `"16:9"`, `audio` to `false`.
- `manifest.d/*.yaml` files, if present, are read after `manifest.yaml` in file-name order and use the same format. A shard's `defaults` apply to that shard only, on top of the main file's defaults.
- Paths are relative to the project folder and must stay inside it.
- Keyframes must be PNG, JPEG or WebP. A `first_last` shot's two frames must have the same aspect ratio (within 2%).
- Modes: `first` animates from one keyframe. `first_last` also gives the end frame. `chain` (with `first: null` and `after` naming an earlier shot) starts from the last frame of the upstream shot's **selected** draft: the frame the provider returned, or, when the provider returned none or the adapter declares trailing frames to drop (a `first_last` upstream), a frame extracted locally before those trailing frames, with a warning.
- `checks` turn on extra QA: `static_camera` measures camera drift, `faces` adds a reminder to review faces, `text_regions` compares the listed boxes (or the whole frame) with the keyframe.

## Preflight checks

Before anything is estimated or sent, each shot is checked:

- the shot is waiting for a draft, is not held by another machine, and (unless `--force`) has not reached the redo limit for this input;
- `gen_seconds` is within the provider's range (whole seconds where required) and the mode is supported;
- the prompt file is readable, not empty, contains no `TODO` marker, and mentions no time (such as `3 s` or `2–4 seconds`) beyond `gen_seconds`;
- the prompt contains no banned term;
- keyframes are readable images; first and last frames share an aspect ratio;
- for `chain`, the upstream shot has a selected draft and its frame is available;
- the estimates fit under the per-run cap and the remaining project budget, counting reservations for tasks in flight.

## QA checks

QA never rejects, selects or upgrades a take; it writes warnings for a person to weigh. Each report is in `.filmflow/qa/<take>/<machine>/` with a contact sheet; the sheet includes frames at any times the prompt mentions and, for `chain` shots, the upstream frame.

| Check | Warns when |
|---|---|
| `duration` | measured length differs from the requested length by more than 0.5 s |
| `aspect` | measured aspect differs from the requested ratio by more than 2% |
| `audio_presence` | audio is missing when requested, or present when not |
| `static_camera` | the camera drifts or zooms in a shot marked `static_camera` |
| `first_last` | the first or last frame looks too different from the given keyframe |
| `text_regions` | a marked region (or the whole frame) changes against the keyframe |
| `faces` | the shot is marked `faces`: a reminder to check faces by eye |
| `last_frame`, `chain` | a frame had to be extracted locally instead of using the provider's |
| `loudness` | audio level is unusual or a steady tone is present |
| `file`, `sampling`, `reference` | the video or a reference frame could not be read |

## Several machines

Several machines can share one project folder through a file-sync tool. Each machine writes only its own event log (`.filmflow/events/<machine>.jsonl`) and reads everyone's.

- The machine ID is a hash of the host name, or `FILMFLOW_MACHINE` (1–48 lowercase letters, digits or hyphens).
- `run --live` claims each shot for 45 minutes; other machines skip claimed shots and shots with takes in flight elsewhere.
- A project lock (`.filmflow/lock`) is held while each live submission is checked against the budget, recorded and sent, so processes that share one checkout take turns.
- Quotes and upgrades must be made on the machine that produced the draft.
- Sync-conflict copies (`*.sync-conflict-*`) of the manifest, settings or runtime files stop every recording command until they are resolved.
- **Known limit:** the lock does not reach copies kept in step by a file-sync tool. With delayed sync, two machines can each spend against a ledger that does not yet show the other's submissions, so a cap can be exceeded. Run paid submissions from one machine.

## The `.filmflow/` folder

Runtime state, never committed: `lock` (the submission lock), `events/` (one append-only log per machine), `takes/` (drafts and their last frames), `finals/` (upgrades), `qa/` (reports and sheets), `review/` (review pages), `cuts/` (rough cuts), `fake/` (state of the fake provider). Take IDs look like `T-SH010_v01_t02_<machine>_<random>`: input version `v01` changes when the keyframes, prompt or settings change; attempt `t02` counts submissions of the same input.

## Exit status

`0` success; `1` an error, or a run that left shots unfinished; `2` a usage error; `130` interrupted (run `filmflow resume`).
