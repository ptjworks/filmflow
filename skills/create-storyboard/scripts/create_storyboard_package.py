#!/usr/bin/env python3
"""Create the planning folders of a film for the create-storyboard skill.

Writes ``<root>/<slug>/plan/`` (stages 0-7 of the filmflow workflow) and an
empty ``<root>/<slug>/keyframes/`` for approved frames. It never writes
``filmflow.yaml``, ``manifest.yaml`` or ``prompts/video/``: those belong to the
hand-off at stage 8 and to the filmflow command line.

Standard library only; Python 3.10+.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
LANG_RE = re.compile(r"^[a-z]{2,3}(-[A-Za-z0-9]{2,8})?$")

DIRECTORIES = [
    "plan/00_brief",
    "plan/01_script",
    "plan/02_bible",
    "plan/03_storyboard",
    "plan/04_image_prompts",
    "plan/05_keyframes/refs",
    "plan/05_keyframes/candidates",
    "plan/06_animatic",
    "plan/07_video_prompts",
    "keyframes",
]


def write_file(path: Path, content: str, force: bool) -> bool:
    """Write ``content`` to ``path``; return False if an existing file was kept."""
    if path.exists() and not force:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content.strip() + "\n", encoding="utf-8")
    return True


def make_context(args: argparse.Namespace) -> dict[str, str]:
    return {
        "slug": args.slug,
        "title": args.title or args.slug,
        "duration": args.duration or "to confirm",
        "aspect": args.aspect or "to confirm",
        "video_type": args.video_type or "to confirm",
    }


GATES = """
# Gates

A gate is passed only when a person approves it in their own words. The agent records the approval here; it never marks a gate on its own. Reopen a gate (status `open`, note why) when a later stage forces a change to its files.

| # | Stage | Status | Approval (the person's words) | Date | Notes |
| --- | --- | --- | --- | --- | --- |
| 0 | Brief | open |  |  |  |
| 1 | Script | open |  |  |  |
| 2 | Bible | open |  |  | lock before any prompt |
| 3 | Storyboard | open |  |  |  |
| 4 | Image prompts | open |  |  | spot check |
| 5 | Keyframes | open |  |  | keyframe review; spends on images |
| 6 | Animatic | open |  |  | no video budget until passed |
| 7 | Video prompts | open |  |  |  |
| 8 | Hand-off | open |  |  | the person approves the dry-run estimate |
"""


def render_brief(ctx: dict[str, str]) -> str:
    return f"""
# Brief

| Field | Value |
| --- | --- |
| Film ID | `{ctx["slug"]}` |
| Title | {ctx["title"]} |
| Type | {ctx["video_type"]} |
| Target length | {ctx["duration"]} |
| Aspect ratio | {ctx["aspect"]} |
| Platform / use | TBD |
| Audience | TBD |
| Story goal | TBD |
| Tone and style references | TBD |
| Taboos | TBD: content, references, brands or looks to avoid |
| Budget | TBD: currency, total cap, per-run cap (the person sets these in `filmflow.yaml` at hand-off) |
| Video model limits | TBD: max clip length, first / first+last frame modes, draft resolution. Worked example: Seedance, clips up to 15 s |
| Deliverables | TBD: plan only / plan + keyframes / full path to a cut |
"""


SCRIPT = """
# Script

Paste the script, product brief, narration, dialogue or idea here.
"""


ANALYSIS = """
# Script analysis

| Scene | Beat | Emotional change | Key action | Key information | Shot strategy | Cut / hand-off opportunity |
| --- | --- | --- | --- | --- | --- | --- |
| SC01 | TBD | TBD | TBD | TBD | establishing / reverse / insert / reaction / empty shot / foreground occlusion / follow in | action cut / eyeline cut / sound bridge / occlusion cut / light or space hand-off |

## Generation risks

| Risk | Scenes / characters | Cause | Prevention |
| --- | --- | --- | --- |
| Identity drift | TBD | clips generated independently | turnaround, expression sheet, locked first frames |
| Broken action | TBD | an action that spans two clips | designed action match, insert or reaction |
| Space jump | TBD | unclear geography | establishing and reverse references, 180-degree axis lock |
| Hero object changes | TBD | a recurring object redrawn each time | one master reference attached to every request |
| Failed hand-off | TBD | the earlier clip's end plants nothing for the next | occlusion, light, prop, screen or sound bridge |
| Content filter on faces | TBD | provider filters | plan an alternative framing; never alter an image to pass a filter |
"""


CHARACTERS = """
# Characters

| ID | Name | Age / role | Face markers | Hair / make-up | Wardrobe lock | Posture / habits | Performance keywords | Must not change |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| C001 | TBD | TBD | TBD | TBD | TBD | TBD | TBD | face, hair, wardrobe |
"""


PLACES = """
# Places

| ID | Name | Time state | Weather / environment | Light | Layout | Main camera direction | Key object positions | Must not change |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| S001 | TBD | TBD | TBD | TBD | TBD | TBD | TBD | light direction, layout |
"""


PROPS = """
# Props and products

Mark every hero object (a recurring object the audience must recognise). Each hero object has one master reference sheet, attached to every image request that shows it.

| ID | Name | Kind | Hero object? | Look lock | Material / colour | Size relation | How it is used | Master reference | Must not change |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| P001 | TBD | product / prop / tool / vehicle | yes / no | TBD | TBD | TBD | TBD | P001_master | shape, colour, markings |
"""


def render_style(ctx: dict[str, str]) -> str:
    return f"""
# Style

| Dimension | Setting |
| --- | --- |
| Look | TBD |
| Palette | TBD |
| Light | TBD |
| Camera language | TBD |
| Texture | TBD |
| Aspect ratio | {ctx["aspect"]} |
| Image engine | TBD: the image model used for this look; keep one engine per look |
| Global negatives | no face change, no wardrobe change, no packaging change, no malformed hands, no stray text, no watermark |
"""


CONTINUITY = """
# Continuity

| Dimension | Lock | Shots affected | How to check |
| --- | --- | --- | --- |
| Identity | TBD | C001 | against the turnaround, expression sheet and approved first frames |
| Wardrobe / hair | TBD | all | every keyframe |
| Place geography | TBD | S001 | establishing and reverse references, main camera direction |
| 180-degree axis | TBD | SH010-SH### | screen-left/right of each character, camera zone |
| Eyelines | TBD | SH010-SH### | every eyeline cut shows what is seen |
| Screen direction | TBD | SH010-SH### | entry and exit sides stay logical |
| Hand-off rule | TBD | SH010-SH### | each ending hands off a clue; each opening receives it |
| Hero objects | TBD | P001 | every frame and every clip against the master reference |
| Light / weather / time | TBD | all | colour temperature, source direction, rain, wind |
| Palette / ratio / lens | TBD | all | every prompt inherits the same settings |

## Axis and space notes

- Main axis: TBD.
- Allowed camera zone: TBD.
- Shots that reset the axis: TBD.
- Screen-direction lock: TBD.
- Hand-off carriers available: door frames, corridors, windows, screens, props, light sources, foreground occlusion, ambience.
"""


SHOT_LIST = """
# Shot list

Shot IDs go in steps of ten (SH010, SH020, ...) so inserts fit later. One shot = one generation unless `motion_budget.md` records a merge. Production order is this order.

| Shot | Time | gen / edit s | Place | Purpose | Size | Move | Composition | Characters / props | Action start | Action end | Emotion start | Emotion end | Receiver-in | Hand-off-out | Mode | Risk / fallback |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SH010 | 0-TBD | TBD / TBD | S001 | TBD | wide / medium / close / insert | locked-off / slow push-in / pull-back reveal / lateral track / following track / foreground occlusion push / POV / over-shoulder | TBD | C001 / S001 / P001 | TBD | TBD | TBD | TBD | opening | TBD | first / first_last / chain | TBD |
"""


SHOT_CARDS = """
# Shot cards

One card per shot. `video_prompt` stays empty until stage 7, after the animatic has passed.

## SH010

```yaml
shot_id: SH010
scene_id: S001
covers: [SH010]
purpose: "TBD"
mode: first
after: null
gen_seconds: 5
edit_seconds: 4
shot_size: "wide / medium / close / insert"
camera_movement: "locked-off / slow push-in / pull-back reveal / lateral track / following track / foreground occlusion push / POV / over-shoulder / low-high angle / handheld micro-move / prop- or light-led"
composition: "TBD: subject position, eyeline, motion direction, foreground and background"
character_state: "TBD: pose, position, wardrobe, hands, relation to props"
action_start: "TBD: the exact body action at the start"
action_end: "TBD: the action or pause the editor can cut on"
emotion_start: "TBD"
emotion_end: "TBD"
receiver_in: "opening / TBD: what this shot picks up from the previous one"
handoff_out: "TBD: the visual, spatial, motion or sound clue handed to the next shot"
motion_vector: "TBD: main direction of character, camera or foreground"
spatial_bridge: "TBD: door, corridor, window, screen, prop, light source"
occlusion_carrier: "TBD: door frame, back of a character, darkness, foreground object, smoke, flare, screen layer; 'none' with a reason"
visual_bridge: "TBD: colour, shape, brightness, composition, foreground or prop carried over"
handoff_risk_reduction: "TBD: which seam this hides (identity, space, light, action, rhythm)"
dialogue: ""
hero_objects: []
reference_images:
  - C001_turnaround
  - S001_establishing
first_frame: KF_SH010_first
last_frame: null
video_prompt: ""
prev_transition: "opening / TBD"
next_transition: "TBD"
edit_notes: "TBD: handles, J-cut / L-cut, sound bridge, rhythm in seconds"
risks:
  - "identity drift"
  - "action not finished"
fallback_plan: "shorter shot / prop insert / reaction shot / rebuild the first frame"
```
"""


MOTION_BUDGET = """
# Motion budget

One row per generation. `Covers` lists more than one shot only for an approved merge; give the reason.

| Shot | gen s | Covers | Merge reason | Action chain | Action load | Emotional load | Camera method | Why this method | One action? | One move? | Handles | Verdict | Adjustment |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SH010 | TBD | SH010 | - | TBD | low / medium / high | low / medium / high | follow / occlusion push / insert | serves action, space or hand-off | yes / no | yes / no | 0.5-1 s | workable / overloaded | shorten / split / move the cut |
"""


REFERENCE_MATRIX = """
# Reference matrix

| Shot | First frame | Last frame | Characters | Place | Props / hero objects | Pose / expression | Why | Not to be used as primary input |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SH010 | KF_SH010_first | - | C001_turnaround | S001_establishing | P001_master | C001_poses | locks identity, space, object and start of action | any board with text or several panels |
"""


HANDOFF_MATRIX = """
# Hand-off matrix

One row per neighbouring pair, written before any image is generated. The earlier clip's ending hands off a clue for the next space, motion, image or sound; the next clip's opening receives it. Never just "natural transition".

| Hand-off | Boundary | Earlier clip hands off | Next clip receives | Entrance / exit | Motion | Occlusion carrier | Visual bridge | Sound bridge | Seam it hides | Fallback |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| HO_SH010_SH020 | SH010 -> SH020 | TBD | TBD | door / window / corridor / screen / prop / light | left-to-right / push-in / pull-out / far-to-near | door frame / back / darkness / screen / smoke / flare | same light colour / same shape / prop carried over | J-cut / L-cut / ambience / effect | space / action / light / identity | prop insert / reaction / empty shot / new keyframe |
"""


EDIT_BOUNDARIES = """
# Edit boundaries

One row per neighbouring pair, citing its hand-off row. Editable boundaries by default; a strict frame match only when the action must continue across the cut.

| Boundary | Hand-off | Pair | Earlier out | Next in | Cut type | Matching logic | Audio bridge | Frame match? | Editor handling | Risk | Fallback cut |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| EB_SH010_SH020 | HO_SH010_SH020 | SH010 -> SH020 | TBD | TBD | action / eyeline / direction / composition / reaction / insert / empty / occlusion / J-cut / L-cut | cites the hand-off row | TBD | no / yes | straight cut / sound first / trim 0.5 s / insert close-up | image jump / rhythm break / axis flip | insert / reaction / new keyframe |
"""


EDIT_PLAN = """
# Edit plan

Write rhythm in seconds, not adjectives. Fix length in the edit, never by re-generating.

| Order | Shot | edit s | Head trim | Tail trim | Cut into next | Audio carry-over | Hand-off to keep | Rhythm note |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | SH010 | TBD | 0-0.5 s | 0.5 s | straight / match / insert / occlusion | J-cut / L-cut / ambience / music bridge | do not trim away the hand-off token | TBD |
"""


RISK_FALLBACK = """
# Risks and fallbacks

Prefer fixes in the edit (trim, stabilise, re-time the picture) over paid regeneration.

| Shot | Main risk | How failure shows | First fallback | Second fallback | New image needed? |
| --- | --- | --- | --- | --- | --- |
| SH010 | drift / broken action / space jump / failed hand-off / rushed | wrong face, action unfinished, no usable out point, no hand-off clue | trim or stabilise in the edit | insert, reaction or empty shot; then a new input version | yes / no |
"""


def render_image_prompts(lang: str, primary: str) -> str:
    if lang == primary:
        intro = (
            f"Primary prompt language: `{lang}`. Reference sheets first, then one first-frame "
            "prompt per shot (and a last-frame prompt for `first_last` shots). Structure: "
            "`assets/prompt_templates.md` in the skill."
        )
    else:
        intro = (
            f"Write this file entirely in `{lang}`, labels included. Keep the same IDs, order and "
            f"facts as `image_prompts.{primary}.md`; a translation never adds story details."
        )
    return f"""
# Image prompts ({lang})

{intro}

## C001_turnaround

Purpose: character turnaround reference.
Subject ID: C001.
Production purpose: keep face, hair, wardrobe and posture identical across every shot.
Attached references: none (this is the source reference).
Continuity locks: TBD.
Image content: the same character in the same outfit and hair, front, back, left, right and three-quarter views.
Composition and camera: clean neutral background, full-body character sheet.
Action state: neutral standing pose.
Emotion state: calm.
Light and colour: TBD.
Style: TBD.
Technical: high detail, stable identity, clear wardrobe details, no text.
Negative constraints: no face change, no age change, no outfit change, no stray text.
Output path: plan/05_keyframes/refs/C001_turnaround__<engine>__v01.png

## P001_master

Purpose: hero-object master reference.
Subject ID: P001.
Production purpose: the object must look identical in every frame and clip.
Attached references: none (this is the source reference).
Image content: the object alone, front, back, side, in a hand for scale, and a detail of any marks.
Technical: high detail, exact shape, colour and marks, neutral background.
Negative constraints: no extra parts, no changed marks, no stray text.
Output path: plan/05_keyframes/refs/P001_master__<engine>__v01.png

## KF_SH010_first

Purpose: first frame.
Subject ID: SH010.
Production purpose: primary video input; locks the shot's entry point.
Attached references: C001_turnaround, S001_establishing, P001_master (if in frame).
Continuity locks: face, wardrobe, layout, prop positions, light, axis, eyeline, screen direction.
Image content: TBD.
Composition and camera: TBD.
Action state: start of the action: TBD.
Hand-off state: opening / TBD: what this frame receives from the previous shot.
Emotion state: emotion at the start: TBD.
Light and colour: TBD.
Style: TBD.
Technical: high detail, clean frame, no captions or labels, suitable as a video first frame.
Negative constraints: no face change, no outfit change, no extra fingers, no wrong screen direction, no stray text, no subtitles.
Output path: plan/05_keyframes/candidates/KF_SH010_first__<engine>__v01.png
"""


NEGATIVE_PROMPTS = """
# Negative prompts

Use with image models that accept negatives. For video prompts, prefer saying what must stay fixed in positive terms.

```text
No face change, no age change, no hairstyle change, no wardrobe change, no packaging change, no distorted logo or marks, no stray or garbled text, no extra fingers, no malformed hands, no limbs passing through objects, no sudden scene change, no lighting jump, no axis flip, no eyeline mismatch, no wrong screen direction, no over-smoothed skin, no low resolution, no watermark, no subtitles.
```
"""


IMAGE_LOG = """
# Image log

Every generated image, including rejects. `Engine` is the image model and version that made the file. Status: pending / accepted / fix / rejected / blocked.

| Image ID | File | Purpose | Engine | Prompt | References attached | Status | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| C001_turnaround | refs/C001_turnaround__<engine>__v01.png | character reference | TBD | image_prompts.en.md#C001_turnaround | - | pending | |
| P001_master | refs/P001_master__<engine>__v01.png | hero-object master | TBD | image_prompts.en.md#P001_master | - | pending | |
| KF_SH010_first | candidates/KF_SH010_first__<engine>__v01.png | first frame | TBD | image_prompts.en.md#KF_SH010_first | C001_turnaround, S001_establishing | pending | approved copy: keyframes/SH010.png |

Before reporting, count the expected images and compare them with the files on disk. Mark anything missing as `blocked` with the reason.
"""


KEYFRAME_REVIEW = """
# Keyframe review (stage 5 gate)

Check every candidate before it is copied to `keyframes/`. See `references/pitfalls.md` in the skill for why each check matters.

Checklist per frame:

- anatomy: arm and finger count, both hands, no merged limbs
- face: natural, matches the character sheet
- story function: the frame shows what the shot card asks for
- screen direction and eyeline: consistent with the axis and the neighbouring shots
- cause and effect: no result before its action
- stray text, symbols, logos or props the prompt did not ask for
- marks or stains the prompt did not ask for (a red smudge reads as blood)
- identity against the turnaround; hero objects against their master reference
- in-world marks and signs drawn from a reference, not pasted

| Shot | Candidate | Anatomy | Face | Story | Direction | Cause -> effect | Stray items | Marks | Identity | Hero objects | Decision | Approved file |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SH010 | KF_SH010_first__<engine>__v01 | ok / fix | ok / fix | ok / fix | ok / fix | ok / fix | none / found | none / found | ok / drift | ok / drift / n.a. | accept / local fix / redo | keyframes/SH010.png |

Local fix: edit with a single reference and patch back only the fixed region; do not regenerate an approved frame.
"""


TIMING_SHEET = """
# Animatic timing sheet (stage 6)

Each approved keyframe is held for its `edit_seconds` and cut against the temporary voice. Write each planned pause as a length.

| Shot | Keyframe | edit s | Voice line | Sound cue | Rhythm note |
| --- | --- | --- | --- | --- | --- |
| SH010 | keyframes/SH010.png | TBD | TBD | TBD | e.g. let the sound finish before the line |

Total: TBD s (target: see brief).
"""


TEMP_VOICE = """
# Temporary voice

The scratch voice for the animatic: text-to-speech or a quick recording. Write each line as it will be read, with pauses at punctuation. Never speed a line up to fit; change the picture time or the line.

| Shot | Speaker | Line | Approx. length (s) | Notes |
| --- | --- | --- | --- | --- |
| SH010 | narrator | TBD | TBD | |
"""


ANIMATIC_REVIEW = """
# Animatic review (stage 6 gate)

No video budget opens until the person approves the animatic.

| Round | Time code | Problem | Fix (plan file changed) | Status |
| --- | --- | --- | --- | --- |
| 1 | TBD | TBD | TBD | open |

Approval: record it in `plan/gates.md` (stage 6) with the person's words and the date.
"""


VIDEO_PROMPTS = """
# Video prompts (stage 7)

Written after the animatic has passed, while looking at each locked keyframe. Only the block under "Prompt text" is exported to `prompts/video/<id>.txt` at hand-off. Structure: `assets/prompt_templates.md` in the skill.

## SH010

Mode: first; after: -
First frame: keyframes/SH010.png; last frame: -
gen_seconds: TBD; edit_seconds: TBD; handles: 0.5-1 s
Purpose: TBD
Receiver-in: opening
Hand-off-out / edit-out token: TBD
Audio plan (post): TBD
Risks and fallback: see risk_fallback.md

Prompt text:

```text
TBD: who does what, starting from the state in the frame and ending in the end state.
Emotion moves from TBD to TBD.
Camera: one main move.
At the end: the hand-off state.
Keep identity, wardrobe, light and object positions unchanged.
```
"""


def parse_langs(value: str) -> list[str]:
    langs: list[str] = []
    for item in value.split(","):
        lang = item.strip()
        if not lang:
            continue
        if not LANG_RE.match(lang):
            raise argparse.ArgumentTypeError(f"not a language code: {lang!r} (examples: en, zh, pt-BR)")
        if lang not in langs:
            langs.append(lang)
    if not langs:
        raise argparse.ArgumentTypeError("give at least one language code")
    return langs


def parse_slug(value: str) -> str:
    if not SLUG_RE.match(value):
        raise argparse.ArgumentTypeError(
            f"not a valid film slug: {value!r} (letters, digits, '-' and '_'; must start with a letter or digit)"
        )
    return value


def build_files(ctx: dict[str, str], langs: list[str]) -> dict[str, str]:
    files = {
        "plan/gates.md": GATES,
        "plan/00_brief/brief.md": render_brief(ctx),
        "plan/01_script/script.md": SCRIPT,
        "plan/01_script/analysis.md": ANALYSIS,
        "plan/02_bible/characters.md": CHARACTERS,
        "plan/02_bible/places.md": PLACES,
        "plan/02_bible/props.md": PROPS,
        "plan/02_bible/style.md": render_style(ctx),
        "plan/02_bible/continuity.md": CONTINUITY,
        "plan/03_storyboard/shot_list.md": SHOT_LIST,
        "plan/03_storyboard/shot_cards.md": SHOT_CARDS,
        "plan/03_storyboard/motion_budget.md": MOTION_BUDGET,
        "plan/03_storyboard/reference_matrix.md": REFERENCE_MATRIX,
        "plan/03_storyboard/handoff_matrix.md": HANDOFF_MATRIX,
        "plan/03_storyboard/edit_boundaries.md": EDIT_BOUNDARIES,
        "plan/03_storyboard/edit_plan.md": EDIT_PLAN,
        "plan/03_storyboard/risk_fallback.md": RISK_FALLBACK,
        "plan/04_image_prompts/negative_prompts.md": NEGATIVE_PROMPTS,
        "plan/05_keyframes/image_log.md": IMAGE_LOG,
        "plan/05_keyframes/keyframe_review.md": KEYFRAME_REVIEW,
        "plan/06_animatic/timing_sheet.md": TIMING_SHEET,
        "plan/06_animatic/temp_voice.md": TEMP_VOICE,
        "plan/06_animatic/animatic_review.md": ANIMATIC_REVIEW,
        "plan/07_video_prompts/video_prompts.md": VIDEO_PROMPTS,
    }
    for lang in langs:
        files[f"plan/04_image_prompts/image_prompts.{lang}.md"] = render_image_prompts(lang, langs[0])
    return files


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Create the planning folders of a film (stages 0-7 of the filmflow workflow): "
            "<root>/<slug>/plan/ and an empty <root>/<slug>/keyframes/. "
            "Never writes filmflow.yaml, manifest.yaml or prompts/video/."
        )
    )
    parser.add_argument("slug", type=parse_slug, help="Film slug and folder name, e.g. glasshouse-short")
    parser.add_argument("--root", default=".", help="Workspace folder; the film folder is created inside it.")
    parser.add_argument("--title", default="", help="Human-readable title.")
    parser.add_argument("--duration", default="", help="Target length, e.g. 60s.")
    parser.add_argument("--aspect", default="", help="Aspect ratio, e.g. 16:9 or 9:16. Required before any prompt is written.")
    parser.add_argument("--video-type", default="", help="Type, e.g. product film or short drama.")
    parser.add_argument(
        "--prompt-langs",
        type=parse_langs,
        default=["en"],
        help="Comma-separated prompt languages; one image-prompt file each, the first is primary (default: en).",
    )
    parser.add_argument("--force", action="store_true", help="Overwrite existing template files.")
    args = parser.parse_args(argv)

    ctx = make_context(args)
    film_dir = Path(args.root).expanduser().resolve() / args.slug

    for directory in DIRECTORIES:
        (film_dir / directory).mkdir(parents=True, exist_ok=True)

    kept = 0
    for relative_path, content in build_files(ctx, args.prompt_langs).items():
        if not write_file(film_dir / relative_path, content, args.force):
            kept += 1

    print(film_dir)
    if kept:
        print(f"kept {kept} existing file(s); use --force to overwrite", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
