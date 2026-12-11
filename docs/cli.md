# filmflow command line

The `filmflow` command runs stages 8, 9 and 11 of the [workflow](workflow.md): drafts, upgrades and the rough cut. Its [post-production commands](#post-production-commands) are local tools for the animatic (stage 6) and for sound, assembly and finishing (stages 10–12). It reads two files in the film folder, `filmflow.yaml` and `manifest.yaml`, and keeps its own state in `.filmflow/`.

## Running it

```bash
python3 --version         # 3.10 or newer; on macOS use e.g. python3.12 (Homebrew) or uv
python3 -m venv .venv && source .venv/bin/activate
pip install -U pip
pip install -e .          # from a checkout; puts `filmflow` on your PATH
pip install -e ".[post]"  # optional: SciPy and OpenCV for some post-production commands
filmflow --version        # prints `filmflow <version>`
filmflow --help
python -m filmflow --help # same thing without the console script
```

Requirements: Python 3.10+, ffmpeg and ffprobe on `PATH`. The CLI uses POSIX file locks, so it runs on macOS, Linux and WSL, not on native Windows. The README also shows how to install from GitHub without cloning.

**Machine-readable output.** `status`, `ledger`, `due`, `preflight`, `run`, `quote`, `promote`, `decide` and `resume` take `--json`: one JSON document on stdout, everything else on stderr. See [JSON output](#json-output).

**Project root.** Every command except `init`, `probe` and the post-production commands (other than `animatic` and `boards`) needs a `filmflow.yaml`. filmflow looks for it in the current folder and then in each parent folder. To point at a project explicitly, put the global `--root DIR` **before** the command:

```bash
filmflow --root films/my-film status     # works
filmflow status --root films/my-film     # error: unrecognized arguments
```

`animatic` and `boards` also accept their own `--root DIR` after the command.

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

### `preflight [ID…] [--next N] [--from ID] [--to ID] [--force] [--skip-blocked] [--max-spend AMOUNT] [--json]`

Validates shots and prints each request and its estimated cost. Never sends anything. Without IDs or `--next`, it checks every shot in the section that is waiting for a draft (`todo`, `redo` or `blocked`); a shot that cannot run yet (for example a `chain` shot whose upstream has no selected draft) is reported as an error. See [Preflight checks](#preflight-checks).

| Option | Meaning |
|---|---|
| `ID…` | these shots only (cannot be combined with `--next`, `--from`, `--to`) |
| `--next N` | the next N runnable shots in manifest order |
| `--from ID`, `--to ID` | limit to a section of the manifest, inclusive |
| `--force` | ignore the redo limit, or another machine's claim on a shot you named explicitly |
| `--skip-blocked` | continue past blocked shots instead of stopping at the first |
| `--max-spend AMOUNT` | lower the per-run cap for this check |

### `run [ID…] [--next N] [--from ID] [--to ID] [--force] [--skip-blocked] [--max-spend AMOUNT] [--why TEXT] [--live] [--json]`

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

### `resume [--assign TAKE TASK] [--release TAKE…] [--repair] [--json]`

Recovers after an interruption: reconciles takes whose response was lost, polls tasks in flight, finishes interrupted downloads and QA.

| Option | Meaning |
|---|---|
| `--assign TAKE TASK` | attach a provider task ID you have verified (for example in the provider console) to an uncertain take; for an orphan take, confirm the task ID it already records |
| `--release TAKE…` | mark uncertain takes that you have verified were never created; for an orphan take, stop tracking it (its charge stays in the ledger) |
| `--repair` | move corrupt lines in this machine's event log to a quarantine file |

**Lost responses.** When a submission's response is lost, its estimate stays reserved and filmflow looks for the task in the provider's recent task list. It adopts a task automatically only when exactly one unclaimed task falls in the take's time window, the listing shows every request field filmflow compares (model, length, resolution, ratio, audio, mode) plus a request digest, and all of them match. Otherwise the reservation stays until you check with the provider and run `--assign` or `--release`. filmflow sends no digest to Ark, so a lost Ark response is always settled this way. Reconciliation is also manual when other machines have event history, or when more than one submission is waiting for a confirmed response.

**Orphan takes.** If a take's intent line in the event log is corrupt but later lines show that it was submitted, filmflow rebuilds the take from those lines as an orphan, and `--repair` keeps those lines instead of quarantining them. An orphan take counts against the budget, `status` lists it, the take itself cannot be decided on, and its shot gets no new draft, quote or upgrade until you run `resume --assign TAKE TASK` or `resume --release TAKE`.

### `status [--all] [--json]`

One line per shot: state, number of takes, latest take, cost so far, draft expiry. A shot with an orphan take gets an extra line, `blocked: orphan take <id>, run resume --assign/--release`. `--all` adds the reason for the state and every take with its kind, status and verdict. Also prints this machine's ID.

Shot states: `todo`, `redo` (a new draft was requested), `blocked` (redo limit reached, a chain upstream without a selection, or an orphan take), `claimed` (another machine holds the shot), `running`, `review` (latest draft needs a decision), `selected`, `post`, `final_running`, `final_ready`.

### `decide TAKE {select,redo,post,reject} [--range A-B] [--reason TEXT] [--json]`

Records a person's decision on a successful draft.

| Verdict | Meaning |
|---|---|
| `select` | this draft goes into the cut and can be quoted for an upgrade; `--range A-B` (seconds) keeps only that part |
| `redo` | try again; counts toward `rules.redo_limit` for the same input |
| `post` | keep the draft for work outside filmflow; the shot stops asking for drafts (the rough cut shows a still for it, because only selected drafts are used) |
| `reject` | discard; the shot needs a new draft; also counts toward `rules.redo_limit` for the same input |

`--range` is allowed only with `select`. `--reason` is free text, kept in the log. A new decision on a take replaces the earlier one.

### `quote [ID…] [--all-selected] [--json]`

Writes a quote for upgrading selected drafts to the provider's final resolution and prints it with each draft's expiry. Give shot IDs or `--all-selected`. Only drafts produced on this machine can be quoted. A quote is valid for 24 hours; a draft that expires within one hour cannot be quoted. Each quote item authorises one accepted upgrade.

### `promote --quote QID [--live] [--yes] [--max-spend AMOUNT] [--json]`

Upgrades the drafts in a quote. Without both `--live` and `--yes` it is a dry run. Prices, resolution and the selected draft are checked again against the quote; if anything changed, request a new quote.

### `ledger [--json]`

Paid costs per day, drafts and finals, settled costs (estimated where the provider has not yet reported usage), reservations for tasks in flight, and the budget remaining.

### `due [--json]`

Expiry date of every selected or undecided draft that has no successful final, flagged `≤72h`, `≤48h`, `≤24h`, `expired`, or `scheduled` when further away.

### `probe FILE`

Prints duration, size, aspect, frame rate, audio presence and colour tags of a local video as JSON. Works outside a project; with global `--root`, `FILE` is relative to it.

### `qa TAKE… [--json]`

Runs the warning-only quality checks again on successful takes and writes `.filmflow/qa/<take>/<machine>/report.json`. With `--json` it prints the warnings and metrics instead of the report paths. QA runs automatically after each download. See [QA checks](#qa-checks).

### `sheet TAKE [--times T1,T2,…] [--out FILE] [--json]`

Contact sheet of a take with a timestamp on each frame. By default 2–8 evenly spaced frames; `--times` takes up to 24 times in seconds. `--out` must be a new `.jpg` or `.jpeg` inside the project; the default is `.filmflow/qa/<take>/<machine>/contact.jpg`.

### `review [ID…] [--batch N] [--json]`

Builds a static HTML review page in `.filmflow/review/` and prints its path. Without IDs it includes shots whose latest draft needs a decision. `--batch` limits the number of shots (default 10).

### `assemble [--from ID] [--to ID] [--out FILE] [--json]`

Renders a rough cut in manifest order and prints its path (default `.filmflow/cuts/<machine>-<random>.mp4`; `--out` must be a new `.mp4` inside the project).

- Each shot uses its selected draft's successful final if there is one, otherwise the selected draft, trimmed to the `--range` chosen in `decide` or to `edit_seconds`.
- A shot without a selected draft is shown as a still of its keyframe for `edit_seconds` (for `chain` shots, the upstream frame), so `assemble` also works as a silent animatic.
- In `first_last` takes the trailing frames that tend to jump in colour are dropped (for Ark, `first_last_tail_frames`, default 3).
- Output: 24 fps, the first shot's aspect ratio with 1080 pixels on the short side, generated audio kept (silence where there is none), explicit BT.709 colour tags.

## JSON output

`--json` works on `status` (`--all` adds each shot's takes), `ledger`, `due`, `preflight`, `run`, `quote`, `promote`, `decide`, `resume`, `qa`, `sheet`, `review` and `assemble`. It is meant for agents and scripts: with it, nothing needs to be read from `.filmflow/` or from the last line of stdout.

- **Streams.** stdout carries exactly one JSON document. Progress lines and warnings go to stderr.
- **No prompts or images.** Output never contains prompt text or image data; a shot names its prompt file in `prompt_path`, and images by path.
- **Amounts** are numbers in the project's `currency`. Times are UTC, as `2026-01-15T12:00:00Z`. Paths are relative to the project root.
- **Errors.** A failing command exits non-zero and prints `{"error": "<message>"}`. A usage error (an unknown option, a missing argument) on a command given `--json` prints the same shape and exits with `2`. When a live `run` or a live `promote` fails, the object also has `"hint": "read status --json and ledger --json"`: takes may already have been submitted and charged, so read both before doing anything else.
- **Exit status without `error`.** A live `run`, `promote` or `resume` that leaves a take failed, open or held back exits with `1` but still prints its normal object; read its `takes`.

### Dry runs: `preflight`, `run`, `promote`

`preflight --json`, `run --json` without `--live`, and `promote --json` without `--live --yes` send nothing and print:

```json
{
  "dry_run": true,
  "currency": "CNY",
  "total_estimate": 0.0,
  "shots": [
    {
      "id": "SH010", "provider": "fake", "model": "fake", "mode": "first",
      "seconds": 11.0, "ratio": "16:9", "audio": false, "resolution": "480p",
      "estimate": 0.0, "first": "keyframes/SH010.png", "last": null,
      "prompt_path": "prompts/video/SH010.txt", "blocked": null
    }
  ]
}
```

- `total_estimate` sums the shots that would be sent. A shot that cannot run has `blocked` set to the reason, and is not counted. Its `estimate` is still filled in when the price can be looked up, and `null` when it cannot.
- `preflight` exits with `1` when any listed shot is blocked, and adds `error` with one line per blocked shot. `run` also lists the blocked shot it stopped at (with `--skip-blocked`, the ones it passed over) and reports it on stderr; it exits with `0` as long as one shot is ready, and with `1` and an `error` when none is.
- `promote` adds `quote_id`. Its shots carry `from_draft` (the draft being upgraded) and have no `first`, `last` or `prompt_path`.

### Live runs: `run --live`, `promote --live --yes`

```json
{
  "dry_run": false,
  "currency": "CNY",
  "total_charge": 0.0,
  "total_reserved": 0.0,
  "takes": [
    {
      "take_id": "T-SH010_v01_t01_demo-mac_0123456789ab", "shot": "SH010",
      "kind": "draft", "status": "succeeded", "charge": 0.0, "reserved": 0.0,
      "video": ".filmflow/takes/T-SH010_v01_t01_demo-mac_0123456789ab.mp4"
    }
  ]
}
```

- `takes` lists the takes this command submitted. `kind` is `draft` or `final`; `video` is `null` until the file is downloaded.
- `charge` and `total_charge` count settled money only. An amount still held for a take that has not settled is its `reserved`, summed in `total_reserved`. A take has one or the other; the other is `0`.
- `promote` adds `quote_id`, and each final take carries `from_draft`.

### `resume --json`

`{"repaired": N, "total_charge": …, "total_reserved": …, "takes": [...], "in_flight": N}`. `repaired` counts the event lines `--repair` quarantined. `takes` lists the takes this run assigned, released, recovered or found still open, with the fields above (`charge`, `reserved`) plus `orphan`; the totals sum them. `in_flight` counts this machine's takes still open with the provider.

### `status --json`

```json
{
  "machine": "demo-mac",
  "shots": [
    {
      "id": "SH010", "status": "review", "reason": "the latest draft needs a decision",
      "take_count": 1, "latest_take_id": "T-SH010_v01_t01_demo-mac_0123456789ab",
      "cost": 0.0, "currency": "CNY", "draft_expiry": "2026-01-15T12:00:00Z"
    }
  ]
}
```

Shots are in manifest order; `status` is one of the shot states listed under `status`. `cost` sums the shot's takes, including amounts still reserved. With `--all`, each shot also has `takes`: `{id, kind, status, verdict, cost, orphan, video}`.

### `ledger --json`

`{currency, total, per_run_max, drafts, finals, settled, estimated, reserved, remaining, by_day}`. `total` and `per_run_max` are the caps; `drafts` and `finals` split `settled`; `estimated` is the part of `settled` still waiting for the provider's usage data; `reserved` is held by open takes; `remaining` is `total − settled − reserved`; `by_day` maps a UTC date (`"2026-01-15"`) to the settled amount.

### `due --json`

`{"takes": [{take_id, shot, verdict, expiry, hours_remaining, level}]}`, soonest first. `level` is `expired`, `≤24h`, `≤48h`, `≤72h` or `scheduled`.

### `quote --json`

`{quote_id, currency, valid_until, total_estimate, items}`, where each item is `{shot, take_id, resolution, seconds, estimate, draft_expiry}`.

### `decide --json`

`{take_id, shot, verdict, range, reason}`. `range` is `[start, end]` in seconds, or `null` without `--range`.

### `qa --json`

`{"takes": [{take_id, path, warnings, metrics}]}`, one entry per take. `path` is the take's `report.json`, `warnings` the QA messages, `metrics` the measured media values.

### `sheet`, `review` and `assemble --json`

- `sheet`: `{path, take_id, times}`; `times` are the sampled seconds.
- `review`: `{path, shot_count, take_count}`.
- `assemble`: `{path, duration, fps, size, shot_order}`; `duration` in seconds, `size` as `[width, height]`, `shot_order` the shot IDs in the cut.

## Post-production commands

Local tools for stages 6 and 10–12. The [post-production guide](post.md) explains which one to use for which problem; this section lists every option.

**Common rules.**

- Every command reads only the files you name and needs `--out`. Without `--force` it refuses to run if the output or its `<out>.json` report already exists. Even with `--force` it never overwrites an input, including the same file reached under a different letter case or through a hard link. For `animatic` and `boards`, `filmflow.yaml`, the manifest files and `--font` count as inputs.
- Next to the output it writes `<out>.json`: `inputs`, `parameters`, `measurements` and `warnings` (the `video`, `colour`, `frames`, `still`, `animatic` and `boards` reports also name the `command`). For `frames qa` and `boards`, whose output is a folder, the report is `<folder>.json`.
- Post commands never contact a provider and never spend. Only `animatic` and `boards` need a project (`filmflow.yaml` and `manifest.yaml`).
- Video outputs (`.mp4`, `.mov` or `.mkv`) are re-encoded as H.264 with BT.709 tags; `--crf` sets the quality (default 16) and the source audio is copied. Frame indices count from 0; `--stop` is exclusive.
- Time ranges are in seconds and boxes are `X Y W H` in pixels unless stated otherwise.
- **Video colour.** Inputs must be SDR with BT.709 primaries and a BT.709 or sRGB transfer; untagged video is accepted as before. HDR (PQ, HLG) and wide-gamut sources such as BT.2020 are refused; convert them first. 10-bit SDR is accepted and written as 8-bit BT.709.
- **Video timing.** Commands that write video need a constant frame rate, including the duration of the last frame, and no rotation metadata (`audio lipsync` refuses rotation too). Losslessly trimmed MP4s work.
- **Stills** keep their alpha channel (`still patch` keeps the original's), and EXIF orientation is applied before any coordinates or mask sizes are checked. Images with more than 8 bits per channel are refused.

**The `[post]` extra.** SciPy and OpenCV are optional: `pip install "filmflow[post] @ git+https://github.com/ptjworks/filmflow"`, or `pip install -e ".[post]"` in a checkout. These commands need them: `frames repair`, `stabilize`, `align`, `seam`, `detail`, `textpatch` and `qa`; `colour lut`; `still patch` and `fill`. Without the extra they stop with `This command needs <module>. Install it with: pip install 'filmflow[post]'`. Everything else works with the base install.

### `audio align`

Moves intact voice-over slices so that each phrase starts where a person marked speech in the take, and writes a WAV. Slices are copied sample for sample and never time-stretched.

| Option | Meaning |
|---|---|
| `--voice FILE` | source voice-over (required) |
| `--phrase START END` | one source slice, with both edges inside pauses; repeat in order (required) |
| `--voice-cue START END` | reviewed speech span inside each slice, in source seconds; repeat for every slice, or omit all to detect speech by level |
| `--take FILE` | reference audio or video (required) |
| `--take-cue START END` | where each phrase is spoken in the take; repeat in phrase order (required) |
| `--duration SECONDS` | trim the output to this length |
| `--min-gap SECONDS` | minimum silence between slices (default 0.06) |
| `--pause-window SECONDS` | quiet audio required on each side of a cut (default 0.005) |
| `--pause-db DBFS` | level below which audio counts as quiet (default -40) |
| `--onset-tolerance SECONDS` | warn when a placed onset misses its target by this much (default 0.08) |
| `--rate HZ` | mono sample rate (default 48000) |

Report: `measurements.placements[]` with source and target onset and release times and `onset_error_ms` / `release_error_ms` per phrase. A slice edge with audible samples is an error.

### `audio lipsync`

Like `align`, but the targets are mouth openings measured in a fixed face box of the take.

| Option | Meaning |
|---|---|
| `--voice`, `--phrase`, `--voice-cue`, `--min-gap`, `--pause-window`, `--pause-db`, `--onset-tolerance`, `--rate` | as in `align` |
| `--take FILE` | video with a consistently framed face (required) |
| `--face-box X Y WIDTH HEIGHT` | face rectangle in video pixels (required) |
| `--mouth-box X Y WIDTH HEIGHT` | mouth rectangle as fractions of the face box |
| `--analysis-fps FPS` | analysis rate (default: the take's) |
| `--dark-ratio R` | dark-pixel cutoff relative to local brightness |
| `--min-opening F` | minimum increase in the dark mouth-area fraction (default 0.04) |
| `--opening-window SECONDS` | longest time an opening may take to develop (default 0.12) |
| `--event-gap SECONDS` | ignore repeated detections within this interval (default 0.15) |
| `--near SECONDS` | expected time of an opening; repeat to choose among extra detections |
| `--search SECONDS` | maximum distance of an opening from its `--near` hint (default 0.25) |

Report: `placements`, `mouth_openings` and `selected_openings`. If the number of openings does not match the number of phrases, the command stops and suggests adjusting the boxes or using `--near`.

### `audio pitch`

Deliberately reshapes one voiced stretch, for example to hold the end of a word, and writes a WAV. It is not a way to fit a line into a gap: to fit lines, re-cut the picture or shorten the line. `align` and `lipsync` only move whole slices and never time-stretch.

| Option | Meaning |
|---|---|
| `--voice FILE` | source speech (required) |
| `--span START END` | voiced region in source seconds (required) |
| `--point TIME FACTOR` | pitch multiplier at a source time; repeat in increasing time order (required) |
| `--length FACTOR` | duration multiplier for the region (default 1) |
| `--blend SECONDS` | crossfade at each edge inside the region (default 0.01) |
| `--min-hz`, `--max-hz` | expected fundamental range (default 65–500) |
| `--min-correlation C` | voicing confidence threshold, 0–1 (default 0.6) |
| `--pitch-window SECONDS` | analysis window (default 0.04) |
| `--rate HZ` | mono sample rate (default 48000) |

### `audio measure`

Writes timing, pitch and level measurements of a recording as JSON (`--out` must end in `.json`).

| Option | Meaning |
|---|---|
| `--voice FILE` | speech to measure (required) |
| `--pause-db DBFS` | quiet threshold (default -40) |
| `--hop SECONDS` | measurement interval (default 0.01) |
| `--min-hz`, `--max-hz`, `--min-correlation`, `--pitch-window`, `--rate` | as in `pitch` |

Output: `duration_seconds`, `speech_span_seconds`, `longest_inner_pause_seconds`, `pitch_hz` (median, p10, p90, voiced frames), `rms_dbfs`, `peak_dbfs`.

### `audio verify`

Checks rendered dialogue sample by sample against the source voice-over and writes JSON (`--out` must end in `.json`). Exits with status 1 when the check fails.

| Option | Meaning |
|---|---|
| `--render FILE` | rendered video with isolated dialogue (required) |
| `--voice FILE` | original voice-over (required) |
| `--slice START END AT` | source start and end and rendered start, in seconds; repeat in order |
| `--placements FILE` | instead of `--slice`: the report from `align` or `lipsync`, made at the same `--rate` |
| `--protected START END` | word span in source seconds that must stay inside one intact slice; repeat |
| `--tolerance AMPLITUDE` | maximum absolute sample difference (default one 16-bit step) |
| `--rate HZ` | mono sample rate (default 48000) |

Output: `passed`, `slices` and `protected_spans`.

### `audio mix`

Lays score and effects from a cue sheet under dialogue, ducks the score under speech, normalises loudness and writes a WAV.

| Option | Meaning |
|---|---|
| `--cues FILE` | YAML cue sheet (required) |
| `--cut VIDEO` | reference video; sets the output length |
| `--dialogue FILE` | dialogue stem (default: the first audio stream of `--cut`) |
| `--duration SECONDS` | output length when there is no `--cut` (default: the dialogue's) |
| `--mux VIDEO` | also write an `.mp4`, `.mov` or `.mkv` with the picture stream-copied from `--cut`; the cut must be tagged BT.709 (filmflow's own video outputs are), so re-encode another file with a `colour` command first |
| `--duck-db DB` | score gain under dialogue (default -12) |
| `--duck-threshold-db DBFS` | dialogue activity threshold (default -40) |
| `--duck-window SECONDS` | smoothing window around dialogue (default 0.35) |
| `--duck-hop SECONDS` | dialogue measurement interval (default 0.01) |
| `--target-lufs LUFS` | integrated loudness target (default -16) |
| `--true-peak DBTP` | true-peak ceiling (default -1.5) |
| `--loudness-range LU` | loudness range for dynamic normalisation (default 11) |
| `--aac-bitrate KBPS` | audio bitrate of the `--mux` file (default 192) |
| `--rate HZ` | sample rate (default 48000) |

Cue sheet:

```yaml
score:                      # optional list
  - file: music.wav         # relative to the cue sheet
    at: 0.5                 # cut seconds (required)
    end: 2.5                # cut seconds (required)
    src: 0.5                # source offset, default 0
    gain_db: -12            # default -12 for score, 0 for effects
    fade_in: 0.1            # seconds, default 0
    fade_out: 0.5           # seconds, default 0
    duck: true              # default true for score, false for effects
sfx:                        # optional list, same fields
  - {file: effect.wav, at: 1.0, end: 1.5}
```

Cues must fit their sources and the cut; overlapping cues are summed. Report: `input_lufs`, `output_lufs`, `output_true_peak_dbtp`, `normalization`, `cues` (placed in samples) and `mux`.

### `colour match FILE --reference FILE`

Fits CIE Lab corrections that bring `FILE` (a still or a video segment) to a reference still or video frame. Writes a YAML recipe for `colour apply`, or with `--apply` the corrected video.

| Option | Meaning |
|---|---|
| `--reference FILE` | reference still or video (required) |
| `--reference-frame FRAME` | frame of a reference video to use |
| `--start FRAME`, `--stop FRAME` | source frames to measure |
| `--sample-every N` | measure every Nth frame |
| `--sample-width PX` | maximum image width for the statistics |
| `--chroma-scale MIN MAX` | bounds for the fitted chroma scale |
| `--apply` | write the corrected video (`.mp4`, `.mov`, `.mkv`) instead of a `.yaml` recipe |
| `--crf CRF` | H.264 quality (default 16) |

Report: `source_lab`, `reference_lab` and `recipe`.

### `colour apply VIDEO YAML_OR_CUBE`

Applies a recipe or a 3D `.cube` LUT. A recipe has a `corrections` list; each entry may set `start`, exclusive `stop`, `l_offset`, `a_scale`, `a_offset`, `b_scale`, `b_offset`, `strength`, `ellipse: [cx, cy, rx, ry]` in pixels, and `feather` as a fraction of the ellipse radius. Option: `--crf`. Report: `corrections` and `frames`.

### `colour lut VIDEO --reference VIDEO`

Fits a display-referred 3D `.cube` LUT from pairs of matching frames, for example an upscale and its native take. `--out` must end in `.cube`.

| Option | Meaning |
|---|---|
| `--reference VIDEO` | the look to match (required) |
| `--reference-start FRAME` | reference frame paired with the first processed source frame (default 0) |
| `--start FRAME`, `--stop FRAME` | source frames to use |
| `--size N` | LUT samples per channel |
| `--sample-every N`, `--max-samples N`, `--sample-width PX` | training sample selection |
| `--gradient-percentile P` | discard pixels above this percentile of local gradient (edges) |
| `--ridge R` | regularisation towards identity for the global fit |
| `--lut-sigma CELLS` | smoothing radius on the colour grid |

Training frames are spread evenly across the selected range, up to `--max-samples`, and the fit uses at most 65,536 pixels in all. Report: `training_rgb_mae_before`, `training_rgb_mae_after`, `paired_pixels`, `sampled_frames`. The fit is reliable only for colours present in the paired frames.

### `frames dupes VIDEO`

Lists consecutive near-identical frames. `--out` must end in `.csv` (one row per frame: mean, 99th percentile and peak RGB change). It is meant for moving shots: when more than half the frames are flagged, it warns that the footage is static or very slow.

| Option | Meaning |
|---|---|
| `--mean-limit LEVEL` | maximum mean absolute RGB change for a repeat |
| `--peak-limit LEVEL` | maximum single-channel change for a repeat |

Report: `duplicates` and `frame_indices`.

### `frames repair VIDEO`

Replaces isolated repeated frames inside motion with an optical-flow midpoint.

| Option | Meaning |
|---|---|
| `--mean-limit`, `--peak-limit` | as in `dupes` |
| `--motion-min LEVEL` | minimum change on both sides for a repeat to count as isolated |
| `--motion-max LEVEL` | maximum change on either side before the step is treated as a possible cut |
| `--analysis-width PX` | maximum long edge for analysis (default 640) |
| `--flow-window PX` | dense flow window (default 15) |
| `--crf CRF` | H.264 quality (default 16) |

Report: `repaired_indices`.

### `frames stabilize VIDEO`

Locks each frame to a reference frame using static features.

| Option | Meaning |
|---|---|
| `--reference FILE` | reference media of the same size (default: the video itself) |
| `--reference-frame FRAME` | reference frame (default 0) |
| `--box X Y W H` or `--mask IMAGE` | static region in reference pixels; white mask pixels select static features |
| `--features N` | maximum features per image |
| `--min-inliers N` | minimum supported matches per transform |
| `--reprojection-error PX` | maximum match residual |
| `--track-error PX` | maximum round-trip tracking error at analysis size |
| `--smooth N` | odd window used only to fill frames whose registration failed; measured frames stay locked exactly (default 0) |
| `--analysis-width PX` | maximum long edge for analysis (default 640) |
| `--crf CRF` | H.264 quality (default 16) |

Report: `registered_frames`, `fallback_frames` (frames that use a correction interpolated from their neighbours), `first_matrix`, `last_matrix`. Uncovered edges are filled by mirroring.

### `frames align VIDEO --reference VIDEO`

Moves a take onto another take's framing with a similarity transform (shift, scale, rotation) smoothed over time. It fits polynomials up to `--max-order` and keeps the simplest one within `--bic-margin` of the best; three samples are enough for a linear model, and the last frame is always sampled, so the fit reaches the end of the shot. The output has the reference's frame size and pixel aspect ratio.

| Option | Meaning |
|---|---|
| `--reference VIDEO` | the framing to match (required) |
| `--reference-start FRAME` | reference frame paired with the first source frame (default 0) |
| `--sample-every N` | fit every Nth frame |
| `--max-order N` | highest polynomial order over time (0 is constant) |
| `--noise PX` | registration noise scale |
| `--bic-margin BIC` | prefer the simplest fit within this distance of the best |
| `--features N`, `--min-inliers N`, `--reprojection-error PX`, `--ratio R` | feature matching |
| `--analysis-width PX` | maximum long edge for analysis (default 640) |
| `--crf CRF` | H.264 quality (default 16) |

Report: `model_order`, `model_bic`, `registered_frames`, `first_matrix`, `last_matrix`.

### `frames seam VIDEO --cut FRAME`

Eases the excess motion and colour step at a cut inside continuous action, over a ramp on each side. `--cut` is the first incoming frame.

| Option | Meaning |
|---|---|
| `--cut FRAME` | first frame after the cut (required) |
| `--span N` | ramp length on each side |
| `--reference VIDEO` | an uncut version of the same motion, used as the expected motion (otherwise the neighbouring frames are used) |
| `--reference-cut FRAME` | matching frame in the reference (needs `--reference`) |
| `--max-shift PX` | maximum residual motion correction |
| `--max-level LEVEL` | maximum level correction, in 8-bit RGB units |
| `--flow-sigma PX`, `--level-sigma PX` | smoothing radii |
| `--phase-confidence C` | minimum confidence for seeding the flow with a global shift |
| `--analysis-width PX` | maximum long edge for analysis (default 480) |
| `--flow-window PX` | dense flow window (default 15) |
| `--crf CRF` | H.264 quality (default 16) |

Report: `residual_shift_p95_px`, `level_correction_p95_rgb`, `outgoing_ramp_frames`, `incoming_ramp_frames`.

### `frames detail VIDEO`

Smooths short-lived changes in fine and mid-frequency detail (sharpness breathing) and keeps lasting changes.

| Option | Meaning |
|---|---|
| `--window FRAMES` | temporal median window |
| `--fine-sigma PX`, `--mid-sigma PX` | blur radii that separate the detail bands |
| `--min-change C` | minimum change in log detail energy to correct |
| `--min-gain G`, `--max-gain G` | limits on the detail gain |
| `--analysis-width PX` | maximum long edge for analysis (default 1920) |
| `--crf CRF` | H.264 quality (default 16) |

Report: `adjusted_frames` and `gain_ranges`.

### `frames textpatch VIDEO --native VIDEO --box X Y W H`

Restores the detail inside a tracked lettering box from the native-resolution take, for example after upscaling. The native take may be smaller but must have the same framing.

| Option | Meaning |
|---|---|
| `--native VIDEO` | the native-resolution take, on the same framing (required) |
| `--box X Y W H` | lettering box at the first processed frame, in `VIDEO` pixels (required) |
| `--reference-start FRAME` | native frame paired with the first processed frame (default 0) |
| `--start FRAME`, `--stop FRAME` | frames to process |
| `--search-radius PX` | how far the box may move per frame |
| `--scale-tolerance T` | maximum scale change from the first box |
| `--min-correlation C` | minimum tracking confidence; frames below it are left unchanged |
| `--sigma PX` | blur radius separating detail from tone |
| `--feather PX` | box edge feather |
| `--strength S` | restoration strength |
| `--crf CRF` | H.264 quality (default 16) |

Report: `patched_frames`, `skipped_indices`, `mean_correlation`.

### `frames qa VIDEO`

Measures per-frame signals (detail, motion, residual, colour), flags local deviations and writes a folder: `frames.csv`, `summary.md` and up to `--strips` `strip-NN.jpg` images around flagged frames (no flags, no strips). `--out` is the folder. On a multi-shot cut every shot boundary is flagged: run it per take, or ignore the flags at the cut frames.

| Option | Meaning |
|---|---|
| `--reference VIDEO` | compare against this take (for example the native take of an upscale) |
| `--reference-start FRAME` | reference frame paired with the first source frame (default 0) |
| `--baseline N` | neighbour frames per side for the local baseline |
| `--threshold K` | local robust deviation multiplier |
| `--detail-floor`, `--residual-floor`, `--motion-floor`, `--colour-floor` | minimum deviations worth flagging |
| `--fine-sigma PX`, `--mid-sigma PX` | detail band radii |
| `--flow-window PX` | dense flow window (default 15) |
| `--analysis-width PX` | maximum long edge for analysis (default 480) |
| `--strips N`, `--strip-radius FRAMES`, `--strip-width PX` | diagnostic strips |

Report (`<folder>.json`): `flagged_frames`, `strips`, `frames`. Flags only say where to look.

### `still patch ORIGINAL EDITED`

Copies only the changed (or masked) area of a model-edited still back into the approved original, aligned and feathered. Outputs `.png`, `.jpg`, `.jpeg` or `.webp`.

| Option | Meaning |
|---|---|
| `--box X Y W H` | limit patching to this rectangle; repeatable |
| `--mask PNG` | greyscale mask of a hand-drawn region |
| `--threshold N` | mean RGB change that counts as changed (default 14) |
| `--diff-blur PX` | blur before thresholding (default 2) |
| `--closing N` | binary closing iterations (default 6) |
| `--grow PX` | mask dilation (default 10) |
| `--feather PX` | feather radius (default 6) |
| `--align {none,shift,affine}` | align the edit to the original first (default `shift`) |
| `--search PX` | alignment search radius (default 14) |
| `--ring PX` | reference ring around the region (default 40) |

Report: `patched_fraction`, `patched_pixels`, `bbox`, `alignment`. An edit of a different size is resized to the original, with a warning.

### `still fill IMAGE`

Paints out small marks from the surrounding pixels.

| Option | Meaning |
|---|---|
| `--box X Y W H` | rectangle to fill, or to limit `--mask` to; repeatable |
| `--mask PNG` | greyscale mask of pixels to fill (non-zero) |
| `--mode {smooth,rows}` | fill from neighbours, or interpolate down each column |
| `--grow PX` | expand the selection (default 0) |
| `--noise N` | grain sigma in `rows` mode (default 0) |
| `--smooth-width PX` | horizontal smoothing in `rows` mode; 0 or 1 disables (default 3) |

Report: `filled_pixels`, `filled_fraction`, `bbox`.

### `animatic --out FILE`

Builds an animatic from the project: each shot's keyframe held for its `edit_seconds`, in manifest order, at 24 fps with BT.709 tags. A `chain` shot uses the planned frame of its upstream shot; a missing keyframe becomes a grey card with a warning. It refuses an `--fps` at which a shot's `edit_seconds` rounds to zero frames. Output `.mp4` or `.mov`.

| Option | Meaning |
|---|---|
| `--root DIR` | project root (as the global `--root`) |
| `--audio FILE` | temporary audio track to mux |
| `--move {none,push}` | per-shot camera move on the stills (default `none`) |
| `--push-scale F` | final crop fraction for `push`, between 0.5 and 1 (default 0.92) |
| `--labels` | overlay a small shot-ID label |
| `--fps N` | frame rate (default 24) |
| `--height PX` | output height (default 1080) |
| `--font FILE` | TrueType font for labels and cards. Without it, Pillow's built-in font is used if it covers the text; otherwise the first installed font that covers all of it, in this order: PingFang, Arial Unicode (macOS); Noto Sans CJK, DejaVu Sans (Linux); Microsoft YaHei, Arial Unicode (Windows). The report's `parameters.font` records the file (`null` for the built-in font). A warning lists any glyphs that no font covers; pass `--font` for other scripts or a house font |

Report: `duration`, `frames`, `shot_count`, `shots`, `missing_keyframes`.

### `boards --out DIR [ID…]`

Draws one PNG board per shot (default: all shots) with its title, mode, `gen_seconds` and `edit_seconds`, keyframe and wrapped video prompt.

| Option | Meaning |
|---|---|
| `--root DIR` | project root |
| `--width PX`, `--height PX` | board size (default 1600 × 900) |
| `--prompt-lines N` | maximum lines of the video prompt (default 12) |
| `--font FILE` | TrueType font; the default is chosen as for `animatic` |
| `--force` | render into a `DIR` that is not empty, replacing existing boards and the report (without it, a non-empty `DIR` is refused) |

Report (`<DIR>.json`): `board_count` and `boards`.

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
