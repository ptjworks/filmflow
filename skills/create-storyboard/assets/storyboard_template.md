# Planning Template

> A single-file template for the whole plan, for agents that prefer to draft in one place before splitting into the `plan/` folders. One shot = one image-to-video generation by default. Every generation fits the video model's length limit (worked example: Seedance, up to 15 s). Lengths follow the story; never average them out.

## 1. Brief (stage 0)

| Field | Value |
| --- | --- |
| Film ID | `<film-slug>` |
| Title |  |
| Type | short drama / ad / long drama / period / sci-fi / animation / product film / other |
| Target length |  |
| Aspect ratio | to confirm: 9:16 / 16:9 / 1:1 / other |
| Platform / use |  |
| Audience |  |
| Story goal |  |
| Style references |  |
| Taboos | content, references, brands or looks to avoid |
| Budget | currency, total cap, per-run cap |
| Video model limits | max clip length, modes (first frame, first+last frame), draft resolution |
| Deliverables | plan only / plan + keyframes / full path to a cut |

## 2. Script analysis (stage 1)

| Scene | Beat | Emotional change | Key action | Key information | Shot strategy | Cut / hand-off opportunity |
| --- | --- | --- | --- | --- | --- | --- |
| SC01 |  |  |  |  | establishing / reverse / insert / reaction / empty shot / foreground occlusion / follow in | eyeline cut / action cut / sound bridge / occlusion cut / light or space hand-off |

## 3. Bible (stage 2)

### 3.1 Characters

| ID | Name | Age / role | Face markers | Hair / make-up | Wardrobe lock | Posture / habits | Performance keywords | Must not change |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| C001 |  |  |  |  |  |  |  | face, hair, wardrobe |

### 3.2 Places

| ID | Name | Time state | Weather / environment | Light | Layout | Main camera direction | Key object positions | Must not change |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| S001 |  |  |  |  |  |  |  | light direction, layout |

### 3.3 Props and products

| ID | Name | Kind | Hero object? | Look lock | Material / colour | Size relation | How it is used | Master reference | Must not change |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| P001 |  | product / prop / tool / vehicle | yes / no |  |  |  |  | P001_master | shape, colour, markings |

### 3.4 Style

| Dimension | Setting |
| --- | --- |
| Look | realistic / animated / period / sci-fi / other |
| Palette |  |
| Light |  |
| Camera language |  |
| Texture |  |
| Aspect ratio |  |
| Image engine | the image model used for this look (one engine per look) |
| Global negatives | no face change, no wardrobe change, no malformed hands, no stray text, no logo distortion |

### 3.5 Continuity

| Dimension | Lock | Shots affected | How to check |
| --- | --- | --- | --- |
| Identity |  | C001 / C002 | against the turnaround and expression sheets |
| Wardrobe / hair |  | all | every keyframe |
| Place geography |  | S001 | establishing and reverse references |
| 180-degree axis |  | SH010–SH### | screen-left/right of each character, camera zone |
| Eyelines |  | SH010–SH### | every eyeline cut shows what is seen |
| Screen direction |  | SH010–SH### | entry and exit sides stay logical |
| Hand-off rule |  | SH010–SH### | each ending hands off; each opening receives |
| Hero objects |  | P001 | every frame and clip against the master reference |
| Light / weather / time |  | all | colour temperature, source direction, rain, wind |
| Palette / ratio / lens |  | all | every prompt inherits the same settings |

## 4. Reference sheets and keyframes to make

| Image ID | Kind | Owner | Purpose | View / framing | Needed | Prompt | Candidate path | Approved path |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| C001_turnaround | character turnaround | C001 | identity across shots | front, back, sides, three-quarter | yes |  |  |  |
| C001_expressions | expression sheet | C001 | performance consistency | nine expressions | for emotional scenes |  |  |  |
| C001_poses | pose sheet | C001 | action continuity | start, middle, end | for complex actions |  |  |  |
| S001_establishing | place establishing | S001 | space, light, direction | wide or main angle | yes |  |  |  |
| S001_reverse | place reverse angle | S001 | eyelines and axis | reverse direction | for dialogue or looks |  |  |  |
| P001_master | hero-object master | P001 | identical object everywhere | front, back, side, in hand, detail | for every hero object |  |  |  |
| KF_SH010_first | first frame | SH010 | primary video input | entry frame | yes |  |  | keyframes/SH010.png |
| KF_SH010_last | last frame | SH010 | target end frame | exact end composition | `first_last` only |  |  | keyframes/SH010_last.png |

## 5. Shot list (stage 3)

| Shot | Time | gen / edit s | Place | Purpose | Size | Move | Composition | Characters / props | Action start | Action end | Emotion start | Emotion end | Receiver-in | Hand-off-out | Mode | Risk / fallback |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SH010 | 0–4 s | 5 / 4 | S001 | establish space and goal | wide | follow / occlusion push / slow push-in | subject on left third | C001 / S001 / P001 |  |  |  |  | opening | plants the next space | first |  |

## 6. Shot cards

### SH010

```yaml
shot_id: SH010
scene_id: S001
covers: [SH010]
purpose: "establish the space, a goal or an emotional turn"
mode: first
after: null
gen_seconds: 5
edit_seconds: 4
shot_size: "wide / medium / close / insert"
camera_movement: "locked-off / slow push-in / pull-back reveal / lateral track / following track / foreground occlusion push / POV / over-shoulder / low-high angle / handheld micro-move / prop- or light-led"
composition: "subject position, foreground and background, eyeline, motion direction"
character_state: "pose, position, wardrobe, hands, relation to props"
action_start: "the exact body action at the start"
action_end: "the action or pause the editor can cut on"
emotion_start: ""
emotion_end: ""
receiver_in: "what this shot picks up from the previous one; 'opening' for the first shot"
handoff_out: "the visual, spatial, motion or sound clue handed to the next shot"
motion_vector: "main direction of character, camera or foreground"
spatial_bridge: "door, corridor, window, screen, prop, light source"
occlusion_carrier: "door frame, back of a character, darkness, foreground object, smoke, flare, screen pop-up; 'none' with a reason"
visual_bridge: "colour, shape, brightness, composition, foreground or prop carried over"
handoff_risk_reduction: "which seam this hides: identity, space, light, action or rhythm"
dialogue: "on-camera lines with their voice-over timing, or empty"
hero_objects: [P001]
reference_images:
  - C001_turnaround
  - S001_establishing
  - P001_master
first_frame: KF_SH010_first
last_frame: null
video_prompt: "written at stage 7, after the animatic passes"
prev_transition: "opening / how the previous shot cuts in"
next_transition: "how this shot cuts out"
edit_notes: "handles, J-cut / L-cut, sound bridge, rhythm in seconds"
risks:
  - "identity drift"
  - "action not finished"
fallback_plan: "shorter shot / prop insert / reaction shot / rebuild the first frame"
```

## 7. Motion budget

| Shot | gen s | Covers | Action chain | Action load | Camera method | Why this method | One action? | One move? | Handles | Verdict | Adjustment |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SH010 | 5 | SH010 |  | low / medium / high | follow / occlusion push / insert | serves action, space or hand-off | yes / no | yes / no | 0.5 s | workable / overloaded | shorten / split / move the cut |

## 8. Reference matrix

| Shot | First frame | Last frame | Characters | Place | Props / hero objects | Pose / expression | Why | Not to be used as primary input |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SH010 | KF_SH010_first | — | C001_turnaround | S001_establishing | P001_master | C001_poses | locks identity, space, object and start of action | any board with text |

## 9. Hand-off matrix

| Hand-off | Boundary | Earlier clip hands off | Next clip receives | Entrance / exit | Motion | Occlusion carrier | Visual bridge | Sound bridge | Seam it hides | Fallback |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| HO_SH010_SH020 | SH010 → SH020 |  |  | door / window / corridor / screen / prop / light | left-to-right / push-in / pull-out / far-to-near | door frame / back / darkness / screen / smoke / flare | same light colour / same shape / prop carried over | J-cut / L-cut / ambience / effect | space / action / light / identity | prop insert / reaction / empty shot |

## 10. Edit boundaries

| Boundary | Hand-off | Pair | Earlier out | Next in | Cut type | Matching logic | Audio bridge | Frame match? | Editor handling | Risk | Fallback cut |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| EB_SH010_SH020 | HO_SH010_SH020 | SH010 → SH020 |  |  | action / eyeline / direction / composition / reaction / insert / empty / occlusion / J-cut / L-cut | cites the hand-off row; never just "natural" |  | no / yes | straight cut / sound first / trim 0.5 s / insert close-up |  |  |

## 11. Keyframe review (stage 5)

| Shot | Candidate | Anatomy | Face | Story function | Screen direction | Cause → effect | Stray text / symbols / props | Unasked marks / stains | Identity vs sheet | Hero object vs master | Decision |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SH010 | KF_SH010_first__engine__v01 | ok / fix | ok / fix | ok / fix | ok / fix | ok / fix | none / found | none / found | ok / drift | ok / drift / n.a. | accept / local fix / redo |

## 12. Animatic (stage 6)

| Shot | Keyframe | edit s | Voice line | Sound cue | Rhythm note |
| --- | --- | --- | --- | --- | --- |
| SH010 | keyframes/SH010.png | 4 |  |  | e.g. let the sound finish before the line |

## 13. Video prompts (stage 7)

| Shot | Mode | First frame | Last frame / after | gen s | edit s | Main action | Camera move | End / hand-off state | Dialogue timing | Must stay fixed |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SH010 | first | keyframes/SH010.png | — | 5 | 4 |  |  |  |  | identity, wardrobe, light, object positions, direction |

## 14. Edit plan

| Order | Shot | edit s | Head trim | Tail trim | Cut | Audio carry-over | Rhythm note |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | SH010 | 4 | 0–0.5 s | 0.5 s | straight / match / insert / occlusion | J-cut / L-cut / ambience / music bridge |  |

## 15. Risks and fallbacks

| Shot | Main risk | How failure shows | First fallback | Second fallback | New image needed? |
| --- | --- | --- | --- | --- | --- |
| SH010 | drift / broken action / space jump / rushed | wrong face, action unfinished, no usable out point | trim or stabilise in the edit | insert or reaction shot; then a new input version | yes / no |
