# Prompt Templates

Structures for image prompts (stage 4) and video prompts (stage 7). Field labels are in English; when you write prompts in another language, translate the labels too and keep that language in its own file. Every language version keeps the same IDs and facts.

## 1. Image prompt structure

```text
Purpose: <character turnaround / expression sheet / pose sheet / place establishing / reverse angle / hero-object master / product hero / first frame / last frame / board panel>.
Subject ID: <C001 / S001 / P001 / SH010>.
Production purpose: <how this image keeps the video generation or the cut consistent>.
Attached references: <sheet IDs attached to this request, including the master of every hero object in frame>.
Continuity locks: <face, hair, wardrobe, props, layout, axis, eyeline, screen direction, light, weather, time>.
Image content: <who does what, where; whether the action is at its start, middle or end>.
Composition and camera: <shot size, angle, lens feel, subject placement, foreground and background, look room>.
Action state: <exact state of hands, head, body, props and eyeline>.
Hand-off state: <does this frame receive the previous shot, show the main action, or hand off to the next shot; name the visual, spatial, motion or sound clue>.
Emotion state: <expression and intensity>.
Light and colour: <time of day, light source, palette, contrast, texture>.
Style: <realistic, cinematic, animated, period, sci-fi, …>.
Technical: <high detail, clean hands, stable identity, readable product, no text unless it is an in-world mark drawn from a reference>.
Negative constraints: <no face change, no wardrobe change, no extra fingers, no prop deformation, no changed screen direction, no stray text or symbols>.
Output path: <plan/05_keyframes/candidates/<image-id>__<engine>__v01.png>.
```

## 2. Reference sheets

### Character turnaround

- The same character in one image: front, back, left, right, three-quarter.
- Clean neutral background; no strong emotion, no big gesture.
- Same person, same outfit, same hair, same make-up across every view.
- Period, sci-fi and animated characters also lock layers, materials, patterns, accessories and silhouette.

### Expression sheet

- Same character, same hair and wardrobe, a grid of expressions.
- Typical set: calm, smile, surprise, tension, anger, sadness, doubt, fear, resolve.
- Only the face and slight posture change; never age, face shape, hair or wardrobe.

### Pose sheet

- At least start, middle and end poses for each complex action: reach, pick up, hand over, run, turn, fall, fight, dance, embrace, draw, drive.
- Full or half body, simple background.
- State the screen direction: left to right, from deep in frame toward camera, out of a doorway.
- If the action carries a hand-off, add the hand-off pose and the receiving pose (a body wiping the lens, a hand pushing a prop into a close-up, a look turning toward the next space).

### Place establishing and reverse

- Lock layout, main camera direction, light direction, weather, time and key object positions.
- Dialogue, chases, shared looks and fights also need a reverse angle or a direction map.
- Note entrances, exits, character positions, prop positions and directions of movement.

### Hero-object master and products

- One master sheet per hero object: front, back, side, in hand, detail of any marks. Attach it to every request that shows the object.
- Products also need a hero view, a use-in-context view and a material macro.
- Lock brand marks, packaging, colour, shape and mark positions.
- In-world marks and signs are drawn into the frame from a reference, not pasted on later.

## 3. Keyframes

- First frame: the primary video input. Clean, no tables, no captions, no labels.
- Last frame: only for `first_last` shots that must land on an exact composition.
- Key-action panel: only for an optional board; never a video input.
- Every keyframe states character position, eyeline, hands, prop positions, light, direction of movement, and its receive or hand-off role.

## 4. Video prompt structure

Two parts per shot in `plan/07_video_prompts/video_prompts.md`. Only the prompt text is exported to `prompts/video/<id>.txt`.

Planning metadata (stays in the plan):

```text
Shot: <SH010>.
Mode: <first / first_last / chain>; after: <upstream shot, chain only>.
First frame: <keyframes/SH010.png>; last frame: <keyframes/SH010_last.png or none>.
gen_seconds: <requested, within the model limit>; edit_seconds: <used in the cut>; handles: <0.5–1 s where possible>.
Purpose: <why the shot exists in the edit>.
Receiver-in: <what this clip picks up from the previous one; "opening" for the first shot>.
Hand-off-out and edit-out token: <the visible thing the editor cuts on>.
Next-shot clue: <what the audience should half-expect next>.
Audio plan: <dialogue, ambience, effects, music; J-cut or L-cut>; stays in post.
Risks and fallback: <from risk_fallback.md>.
```

Prompt text (exported; written while looking at the locked keyframe):

```text
<Who> <does what>, starting from <the state in the frame> and ending <end state>.
<Emotion moves from … to …>, shown by <face / body detail>.
Camera: <one main move>, <speed>, <direction>.
At the end, <hand-off state: what is in frame for the next cut>.
<Character> says: "<line>" <phrased as in the voice-over: first phrase …, pause, second phrase …>.   (on-camera dialogue only)
Keep <identity, wardrobe, light, object positions, direction> unchanged; <hero object> stays <description from the master>.
```

Notes:

- Describe motion from the frame that exists; do not re-describe the whole picture.
- One action chain, one camera move.
- Say what must stay fixed in positive terms; many video models follow those better than long lists of "no …".
- Do not ask for subtitles, voice-over or music in the picture; they stay in post.
- The exported text must contain no `TODO` and no time beyond `gen_seconds`; `filmflow preflight` rejects both.
- Effects, title cards and on-picture lettering may be tried in the generator first (see `references/pitfalls.md`).

## 5. Hand-off row structure

```text
Hand-off ID: <HO_SH010_SH020>.
Boundary: <SH010 → SH020>.
Earlier clip hands off: <what is seen or heard at the end>.
Next clip receives: <how the opening picks it up>.
Entrance / exit: <door, corridor, window, screen, product surface, light source, object direction>.
Motion vector: <left-to-right, right-to-left, push-in, pull-back, up, down, toward or away from camera>.
Occlusion carrier: <door frame, body crossing the lens, dark foreground, smoke, flare, vehicle, package, screen layer; "none" with a reason>.
Visual bridge: <matched colour, shape, brightness, texture, composition, object position, foreground mass>.
Sound bridge: <J-cut or L-cut with ambience, dialogue, music, footsteps, click, impact, product sound>.
Seam it hides: <identity, light, space, hands, object position, rhythm>.
Fallback: <insert, reaction, prop close-up, empty shot, new first or last frame, shorter clip>.
```

## 6. Edit-boundary row structure

```text
Edit boundary ID: <EB_SH010_SH020>.
Boundary: <SH010 → SH020>; hand-off: <HO_SH010_SH020>.
Earlier out point: <image, action, emotion, sound at the end>.
Next in point: <image, action, emotion, sound at the start>.
Cut type: <action match / eyeline match / screen-direction match / composition match / shot-size progression / reaction / insert / cutaway / empty shot / occlusion cut / hard cut / J-cut / L-cut / continuous action>.
Why it cuts: <cite the hand-off: visual match, action punctuation, cause and effect, sound carry-over, direction, rhythm>.
Audio bridge: <ambience, dialogue, music, footsteps, object sound, impact>.
Frame match required: <no by default; yes only for continuous action>.
Editor handling: <straight cut / sound overlap / trim 0.5 s / insert close-up / short dissolve>.
Risk: <identity jump, object jump, rhythm break, axis flip, eyeline mismatch, light jump>.
Fallback cut: <insert, reaction, prop close-up, empty shot, new keyframe; never vague model interpolation>.
```

## 7. Board panel prompt (optional boards only)

Image models make only clean panels. The final board's layout and every readable field are rendered by deterministic local tooling from the storyboard files. Never accept a model-made board with text as a deliverable, and never merge several shots into one board.

```text
Purpose: clean storyboard panel source.
Shot: <SH010>, <time range>, <gen_seconds> s.
Attached references: <sheets and keyframes>.
Panel role: <START / KEY ACTION / EDIT OUT / HANDOFF>; one clean panel per request.
Content: <receiver-in, start, key action, out point or hand-off; character state, prop positions, emotion>.
Composition: clean cinematic frame; no text, no tables, no captions, no arrows, no panel borders.
Continuity locks: <identity, wardrobe, layout, props, colour, light, axis, eyeline, direction>.
Negative constraints: no finished board layout, no whole-film overview, no labels or empty caption boxes, no poster image, no multi-action collage.
Output path: plan/05_keyframes/boards/panels/<SH010>_<start|key|out|handoff>.png
```

Board contents, rendered locally: header (project, shot ID, time range, place, time, weather, style, ratio), panels (`START`, `KEY ACTION`, `EDIT OUT`, optional `HANDOFF`), camera block, action block (start, key, end, emotion), edit block (out point, cut type, audio bridge), continuity block (receiver-in, hand-off-out, references, risk, fallback). Re-render any board with empty or garbled captions, a missing ID or time range, mixed shots or a poster-like single image.

## 8. General negative prompt

```text
No face change, no age change, no hairstyle change, no wardrobe change, no packaging change, no distorted logo or marks, no stray or garbled text, no extra fingers, no malformed hands, no limbs passing through objects, no sudden scene change, no lighting jump, no axis flip, no eyeline mismatch, no wrong screen direction, no over-smoothed skin, no low resolution, no watermark, no subtitles.
```
