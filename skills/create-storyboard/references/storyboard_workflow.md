# Create Storyboard: Workflow Reference

Detailed rules for stages 0–7 and the hand-off at stage 8. Stage numbers follow filmflow's `docs/workflow.md`. Production rules learned the hard way are collected in `pitfalls.md`.

## 0. Gates

A gate is a person's decision, not the agent's. For every stage:

1. Write the stage's files.
2. Show the person what changed and what is still open.
3. Wait for an explicit approval ("lock it", "approved", "go").
4. Record it in `plan/gates.md`: stage, the person's words, date.

If a later stage forces a change to a locked file (a bible fix found during keyframe review, say), reopen that gate in `gates.md`, make the change, list every downstream file it affects, and ask for the lock again.

## 1. Brief (stage 0)

Extract or ask for:

- video type: product film, short drama, long drama, period piece, sci-fi, animation, music video, explainer;
- target length, platform, audience, aspect ratio;
- tone, visual style, references, and taboos: content, references, brands or looks to avoid;
- budget: currency, total cap, per-run cap. These become the `budget` block of `filmflow.yaml` at hand-off;
- deliverables: plan only, plan plus keyframes, or the full path to a cut.

If the aspect ratio is missing, ask before any prompt or image. If the length cannot be inferred, ask before shot planning.

## 2. Script analysis (stage 1)

Work in this order:

1. Scene beats: where location, time, objective or emotional state change.
2. Dramatic beats: reveal, decision, reaction, reversal, product benefit, joke, impact, memory, confession.
3. Action beats: turn, reach, pick up, hand over, enter, exit, chase, fight, embrace, open a door, reveal an object.
4. Hand-off opportunities: where one shot can plant the next space, motion direction, visual token, occlusion or sound cue.
5. Cut opportunities: action punctuation, eyeline, insert, reaction, prop close-up, empty room, occlusion, sound cue.
6. Generation risks: identity drift, hand–prop interaction, multi-person blocking, fast action, axis or eyeline risk, scene change, faces that may trip content filters.

Do not turn every sentence into a shot. Design shots around what the edit needs.

## 3. Bible (stage 2)

The continuity bible is the source of truth for the whole film:

- character identity: face, age, build, hair, make-up, skin details;
- wardrobe: colours, layers, accessories, state (wet, torn, dirty);
- props and products: design, size, readable marks, position, how they are held. Mark every **hero object** (a recurring object the audience must recognise) — each gets one master reference sheet;
- place geography: entrances, exits, furniture, street direction, room layout;
- 180-degree axis: who is screen-left and screen-right, where the camera may stand, where the axis resets;
- eyelines: who looks where, what is seen, off-screen directions;
- screen direction: walking, running, vehicle direction, entry and exit sides;
- hand-off geography: doors, frames, windows, screens, props, light sources or foreground masses that can carry the viewer into the next shot;
- light, weather, time: source direction, colour temperature, rain, snow, fog, day or night;
- style: aspect ratio, lens feel, camera grammar, palette, texture.

Every prompt inherits these locks instead of restating them differently.

## 4. Storyboard (stage 3)

### 4.1 One shot, one generation

- A shot ID (`SH010`, `SH020`, …) is both the film shot and the generation unit, and becomes the manifest `id`.
- Exception: one generation may cover several shots only when all are low-risk, share the place, axis and action, and fit the model's length limit. Record the merge in `motion_budget.md` (`covers` column) with the reason. A merged generation still has one receive → action → hand-off design; never hide two unrelated scenes in one generation.

Length guidance:

- `1.5–2.5 s`: very quick insert or impact beat
- `2–4 s`: prop detail, product macro, reaction, cutaway
- `3–5 s`: establishing orientation, simple emotional beat
- `4–7 s`: physical action with a clear start and finish
- `6–10 s`: performance or dialogue beat with one action chain
- `8–12 s`: sustained atmosphere or controlled blocking
- `12–15 s`: stable long take only (and only if the model allows it)

`gen_seconds` is what you ask the model for; `edit_seconds` is what the cut uses. Leave 0.5–1 s of handle where you can.

### 4.2 Shot design

Each shot card answers:

- Why does this shot exist? What must the audience understand or feel?
- What exact action starts it, and what action or pause ends it?
- Which emotion starts and ends it?
- What does it receive from the previous shot, and what does it hand to the next?
- Which motion vector, spatial bridge, occlusion carrier or visual bridge makes the hand-off readable?
- Which references keep identity, place, props and action stable?
- How does it cut in, and how does it cut out?
- What will fail in generation, and what is the fallback?
- Which generation mode: `first` (one first frame), `first_last` (first and last frame), or `chain` (starts from the upstream shot's selected last frame)? See `filmflow_handoff.md`.

Shot types to use deliberately: establishing shot (lock the space before close coverage), over-the-shoulder (keep dialogue and eyelines readable), point of view (connect a gaze to the thing seen), reaction (absorb a discontinuity or an emotional turn), insert / prop close-up (hide a hand-off or an object-position mismatch), empty room / atmosphere (bridge time, space or mood), occlusion shot (a passing object, door, body, darkness, flash, smoke, rain, motion blur), close-up (anchor emotion when body continuity is unstable).

Avoid stacking major camera moves in one clip. If a shot needs a push, a pan and a reveal, split or simplify it.

### 4.3 Hand-off matrix

Write one row per neighbouring pair before any image is generated:

- hand-off ID (`HO_SH010_SH020`) and boundary;
- what the earlier clip hands off; what the next clip receives;
- spatial entrance or exit; motion vector; occlusion carrier;
- visual bridge; sound bridge;
- which generation seam it hides; fallback if it fails.

The earlier clip must not just finish itself. Its last usable moment exposes the next clip's foreground, doorway, object, light, direction, screen or sound, and the next clip begins by receiving it. That is more reliable than asking a model to interpolate between unrelated images.

Useful patterns:

- wipe by foreground: a body crosses the lens, a vehicle passes, a package fills the frame, a door frame wipes to black;
- space inheritance: a doorway becomes the next room's entrance, a window reflection becomes the exterior, a screen becomes the next shot;
- motion inheritance: same left-to-right movement, same push-in direction, the same object moving toward camera;
- shape and colour inheritance: round prop to round screen element, amber light to amber reflection, blue glow to blue doorway;
- sound inheritance: J-cut into the next ambience, L-cut of the previous line, a click, impact or footstep carrying the cut.

A deliberate hard cut states its contrast logic: joke, shock, emotional rupture, time jump or reveal.

### 4.4 Edit-boundary matrix

One row per neighbouring pair, derived from the hand-off row:

- boundary ID (`EB_SH010_SH020`) and its hand-off ID;
- earlier out point; next in point;
- cut type and matching logic; audio bridge;
- whether a frame match is required (no by default);
- editor handling (direct cut, sound overlap, trim, insert);
- risk; fallback cut.

Cut types: action match, eyeline match, screen-direction match, composition match, shot-size progression, reverse cut, reaction cut, insert, cutaway / empty shot, occlusion cut, J-cut, L-cut, continuous action (strictest; only when unavoidable).

If a cut has a strong hand-off and a visual or audio reason, strict frame matching is not required.

### 4.5 Reference matrix

For every shot list: the primary first frame (`KF_<id>_first`), the last frame if `first_last`, character, place and prop references, pose or expression references, the master reference of every hero object in frame, why each reference is needed, and which images must not be used as the primary input. A board with text, tables or several panels is never the primary input.

### 4.6 Edit plan and risks

`edit_plan.md` lists shot order, `edit_seconds`, trims at head and tail, the cut into the next shot, audio carry-over and rhythm notes in seconds. `risk_fallback.md` lists, per shot, the main risk, how a failure is recognised, the first and second fallback, and whether a new image is needed.

## 5. Image prompts (stage 4)

Write prompts in this order: character turnarounds, expression and pose sheets, place establishing and reverse angles, hero-object sheets, then one first-frame prompt per shot and a last-frame prompt for each `first_last` shot.

Priority inside a prompt:

1. Continuity locks
2. Receiver-in and hand-off-out state
3. Action state (start of the action for a first frame)
4. Emotion state
5. Geography, axis, eyeline, screen direction
6. Composition and camera
7. Light, style, texture, colour
8. Negative constraints

One language per file (`image_prompts.en.md`, `image_prompts.zh.md`, …). Every language version keeps the same IDs and facts; a translation never adds story details. Use the language the image model handles best for the final run.

## 6. Keyframes (stage 5)

- Generate reference sheets first and review them; nothing else may drift from them.
- Attach the relevant references to every keyframe request, including the master reference of every hero object in frame.
- Save every result to `candidates/` with its engine tag and version; log it in `image_log.md`.
- Review each candidate with `keyframe_review.md` (anatomy, face, story function, screen direction, cause and effect, stray text and symbols, marks or stains nobody asked for, identity against the sheet, hero object against its master). The full list and the reasons are in `pitfalls.md`.
- For a local flaw, edit with a single reference and patch back only the fixed region; do not regenerate an approved frame.
- Copy the approved frame to `keyframes/<id>.png` (and `<id>_last.png`). The gate is passed only when the person approves the set.

## 7. Animatic (stage 6)

The animatic is the film made of the approved keyframes, each held for its `edit_seconds`, cut against a temporary voice and the main sound cues. It costs nothing or almost nothing and finds most story and timing problems.

1. Fill `timing_sheet.md`: shot, keyframe, `edit_seconds`, voice line, sound cue, notes on rhythm (write beats in seconds).
2. Record or synthesise a temporary voice from `temp_voice.md`. Do not speed it up to fit; change the picture time or the line.
3. Assemble locally. Any editor works; with ffmpeg, one way is a short segment per still, then a concatenation:

   ```bash
   # one segment per shot, held for its edit_seconds (1280x720 assumes 16:9; use your ratio)
   ffmpeg -loop 1 -t 3.5 -i keyframes/SH010.png \
     -vf "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,fps=24,format=yuv420p" \
     -c:v libx264 plan/06_animatic/seg_SH010.mp4
   # list.txt sits next to the segments, one line per shot in order:  file 'seg_SH010.mp4'
   ffmpeg -f concat -i plan/06_animatic/list.txt -i plan/06_animatic/temp_voice.wav \
     -c:v copy -c:a aac plan/06_animatic/animatic.mp4
   ```

   Alternatively, once `filmflow init` has run and a manifest lists the shots, `filmflow animatic --out plan/06_animatic/animatic.mp4 --audio plan/06_animatic/temp_voice.wav` holds each keyframe for its `edit_seconds` in manifest order, with the temporary voice, and `filmflow boards --out plan/06_animatic/boards` draws one board per shot. Nothing is spent.

4. Watch it with the person. Note every problem in `animatic_review.md`: story gaps, missing shots, lines that do not fit, beats that need air.
5. Fix in the plan (storyboard, keyframes, timing), rebuild, watch again.

Gate: the person approves the animatic. Until then there is no video budget.

## 8. Video prompts (stage 7)

Write one prompt per shot while looking at its locked keyframe:

- describe motion from the frame that exists: who moves, how, from which state to which end state;
- one action chain and one main camera move;
- the end state and the hand-off token the editor will cut on;
- emotion start and end;
- for on-camera dialogue, the character speaks the line, phrased and timed to the voice-over (the voice is replaced in post);
- what must stay fixed, said positively ("the cup stays on the table"); many video models follow positive statements better than long lists of "no …";
- no `TODO` markers and no time (such as `6 s`) beyond the shot's `gen_seconds`: the CLI's preflight rejects both.

Keep the planning metadata (IDs, references, handles, audio plan) in `video_prompts.md`. Only the prompt text block is exported to `prompts/video/<id>.txt`.

## 9. Hand-off (stage 8)

See `filmflow_handoff.md`.

## 10. Failure and fallback design

Define the fallback before generation:

- identity drifts: strengthen the character reference, shorten the shot, switch to over-shoulder, insert or reaction, or rebuild the first frame;
- a hand–prop action fails: prop close-up, pose sheet, simpler start and end state, or split into reach + object close-up;
- the action feels rushed: lengthen within the model limit, simplify, or split into two shots;
- the space jumps: add an establishing or empty shot, rebuild the place keyframe, or avoid a continuity cut;
- the emotion jumps: add a reaction shot or carry the previous line across the cut (L-cut);
- the axis or eyeline flips: regenerate with explicit screen-left/right locks or insert a neutral shot to reset the axis;
- a product, logo or hero object deforms: use its master reference and macro shots, and reduce body interaction;
- a hand-off fails: move the cut to the strongest occlusion, add an insert, reaction or empty shot, rebuild only the first or last frame concerned, or make it a deliberate hard cut with a sound bridge.

Prefer fixes in the edit (trim, stabilise, re-time the picture) over paid regeneration when the take is otherwise usable.

## 11. Delivery checklist (planning)

- `plan/gates.md`
- `plan/00_brief/brief.md`
- `plan/01_script/script.md`, `analysis.md`
- `plan/02_bible/characters.md`, `places.md`, `props.md`, `style.md`, `continuity.md`
- `plan/03_storyboard/shot_list.md`, `shot_cards.md`, `motion_budget.md`, `reference_matrix.md`, `handoff_matrix.md`, `edit_boundaries.md`, `edit_plan.md`, `risk_fallback.md`
- `plan/04_image_prompts/image_prompts.<lang>.md`, `negative_prompts.md`
- `plan/05_keyframes/image_log.md`, `keyframe_review.md`, `refs/`, `candidates/`
- `plan/06_animatic/timing_sheet.md`, `temp_voice.md`, `animatic_review.md`
- `plan/07_video_prompts/video_prompts.md`
- `keyframes/<id>.png` for every shot (and `<id>_last.png` for `first_last`)
- at hand-off: `manifest.yaml`, `prompts/video/<id>.txt`

Before reporting, count the expected images and compare with the files on disk. If any is missing, generate it or name the blocker.
