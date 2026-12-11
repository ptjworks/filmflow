---
name: create-storyboard
description: Plan a short AI film for image-to-video production, from brief to hand-off. Produces the brief, script analysis, bibles, storyboard with shot cards, hand-off and edit-boundary matrices, image prompts, reviewed keyframes, an animatic and per-shot video prompts, then writes the filmflow manifest. Use when the user gives a script, scene idea, ad concept, short drama, music video, explainer or product film, or asks for a storyboard (分镜, 分镜图, 剧本分镜), shot cards, character or prop reference sheets, a continuity bible, keyframes, image-model or image-to-video prompts (for example Seedance), an animatic, or an edit list.
---

# Create Storyboard

## Mission

Turn a script into a production plan that a director, storyboard artist, editor and AI production coordinator would all sign off: a continuity-controlled set of short image-to-video generations that cut together cleanly. The output is not a list of pretty descriptions. Every shot states what it receives from the previous shot, what it does, what it hands to the next one, and how it will be cut.

Optimise for:

- continuity between clips that are generated independently;
- one clear action chain and one main camera move per generation;
- an explicit start and end for every action and every emotion;
- designed hand-offs: each clip's ending plants a visual, spatial, motion or sound clue that the next clip picks up;
- reference discipline: character, place, prop and keyframe inputs, with one master reference per recurring object;
- edit points designed before prompts are written;
- no money spent before the step that needs it has passed its human gate.

## Where this skill sits

This skill is the planning half of filmflow. It owns stages 0–7 and hands off to the `filmflow` command line at stage 8.

| # | Stage | This skill writes | Gate (a person approves) | Spend |
|---|---|---|---|---|
| 0 | Brief | `plan/00_brief/` | lock | none |
| 1 | Script | `plan/01_script/` | lock | none |
| 2 | Bible | `plan/02_bible/` | lock before any prompt | none |
| 3 | Storyboard | `plan/03_storyboard/` | lock | none |
| 4 | Image prompts | `plan/04_image_prompts/` | spot check | none |
| 5 | Keyframes | `plan/05_keyframes/`, `keyframes/` | keyframe review | images (small) |
| 6 | Animatic | `plan/06_animatic/` | no video budget opens until it passes | none or small |
| 7 | Video prompts | `plan/07_video_prompts/` | review | none |
| 8 | Hand-off | `manifest.yaml`, `prompts/video/<id>.txt` | the person approves the dry-run estimate | — |

Stages 8–13 (drafts, upgrade, sound, assembly, finishing, delivery) are run with the CLI and by people, guided by the `filmflow-production` skill. This skill's `references/pitfalls.md` still applies there: use it when reviewing takes and cuts.

## Runtime

- The scaffold script uses only the Python standard library (3.10+) and needs no AI model.
- Real planning needs a coding agent that can read and write files and run commands (Claude Code, Codex, Gemini CLI or similar).
- Use a multimodal model whenever images or clips must be reviewed: reference sheets, keyframes, boards, takes.
- Use the strongest reasoning setting available for long or multi-scene films and dense hand-off matrices. Smaller models can run the scaffold but tend to lose continuity, hand-off logic and cross-language consistency.
- From stage 6 on, the `filmflow` CLI helps (`filmflow animatic`, then the hand-off). Check it with `filmflow --version`, which prints `filmflow <version>`. If it is missing, ask the person, then install it: `pip install "filmflow @ git+https://github.com/ptjworks/filmflow"`, or `pip install -e .` from a checkout. It needs ffmpeg and ffprobe, and runs on macOS, Linux or WSL.
- See `references/runtime-and-platform.md` before promising a user a particular setup.

## Hard rules

Gates and money

- Never pass a gate yourself. A gate is passed only when the person says so in the conversation; record it in `plan/gates.md` with their words and the date.
- Nothing is generated before its gate: no image generation before the bible is locked and the image prompts are spot-checked; no video generation from this skill at all. Video starts at stage 8 through the CLI, after the animatic has passed.
- Never run a paid CLI command on your own: not `filmflow run --live`, not `filmflow promote --live --yes`. Show the dry-run estimate and wait for the person's approval.
- Budget caps and paid providers in `filmflow.yaml` are the person's to set. You may draft the change; never write an API key into any file.
- Never alter an image (crop, noise, re-encode, resize, recolour) to get it past a content filter. Resubmitting the same input unchanged is allowed, up to the project's limit (`rules.filter_resubmits`); after that, change the shot design.

Shots and clips

- One shot = one video generation by default. The shot ID (`SH010`, `SH020`, … in steps of ten so inserts such as `SH015` fit later) is also the manifest `id`. A generation may cover more than one shot only for low-risk inserts, or when the user asks; record the merge and the reason in `motion_budget.md`.
- Every generation fits the video model's length limit. Worked example: Seedance on Volcengine Ark takes clips of up to 15 s and supports first-frame and first+last-frame modes; check the provider's current limits before planning.
- Durations follow the story, not a formula. Do not split a minute into 4 × 15 s. Use `2–4 s` for inserts and reactions, `4–7 s` for a clear physical action, `8–12 s` for sustained performance or atmosphere, `12–15 s` only for stable long takes.
- Do not ask the video model to solve complex blocking, several camera cuts or too many action beats in one generation. Split with close-ups, inserts, reactions, props or atmosphere shots.
- Choose camera movement for the story and for the model's stability, not by habit. Static shots only when motivated.
- Every shot defines: purpose, durations, shot size, camera movement, composition, character state, action start/end, emotion start/end, receiver-in, hand-off-out, motion vector, spatial bridge, occlusion carrier, visual bridge, reference images, generation mode, previous and next transition, edit note, risks and fallback.

Order of work

- Lock the bible before writing any prompt: identity, wardrobe, hair, props, geography, 180-degree axis, eyelines, screen direction, light, weather, time, colour, aspect ratio, lens language and key object positions.
- Design the hand-off matrix and the edit-boundary matrix before any image is generated. Every neighbouring pair needs: what the earlier clip hands off, what the next clip receives, entrance/exit, motion direction, occlusion carrier, visual bridge, audio bridge, cut type, whether a frame match is needed, editor handling and a fallback cut.
- Write image prompts (stage 4) before keyframes (stage 5). Write video prompts (stage 7) only after the animatic has passed, against the locked keyframes. A video prompt written against an imagined frame describes things the real frame does not contain.
- Default to editable continuity, not strict frame continuity: action match, eyeline match, screen-direction match, composition match, cutaway, insert, reaction, empty-room shot, occlusion cut, hard cut, J-cut, L-cut. Use strict last-frame/first-frame matching only where the action must stay continuous.
- A boundary may not be labelled only "natural cut", "smooth transition" or "hard cut". Say what baton is passed, or name the deliberate rupture (joke, shock, time jump, reveal).
- If the aspect ratio is not given, ask one short question before any prompt or image. If the target length cannot be inferred, ask before shot planning.

Images

- The primary video input is a clean keyframe: `keyframes/<id>.png`. Never a board with text, a grid or several panels.
- A request for "storyboard images", "分镜图" or "regenerate the storyboard" means per-shot deliverables: one keyframe per shot and, if boards are wanted, one board per shot. A whole-film overview or contact sheet is a review extra and never counts as delivered shots.
- Image models make only clean pictures: reference sheets, keyframes and optional board panels. Any readable text on a board (labels, captions, tables) is rendered by deterministic local tooling, never by an image model. See "Storyboard boards" below.
- Every recurring hero object has one master reference, attached to every request that shows it.

## Workflow

Read `references/storyboard_workflow.md` for the detailed rules of every stage and `references/pitfalls.md` before stage 5 and again before hand-off.

0. **Brief** → `plan/00_brief/brief.md`. Type, audience and platform, target length, aspect ratio, tone, taboos (content, references, brands to avoid), budget (currency, total cap, per-run cap), deliverables. Gate: lock.
1. **Script** → `plan/01_script/script.md`, `analysis.md`. Scenes, dramatic beats, action beats, hand-off and cut opportunities, generation risks. Gate: lock.
2. **Bible** → `plan/02_bible/characters.md`, `places.md`, `props.md`, `style.md`, `continuity.md`. Gate: lock before any prompt.
3. **Storyboard** → `plan/03_storyboard/`: `shot_list.md`, `shot_cards.md`, `motion_budget.md`, `reference_matrix.md`, `handoff_matrix.md`, `edit_boundaries.md`, `edit_plan.md`, `risk_fallback.md`. Choose each shot's generation mode here (`first`, `first_last` or `chain`; see `references/filmflow_handoff.md`). Gate: lock.
4. **Image prompts** → `plan/04_image_prompts/image_prompts.<lang>.md`, `negative_prompts.md`. Reference sheets first (characters, places, hero objects), then one keyframe prompt per shot (plus a last-frame prompt for `first_last` shots). One language per file; every language version keeps the same IDs and facts. Gate: spot check.
5. **Keyframes** → reference sheets in `plan/05_keyframes/refs/`, every generated image in `plan/05_keyframes/candidates/` (never overwritten), each logged in `image_log.md` with the engine that made it. Review every frame with `keyframe_review.md`; copy approved frames to `keyframes/<id>.png` (and `keyframes/<id>_last.png`). Spend: images. Gate: keyframe review — hands, faces, cause and effect, stray text, identity and hero objects against their references.
6. **Animatic** → `plan/06_animatic/timing_sheet.md`, `temp_voice.md`, `animatic_review.md`, and a local `animatic.mp4`: the approved keyframes held for their `edit_seconds`, cut against a temporary voice (text-to-speech or a scratch recording) and key sound cues. Gate: the film must work as an animatic; no video budget opens until it passes. Fix story, timing and missing shots here, where they cost nothing.
7. **Video prompts** → `plan/07_video_prompts/video_prompts.md`. One prompt per shot, written while looking at the locked keyframe: the motion from that frame, the action end and hand-off state, one camera move, timed dialogue for on-camera speech. Gate: review.
8. **Hand-off** → follow `references/filmflow_handoff.md`: in a new film folder, run `filmflow init` first, before writing the manifest (it creates `filmflow.yaml` and an empty `manifest.yaml`, refuses to overwrite either, and sets up only the free `fake` provider with budget caps of 0); ask the person to set the budget caps from the brief and add their paid provider; write `prompts/video/<id>.txt` (prompt text only: no `TODO`, no time beyond `gen_seconds`) and replace the shot list in `manifest.yaml` (production order = shot order); run `filmflow preflight` and a dry `filmflow run`, and show the person the estimate and every warning. Stop there: everything after the dry run follows the `filmflow-production` skill.

## Package scaffold

Create the planning folders with the bundled script (run from the skill folder, or give its full path):

```bash
python3 scripts/create_storyboard_package.py <film-slug> \
  --root <workspace> --title "<title>" --duration "<target length>" --aspect "<ratio>"
```

Options: `--prompt-langs en,zh` adds one image-prompt file per language; `--video-type` fills the brief; `--force` overwrites existing template files. Omit `--aspect` only while planning; prompts and images need a confirmed ratio. The script writes `<workspace>/<film-slug>/plan/…` and an empty `keyframes/` folder. It never touches `filmflow.yaml`, `manifest.yaml` or `prompts/video/`.

Smoke test:

```bash
python3 scripts/create_storyboard_package.py demo-film --root "${TMPDIR:-/tmp}" --title "Demo" --duration "30s" --aspect "16:9"
```

For every file and field read `assets/production_package_spec.md`; for a fillable template read `assets/storyboard_template.md`; for prompt structures read `assets/prompt_templates.md`.

## Shot card schema

Each shot card is readable Markdown with a YAML block holding these keys:

```yaml
shot_id: SH010
scene_id: S001
covers: [SH010]           # more than one only for an approved merge
purpose: ""
mode: first               # first | first_last | chain
after: null               # chain only: an earlier shot
gen_seconds: 5            # requested from the video model
edit_seconds: 4           # used in the cut
shot_size: ""
camera_movement: ""
composition: ""
character_state: ""
action_start: ""
action_end: ""
emotion_start: ""
emotion_end: ""
receiver_in: ""
handoff_out: ""
motion_vector: ""
spatial_bridge: ""
occlusion_carrier: ""
visual_bridge: ""
handoff_risk_reduction: ""
dialogue: ""              # on-camera lines, with their voice-over timing
hero_objects: []          # recurring objects; each needs its master reference
reference_images: []
first_frame: KF_SH010_first   # null for chain
last_frame: null          # first_last only
video_prompt: ""          # stage 7, after the animatic passes
prev_transition: ""
next_transition: ""
edit_notes: ""
risks: []
fallback_plan: ""
```

## Editing logic

- Establish geography before relying on eyelines or movement direction.
- Respect the 180-degree axis unless a shot card designs an axis reset.
- Treat every neighbouring pair as a baton pass: the earlier clip's ending offers an object, motion, foreground, light, colour, doorway, screen, sound or spatial clue that the next clip inherits.
- Do not rely on the model to invent continuity between unrelated images. Design it: camera movement, foreground occlusion, composition, entrances and exits, sound carry-over.
- Eyeline match: a character looks off-screen, cut to what they see.
- Action match: a hand reaches, cut to the prop close-up; a head turns, cut to the reaction or point of view.
- Screen direction: entering and exiting left or right must stay meaningful across spaces.
- Shot-size rhythm: wide → medium → close for orientation, action, emotion; close-up → insert for detail; a reaction shot absorbs a discontinuity.
- Hide generation seams with inserts, props, empty rooms, occlusion, foreground wipes, door frames, passing vehicles, darkness, flashes or motion blur.
- Let dialogue, ambience, music, footsteps or impacts bridge cuts (J-cuts and L-cuts).
- Keep 0.5–1 s of handle at each end when the length limit allows, so starts and ends can be trimmed.

## Camera language

Choose one main camera method per clip and say why it serves the shot or the hand-off:

- `locked-off`: stable observation, product clarity, contrast, precise inserts.
- `slow push-in`: pressure, reveal, narrowing attention; not a default.
- `pull-back reveal`: a new space, a hidden object, a crowd, a consequence.
- `lateral track`: follow movement, keep screen direction, pass behind foreground.
- `following track`: walk with a character into corridors, rooms, crowds.
- `foreground occlusion push`: a door frame, body, shelf, sign, smoke, rain, vehicle or screen layer wipes into the next clip.
- `POV / subjective`: receive an eyeline and show what is seen.
- `over-shoulder`: keep the dialogue axis and the relation between characters.
- `low / high angle`: power, vulnerability, scale, product hero.
- `handheld micro-move`: tension and presence; keep it small for model stability.
- `prop-led / light-led`: a held object, screen glow, torch, reflection or colour field leads into the next shot.

## Images and file names

- Reference sheets (character turnarounds, expressions, poses, places, hero objects) go to `plan/05_keyframes/refs/`; generate them before any keyframe and attach them to every keyframe request they concern.
- Every generated image goes to `plan/05_keyframes/candidates/` as `<image-id>__<engine>__v01.png` (add `__<lang>` before the version when comparing prompt languages). Never overwrite; failures become `v02`, `v03`.
- `<engine>` names the image model and version that made the file. Keep one engine per look; the tag lets you trace drift back to its source.
- Approved keyframes are copied to `keyframes/<id>.png` (first frame) and `keyframes/<id>_last.png` (last frame of a `first_last` shot). These are the files the manifest points to.
- Log every image in `plan/05_keyframes/image_log.md`: id, purpose, engine, prompt reference, attached references, status (`pending`, `accepted`, `fix`, `rejected`, `blocked`).
- If the image tool cannot save files directly, still write the prompts and the intended paths, and mark the images `blocked`. Never imply a reference-conditioned image exists when it does not.

## Storyboard boards (optional)

Per-shot production boards are a review extra for teams that want printed or shared boards. When the user asks for them:

- One board per shot ID, saved as `plan/05_keyframes/boards/<id>_board_<time-range>.png`; clean panel sources go to `plan/05_keyframes/boards/panels/<id>_<start|key|out>.png`.
- The image model makes only clean panels (`START`, `KEY ACTION`, `EDIT OUT`, optional `HANDOFF`). Layout and every readable field are rendered by deterministic local tooling (layout code, an HTML/CSS screenshot, a design tool).
- Required fields: project, shot ID, time range, durations, place, aspect ratio, style, camera method, action start, key action, edit-out state, emotion start/end, receiver-in, hand-off-out, cut type, audio bridge, reference combination, risk/fallback. Each field comes from the storyboard files.
- Reject any board with empty or garbled captions, a missing shot ID or time range, several shots mixed together, or a poster-like single image. Model-generated text is noise; re-render.
- A board is never the primary video input.

## Validation before hand-off

- every gate up to stage 7 is recorded as passed in `plan/gates.md`;
- every generation fits the model's length limit, and every merge is recorded;
- every shot card has every YAML key; action and emotion start/end are filled;
- every shot has receiver-in, hand-off-out, motion vector, spatial bridge, occlusion carrier, visual bridge and risk reduction;
- every neighbouring pair has a hand-off row and an edit-boundary row with cut type, matching logic, audio bridge, editor handling, risk and fallback;
- every recurring character, place and object uses its bible ID; every hero object has a master reference;
- every shot has an approved `keyframes/<id>.png` (and `_last.png` for `first_last`), reviewed against `keyframe_review.md`;
- the animatic has passed, and every video prompt was written after it;
- every image is in `image_log.md` with its engine and status; nothing promised is silently missing;
- language versions of the image prompts are in separate files and agree on IDs and facts.

## Reference files

- `references/storyboard_workflow.md` — detailed rules for each stage, hand-off and edit design, fallbacks.
- `references/pitfalls.md` — hard-won production rules by stage, each with its reason.
- `references/filmflow_handoff.md` — writing `manifest.yaml` and `prompts/video/<id>.txt` for the CLI.
- `references/runtime-and-platform.md` — agent and platform notes.
- `assets/production_package_spec.md` — folders, IDs, file names, file duties.
- `assets/storyboard_template.md` — fillable planning template.
- `assets/prompt_templates.md` — image and video prompt structures.
