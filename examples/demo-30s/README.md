# `demo-30s` — *After the Glasshouse Rain*

An original, invented 30-second, three-shot example film planned end-to-end with the `create-storyboard` skill layout so newcomers can inspect every stage (`plan/00_brief` through `plan/07_video_prompts`, plus `plan/gates.md` and `prompts/video/`) before running the `filmflow` CLI.

## The Story at a Glance

- **Place (`S001`):** A quiet hillside botanical glasshouse at dawn, moments after rain.
- **Character (`C001`):** Maren, a solitary caretaker in a slate-blue linen shirt and plain ochre canvas apron.
- **Hero Objects (`P001`, `P002`):** A clear teardrop faceted glass prism hanging above a weathered oak bench, and a matte charcoal clay pot holding a single dew-beaded pale-white camellia bud.
- **Three-Shot Arc (`28.5 s` picture + `1.5 s` closing audio tail = `30.0 s` master; all `mode: first`):**
  1. **`SH010` (`11 s` gen / `10.0 s` edit):** Cool post-rain stillness; Maren waits facing the wet east glass until the first shaft of golden sunrise glints on the hanging prism and lifts her gaze upward-right.
  2. **`SH020` (`10 s` gen / `8.5 s` edit):** Tight macro insert (no faces or hands); a gentle draft swings the prism once, sweeping warm honey-amber light down onto the dewy pale camellia bud.
  3. **`SH030` (`12 s` gen / `10.0 s` edit):** Warm golden light glides off the foreground bud onto Maren's face; she exhales softly, relaxes her shoulders, and smiles as the camera pulls gently back to reveal the sunlit glasshouse.

> **Keyframes are local placeholders:** the repository has no keyframe images. `tools/make_placeholders.py` writes labelled stand-ins to `keyframes/SH010.png`–`SH030.png` so the CLI can run offline; see [Run it](#run-it). Real keyframes come from the Stage 4 image prompts at Stage 5.

## File Index and Workflow Stages (`docs/workflow.md`)

| Path | Stage | Purpose |
| --- | --- | --- |
| `plan/gates.md` | **Stages 0–8 — Gates** | Human approval ledger: stages 0–4 signed off as an example by "the director"; stages 5–7 pending (keyframes not generated in this example); stage 8 open |
| `plan/00_brief/brief.md` | **Stage 0 — Brief** | Target runtime (~30 s), `16:9` aspect ratio, taboos, budget caps (`CNY 100` total / `30` per run), model limits, and scope |
| `plan/01_script/script.md` | **Stage 1 — Script** | Original wordless 3-beat visual and sound script for *After the Glasshouse Rain* |
| `plan/01_script/analysis.md` | **Stage 1 — Script** | Beat-by-beat breakdown, shot strategy, hand-off opportunities, and generation risk table |
| `plan/02_bible/characters.md` | **Stage 2 — Bible** | Identity, hair, wardrobe, posture, and do-not-change locks for Maren (`C001`) |
| `plan/02_bible/places.md` | **Stage 2 — Bible** | Architecture, spatial floorplan, weather, and lighting progression for the hillside glasshouse (`S001`) |
| `plan/02_bible/props.md` | **Stage 2 — Bible** | Hero-object specifications and master reference locks for `P001` (`P001_master`) and `P002` (`P002_master`) |
| `plan/02_bible/style.md` | **Stage 2 — Bible** | Cohesive 35mm natural-light look, color palette, lighting grammar, lens language, clean grain-free stability rule, and global negatives |
| `plan/02_bible/continuity.md` | **Stage 2 — Bible** | Master continuity locks: 180-degree axis, eyelines, screen direction, hero objects, lighting progression, and hand-off rules |
| `plan/03_storyboard/shot_list.md` | **Stage 3 — Storyboard** | Single-table overview of `SH010`, `SH020`, and `SH030` across timing, action, emotion, hand-offs, and `mode: first` |
| `plan/03_storyboard/shot_cards.md` | **Stage 3 — Storyboard** | Detailed shot cards with the full `create-storyboard` YAML schema (`first_frame`, `last_frame`, `after`, `gen_seconds`, `edit_seconds`, `hero_objects`, etc.) and `filmflow` manifest hints |
| `plan/03_storyboard/motion_budget.md` | **Stage 3 — Storyboard** | Per-shot action and camera load budget proving one main action chain and one camera move per generation |
| `plan/03_storyboard/reference_matrix.md` | **Stage 3 — Storyboard** | Maps each shot's primary clean first frame (`keyframes/<id>.png`) and attached reference sheets (`C001_turnaround`, `S001_establishing`, `P001_master`, `P002_master`) |
| `plan/03_storyboard/handoff_matrix.md` | **Stage 3 — Storyboard** | Visual, spatial, directional, and audio baton passes (`HO_SH010_SH020`, `HO_SH020_SH030`) |
| `plan/03_storyboard/edit_boundaries.md` | **Stage 3 — Storyboard** | Editable cut points (`EB_SH010_SH020`, `EB_SH020_SH030`), cut types, audio bridges, `frame_match: no`, and fallback cuts |
| `plan/03_storyboard/edit_plan.md` | **Stage 3 — Storyboard** (also Stage 10–12 prep) | Assembly timeline in seconds, handle trims, 3-stem sound plan, explicit Rec.709 color tags, and Stage 12 finishing rules (optional film grain off by default) |
| `plan/03_storyboard/risk_fallback.md` | **Stage 3 — Storyboard** (also Stage 8 & 12 prep) | Per-shot failure signs, edit-first fallbacks, and two-redo stop policy |
| `plan/04_image_prompts/image_prompts.en.md` | **Stage 4 — Image prompts** | English-only prompts for all four reference sheets and three clean first frames (`KF_SH010_first`–`KF_SH030_first`) |
| `plan/04_image_prompts/image_prompts.zh-CN.md` | **Stage 4 — Image prompts** | Parallel Chinese-only image prompts matching the exact IDs, order, and facts in `image_prompts.en.md` |
| `plan/04_image_prompts/negative_prompts.md` | **Stage 4 — Image prompts** (shared with Stage 7) | Separated English and Chinese negative prompts including clean, stable, grain-free video constraints |
| `plan/05_keyframes/image_log.md` | **Stage 5 — Keyframes** (tracking) | Log of all 7 planned Stage 5 images (4 reference sheets + 3 first frames -> `keyframes/SH010.png`–`SH030.png`), marked `pending` |
| `plan/05_keyframes/keyframe_review.md` | **Stage 5 — Keyframes** (gate checklist) | Per-shot Stage 5 inspection checklist ready for human review once candidates are generated |
| `plan/06_animatic/timing_sheet.md` | **Stage 6 — Animatic** | Timed animatic blueprint holding `keyframes/SH010.png`–`SH030.png` for `10.0 s`, `8.5 s`, `10.0 s` (+ `1.5 s` tail = `30.0 s`) |
| `plan/06_animatic/temp_voice.md` | **Stage 6 — Animatic** | Wordless film note plus scratch sound-cue timing markers used to pace the animatic |
| `plan/06_animatic/animatic_review.md` | **Stage 6 — Animatic** (gate log) | Stage 6 review log marked `pending` until Stage 5 keyframes exist |
| `plan/07_video_prompts/video_prompts.md` | **Stage 7 — Video prompts** | Per-shot planning metadata plus separated English and Chinese prompt text blocks exported to `prompts/video/` |
| `prompts/video/SH010.txt` | **Stage 7 / 8 — Hand-off** | CLI-ready English video prompt text for `SH010` |
| `prompts/video/SH020.txt` | **Stage 7 / 8 — Hand-off** | CLI-ready English video prompt text for `SH020` |
| `prompts/video/SH030.txt` | **Stage 7 / 8 — Hand-off** | CLI-ready English video prompt text for `SH030` |
| `prompts/video/SH010.zh-CN.txt` | **Stage 7 / 8 — Hand-off** | CLI-ready Chinese video prompt counterpart for `SH010` |
| `prompts/video/SH020.zh-CN.txt` | **Stage 7 / 8 — Hand-off** | CLI-ready Chinese video prompt counterpart for `SH020` |
| `prompts/video/SH030.zh-CN.txt` | **Stage 7 / 8 — Hand-off** | CLI-ready Chinese video prompt counterpart for `SH030` |
| `filmflow.yaml` | **Stage 8 — Hand-off** | Project settings: the free `fake` provider, example caps, redo limit; a commented-out paid provider entry |
| `manifest.yaml` | **Stage 8 — Hand-off** | The three shots for the CLI (`mode: first`, keyframe, prompt file, `gen_seconds`, `edit_seconds`, QA checks) |
| `tools/make_placeholders.py` | **Example only** | Writes placeholder keyframes so the CLI can run without an image model |

## Run it

This runs the production steps offline with the free `fake` provider: no API key, no cost. Work on a copy, because filmflow writes its state into the project folder. Install filmflow first (see the [repository README](../../README.md#install)), or run `PYTHONPATH=<repository>/src python -m filmflow …` instead of `filmflow …`.

Gates 5–8 in `plan/gates.md` are left open on purpose: with the free fake provider and placeholder keyframes you may run the production steps to see the CLI work; a real film passes those gates first. Because the fake provider is free, the example runs all three shots at once with `--next 3`; with a paid provider, follow the [production skill](../../skills/filmflow-production/SKILL.md) and run one take at a time.

```bash
# from the repository root
cp -R examples/demo-30s <new-folder>   # any folder that does not exist yet
cd <new-folder>
python tools/make_placeholders.py      # stand-in keyframes, no image model needed
filmflow preflight                     # checks inputs, prints the estimate
filmflow run --next 3                  # dry run: prints each request and the estimate, sends nothing
filmflow run --next 3 --live           # fake provider: free, produces three takes
filmflow status                        # shot, status, takes, latest take id, cost, draft expiry
filmflow sheet <take-id>               # contact sheet: look at it, for each take
filmflow qa <take-id>                  # warning-only checks: read them, for each take
filmflow review                        # static HTML review page; path printed
filmflow decide <take-id> select       # once per shot, after its sheet and QA
filmflow assemble                      # rough cut MP4 in manifest order; path printed
filmflow ledger
```

- The placeholders are labelled colour gradients in the palette of `plan/02_bible/style.md`. They are git-ignored, and the script never overwrites an existing keyframe, so you can drop real ones in their place.
- The dry run ends with "Dry run: no requests sent. Use --live to submit." and creates no `.filmflow/` folder.
- Fake takes are slow push-ins over the placeholder keyframes (cross-fades for `first_last` shots), at the draft resolution (854×480 for this 16:9 film). There is little motion to judge.
- The live run prints lines such as `T-SH010_v01_t01_<machine>_<hash>: succeeded`, at 0.0000 CNY per take, with drafts that expire 14 days later. Copy take ids from `filmflow status`.
- `review` writes `.filmflow/review/<id>/index.html`; `assemble` writes `.filmflow/cuts/<id>.mp4` (or the path given with `--out FILE`).
- The cut is 28.5 s, the sum of the `edit_seconds`, at 1920×1080, 24 fps, with BT.709 colour tags and a silent stereo track. The 1.5 s closing sound tail that makes the 30 s master is post-production work.
- Post tools that make sense on the example: `filmflow frames qa <cut> --out cut_qa` (it flags the 2 shot boundaries and writes 2 strips), `filmflow boards --out boards` and `filmflow animatic --out animatic.mp4 --labels`. `frames dupes` is meant for moving shots; it warns about static footage when more than half the frames repeat.
- `qa`, `review`, `sheet`, `assemble` and `probe` need ffmpeg and ffprobe. `FILMFLOW_MACHINE` optionally names this machine's id.

To run it on a paid provider instead, follow [docs/cli.md](../../docs/cli.md): set the provider and caps in `filmflow.yaml` yourself, export the API key, and check `filmflow run` without `--live` before spending.
