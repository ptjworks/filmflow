# Planning Package: Folders, IDs and File Names

## 1. Film folder

One folder per film. It is both the planning package (this skill) and the filmflow project folder (the CLI).

```text
<film-slug>/
├── plan/                                 written by this skill, stages 0–7
│   ├── gates.md                          who approved which stage, when
│   ├── 00_brief/
│   │   └── brief.md
│   ├── 01_script/
│   │   ├── script.md
│   │   └── analysis.md
│   ├── 02_bible/
│   │   ├── characters.md
│   │   ├── places.md
│   │   ├── props.md
│   │   ├── style.md
│   │   └── continuity.md
│   ├── 03_storyboard/
│   │   ├── shot_list.md
│   │   ├── shot_cards.md
│   │   ├── motion_budget.md
│   │   ├── reference_matrix.md
│   │   ├── handoff_matrix.md
│   │   ├── edit_boundaries.md
│   │   ├── edit_plan.md
│   │   └── risk_fallback.md
│   ├── 04_image_prompts/
│   │   ├── image_prompts.en.md           one file per prompt language
│   │   └── negative_prompts.md
│   ├── 05_keyframes/
│   │   ├── refs/                         reference sheets: characters, places, hero objects
│   │   ├── candidates/                   every generated image, never overwritten
│   │   ├── boards/                       optional per-shot boards (and boards/panels/)
│   │   ├── image_log.md
│   │   └── keyframe_review.md
│   ├── 06_animatic/
│   │   ├── timing_sheet.md
│   │   ├── temp_voice.md
│   │   └── animatic_review.md            (animatic.mp4 and segments stay local)
│   └── 07_video_prompts/
│       └── video_prompts.md
├── keyframes/                            approved frames: <id>.png, <id>_last.png
├── prompts/video/<id>.txt                written at hand-off (stage 8)
├── manifest.yaml                         created by `filmflow init`, shot list written at hand-off
├── filmflow.yaml                         created by `filmflow init`; caps and providers set by a person
└── .filmflow/                            CLI runtime state
```

The scaffold script creates `plan/` and an empty `keyframes/`. Everything below `keyframes/` in the tree belongs to the hand-off and the CLI.

## 2. Default production logic

- One shot = one video generation by default; the shot ID is the manifest `id`.
- Every generation fits the video model's length limit (worked example: Seedance on Volcengine Ark, up to 15 s). Lengths follow the story, action load, emotional rhythm and information density.
- A generation may cover several shots only for low-risk inserts, a single set-up with micro-performance, or when the user asks; record it in `motion_budget.md`.
- "Storyboard images" means per-shot deliverables: keyframes, and boards if wanted. Overview sheets are review-only and never count.
- Boards are optional. When made, the image model makes clean panels only; layout and readable text are rendered deterministically.
- Each shot has action start/end, emotion start/end, receiver-in, hand-off-out and an edit out point before any prompt is written.
- Hand-off design comes first, then edit boundaries, then images. Editable boundaries are the default; strict frame continuity is the exception.
- Image prompts before keyframes; keyframe review before the animatic; the animatic before video prompts; video prompts before hand-off.

## 3. ID rules

| Kind | Format | Example | Notes |
| --- | --- | --- | --- |
| Character | `C###` | `C001` | person or personified character |
| Place | `S###` | `S001` | location with its time state |
| Prop / product | `P###` | `P001` | product, tool, vehicle, key object; mark hero objects in the bible |
| Shot | `SH###` | `SH010` | steps of ten; also the generation unit and manifest `id` |
| Hand-off | `HO_<shot>_<shot>` | `HO_SH010_SH020` | baton pass between neighbouring shots |
| Edit boundary | `EB_<shot>_<shot>` | `EB_SH010_SH020` | cut between neighbouring shots |
| Keyframe | `KF_<shot>_<role>` | `KF_SH010_first` | `first`, `last`; `key` only for a board panel |
| Reference sheet | `<owner>_<kind>` | `C001_turnaround`, `P001_master` | `turnaround`, `expressions`, `poses`, `establishing`, `reverse`, `master` |
| Pose | `A_<character>_<action>` | `A_C001_turn_head` | start / middle / end pose |
| Board | `<shot>_board_<time-range>` | `SH010_board_0-5s` | optional review board, never a video input |

## 4. File names

```text
plan/05_keyframes/refs/<sheet-id>__<engine>__v01.png
plan/05_keyframes/candidates/<image-id>__<engine>__v01.png
plan/05_keyframes/candidates/<image-id>__<engine>__<lang>__v01.png    when comparing prompt languages
plan/05_keyframes/boards/<shot>_board_<time-range>.png
plan/05_keyframes/boards/panels/<shot>_<start|key|out|handoff>.png
keyframes/<shot>.png                                                  approved first frame
keyframes/<shot>_last.png                                             approved last frame (first_last)
prompts/video/<shot>.txt                                              video prompt text only
```

- `<engine>` is a short tag for the image model and version that made the file. Record the full name in `image_log.md`.
- Failed images become `v02`, `v03`; never overwrite a candidate.
- Approved frames are copies; the candidate stays where it was, so the log stays true.
- Overview boards, if asked for, go to `plan/05_keyframes/boards/overview/` and are marked review-only in `image_log.md`.

## 5. File duties

| File | Purpose |
| --- | --- |
| `gates.md` | one row per stage: status, the person's approval in their words, date |
| `brief.md` | type, length, ratio, platform, tone, taboos, budget, deliverables |
| `analysis.md` | scene, dramatic and action beats; hand-off and cut opportunities; generation risks |
| `continuity.md` | locks for identity, wardrobe, hair, props, geography, axis, eyelines, direction, light, weather, time, colour, ratio |
| `shot_list.md` | one row per shot: timing, purpose, size, move, action and emotion ends, hand-off, mode |
| `shot_cards.md` | one card per shot with the full YAML schema |
| `motion_budget.md` | per generation: action load, camera method, merges and their reasons, verdict |
| `reference_matrix.md` | per shot: primary first frame, last frame, references and why |
| `handoff_matrix.md` | per neighbouring pair: what is handed off and received, and how |
| `edit_boundaries.md` | per neighbouring pair: cut type, matching logic, audio bridge, fallback |
| `edit_plan.md` | order, `edit_seconds`, trims, audio carry-over, rhythm in seconds |
| `risk_fallback.md` | per shot: risk, how failure is recognised, first and second fallback |
| `image_prompts.<lang>.md` | reference-sheet prompts, then first/last-frame prompts, one language per file |
| `image_log.md` | every image: id, purpose, engine, prompt, references attached, status |
| `keyframe_review.md` | the stage 5 checklist per shot and the decision |
| `timing_sheet.md` | the animatic: shot, keyframe, seconds, voice line, sound cue, notes |
| `temp_voice.md` | the temporary voice script, phrased as it will be read |
| `animatic_review.md` | problems found in the animatic and their fixes; the approval |
| `video_prompts.md` | per shot: metadata plus the prompt text block exported at hand-off |

## 6. Shot card YAML schema

Every shot card contains:

```yaml
shot_id: SH010
scene_id: S001
covers: [SH010]
purpose: ""
mode: first
after: null
gen_seconds: 5
edit_seconds: 4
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
dialogue: ""
hero_objects: []
reference_images: []
first_frame: KF_SH010_first
last_frame: null
video_prompt: ""
prev_transition: ""
next_transition: ""
edit_notes: ""
risks: []
fallback_plan: ""
```

## 7. Hand-off principles

- Every neighbouring pair has a row in `handoff_matrix.md` before any image is made.
- The earlier clip does more than finish its action: its ending reveals the next clip's foreground, entrance, motion direction, space, light, colour, shape, prop, screen or sound.
- The next clip does not start from nowhere: its opening receives that occlusion, light, shape, direction, eyeline, action, prop or sound.
- Common carriers: a body or object crossing the lens, a door frame or darkness, a corridor, window or screen as an entrance, same-direction motion, matching composition, a shared light colour, a prop close-up, a screen pop-up, ambience, J-cut, L-cut.
- A hard cut must say why: rhythm hit, emotional rupture or information jump, never "no hand-off designed".

## 8. Edit-boundary principles

- Every neighbouring pair has a row in `edit_boundaries.md`.
- Editable boundaries by default; no strict first/last frame continuity unless the action must continue across the cut.
- Prefer action match, eyeline match, direction match, composition match, shot-size progression, reaction, insert, prop close-up, empty shot, occlusion cut, hard cut, J-cut, L-cut.
- Each row names the hand-off ID, earlier out point, next in point, cut type, matching logic, audio bridge, whether a frame match is needed, editor handling, risk and fallback cut.
- Only an action that must continue across the cut justifies a `first_last` or `chain` shot designed for a frame match.

## 9. Camera choice

- One main camera move per clip, chosen for a reason, not a habitual static shot or push-in.
- First decide the purpose (show the space, follow the action, create occlusion, receive an eyeline, show the product, raise emotion, hide a seam), then the method.
- Options: locked-off, slow push-in, pull-back reveal, lateral track, following track, foreground occlusion push, POV, over-shoulder, low or high angle, handheld micro-move, door-frame peek, prop-led, light-led, screen-layer occlusion.
- Complex orbits, large crane moves, crossing multi-person blocking, repeated zooms or cut-like multi-angle coverage do not belong in a single generation.

## 10. Order of work

1. Confirm ratio, length, platform, type, style, taboos and budget (stage 0).
2. Script and `analysis.md` (stage 1).
3. Bibles, including hero objects (stage 2).
4. Storyboard: shot list, shot cards, motion budget, reference matrix, hand-off matrix, edit boundaries, edit plan, risks (stage 3).
5. Image prompts: reference sheets first, then first and last frames; one language per file (stage 4).
6. Reference sheets, then keyframes; review; approved frames to `keyframes/` (stage 5).
7. Animatic with a temporary voice; review until it passes (stage 6).
8. Video prompts against the locked keyframes (stage 7).
9. Hand-off: `manifest.yaml`, `prompts/video/<id>.txt`, dry run (stage 8).

## 11. Validation checklist

- `gates.md` shows stages 0–7 passed, each with the person's approval.
- Every generation fits the length limit; merges are recorded.
- Every shot card has every YAML key, with action and emotion start/end filled.
- Every shot has receiver-in, hand-off-out, motion vector, spatial bridge, occlusion carrier, visual bridge and risk reduction.
- Every shot has an approved first frame (and last frame for `first_last`) and a reference combination.
- Every neighbouring pair has a hand-off row that says more than "natural transition", and an edit-boundary row with cut type, matching logic, audio bridge and fallback.
- The continuity bible covers identity, wardrobe, hair, props, geography, axis, eyelines, direction, light, weather, time, colour and ratio; every hero object has a master reference.
- No board is used as the primary video input; any board was assembled deterministically and has no empty or garbled captions.
- Image prompts in different languages are in separate files and agree.
- Every image in `image_log.md` has a path, an engine and a status.
