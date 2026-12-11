# Shot cards

One card per shot (`SH010`, `SH020`, `SH030`). Every shot uses **first-frame mode (`mode: first`)** because both cuts rely on editable continuity hand-offs (`HO_SH010_SH020`, `HO_SH020_SH030`) rather than strict frame-to-frame matching.

> **Planning-example note:** In a live run, `video_prompt` stays empty until Stage 7 after the Stage 6 animatic passes. Here, the Stage 7 prompt references are pre-populated as if the keyframes were already approved so newcomers can read the full Stage 0–7 package end to end.

---

## SH010 — Stillness in the mist

```yaml
shot_id: SH010
scene_id: S001
covers: [SH010]
purpose: "Establish the rain-misted hillside glasshouse, lock screen-left/right geography, set the cool post-rain stillness, and plant the first break of sunrise."
mode: first
after: null
gen_seconds: 11
edit_seconds: 10.0
shot_size: "wide-medium interior"
camera_movement: "slow push-in along the central damp flagstone aisle toward Maren and the brightening upper-right east glass"
composition: "16:9 rule-of-thirds; Maren (C001) on screen-left third in three-quarter profile facing screen-right; lush ferns softly framing lower-left and lower-right foreground; weathered oak potting bench and rain-beaded east glass wall on screen-right; hanging faceted glass prism (P001) visible upper-right above the pale camellia pot (P002)."
character_state: "Maren (C001) stands grounded and still on the left side of the aisle in her slate-blue linen shirt (sleeves rolled once) and plain muted ochre-yellow canvas apron; dark hair in loose low bun; arms resting naturally at her sides with relaxed hands; neutral attentive gaze toward the wet east glass."
action_start: "Maren stands motionless facing screen-right in cool diffuse post-rain dawn light while fine mist drifts slowly along the glasshouse floor."
action_end: "A crisp shaft of warm honey-amber sunrise pierces the upper-right glass pane and catches the hanging prism (P001); Maren slowly lifts her chin and turns her gaze upward-right toward the bright glint as a soft breeze stirs the lower-right fern frond."
emotion_start: "patient stillness"
emotion_end: "quiet curiosity"
receiver_in: "opening (0.5 s fade-in from black over quiet fading rain drips)"
handoff_out: "Maren's upward-right eyeline locked on the sudden amber sunbeam glinting off P001 in upper-right, paired with a gentle rightward stir of the lower-right fern frond and a 0.5 s J-cut delicate glass-and-brass chime."
motion_vector: "gentle forward camera glide; late rightward breeze stir and upward-right eyeline tilt; sunlight entering from upper-right toward lower-left"
spatial_bridge: "east rain-beaded glass wall and upper-right roof rib holding P001 directly above the oak potting bench"
occlusion_carrier: "soft out-of-focus foreground fern frond brushing the lower-right frame edge in the final second"
visual_bridge: "first sharp honey-amber sun glint breaking the cool slate-blue palette in the upper-right quadrant"
handoff_risk_reduction: "cutting on Maren's upward-right eyeline into a tight prop insert (SH020) avoids any direct cut between two character shots, hiding posture and face seams while motivating the scale jump to P001"
dialogue: ""
hero_objects:
  - P001
  - P002
reference_images:
  - C001_turnaround
  - S001_establishing
  - P001_master
  - P002_master
first_frame: KF_SH010_first
last_frame: null
video_prompt: "plan/07_video_prompts/video_prompts.md#SH010 (exported: prompts/video/SH010.txt)"
prev_transition: "opening — 0.5 s fade-in from black"
next_transition: "EB_SH010_SH020 (HO_SH010_SH020): eyeline match + upper-right amber light bridge + 0.5 s J-cut glass chime into SH020"
edit_notes: "Generate 11 s; trim 0.5 s head handle (overlay 0.5 s fade-in on 0.0–0.5 s) and 0.5 s tail handle for 10.0 s edit length. Cut to SH020 0.5 s after Maren's gaze settles on the upper-right glint, with the glass chime entering at 9.5 s."
risks:
  - "golden sunlight arrives too early (before 6 s), collapsing the cool-to-warm contrast"
  - "Maren turns toward camera or lifts hands unnecessarily"
  - "accidental greenhouse plant tags or signage appear on pots or glass"
fallback_plan: "If light arrives slightly early, trim tail earlier (down to 8.5 s) and hold cool opening longer; if head turn overshoots, cut mid-gaze-lift into SH020; if signage appears, patch KF_SH010_first before spending another take."
```

- **Manifest hints (`references/filmflow_handoff.md`):** `id: SH010`, `title: "Stillness in the mist"`, `mode: first`, `first: keyframes/SH010.png`, `last: null`, `after: null`, `prompt: prompts/video/SH010.txt`, `gen_seconds: 11`, `edit_seconds: 10.0`, `audio: false`, `checks: [faces]`.

---

## SH020 — The prism wakes

```yaml
shot_id: SH020
scene_id: S001
covers: [SH020]
purpose: "Deliver the story's turning point: show the hanging glass prism catching the sunrise and sweeping warm golden light down onto the pale camellia bud, bridging cool gloom to dawn warmth without showing hands or face."
mode: first
after: null
gen_seconds: 10
edit_seconds: 8.5
shot_size: "tight close-up / macro insert"
camera_movement: "prop-led slow downward tilt tracking from the swinging glass prism (P001) down to the matte charcoal clay pot and pale camellia bud (P002) on the oak bench"
composition: "16:9 shallow-depth close-up; begins centered on clear teardrop faceted prism (P001) hanging on a thin dark brass cord against rain-beaded bokeh glass with golden sunlight entering from upper-right; tilts smoothly downward to frame the matte charcoal clay pot and tightly furled dewy pale-white camellia bud (P002) resting center-right on the weathered oak bench."
character_state: "no character on screen (pure hero-prop and light insert; shields character continuity between SH010 and SH030)"
action_start: "Clear teardrop glass prism (P001) begins a single slow, gentle pendulum swing from left to right on a morning draft as a crisp honey-amber sunbeam enters from upper-right."
action_end: "As the camera settles on P002, a warm ribbon of refracted honey-amber light glides smoothly left-to-right across the dew-beaded pale camellia petals and exits softly off the right edge of frame."
emotion_start: "quiet curiosity"
emotion_end: "gentle wonder"
receiver_in: "receives Maren's upward-right eyeline, the upper-right amber sunbeam, and the delicate glass-and-brass chime J-cut from SH010"
handoff_out: "warm honey-amber light band sweeping steadily rightward across the glowing pale camellia bud (P002) and off screen-right amid backlit mist motes, with the chime decaying over entering morning birdsong (L-cut / J-cut)"
motion_vector: "prism swings gently left-to-right; camera tilts slowly downward; refracted golden light sweeps left-to-right across P002"
spatial_bridge: "vertical alignment of P001 directly above P002 on the east oak potting bench with rain-beaded east glass behind"
occlusion_carrier: "soft warm optical light flare / honey-amber bokeh wash sweeping across the glass facets mid-tilt"
visual_bridge: "identical upper-right amber sunbeam angle, warm honey-gold light ribbon sweeping off screen-right, and P002 (matte charcoal pot + pale camellia bud) ready to re-anchor SH030's lower-right foreground"
handoff_risk_reduction: "removes face and hand continuity pressure across the middle third of the film while handing off both a directional warm light wave and an unmistakable physical hero object (P002) to anchor SH030"
dialogue: ""
hero_objects:
  - P001
  - P002
reference_images:
  - P001_master
  - P002_master
  - S001_establishing
first_frame: KF_SH020_first
last_frame: null
video_prompt: "plan/07_video_prompts/video_prompts.md#SH020 (exported: prompts/video/SH020.txt)"
prev_transition: "EB_SH010_SH020 (HO_SH010_SH020): eyeline match + amber light bridge + 0.5 s J-cut glass chime from SH010"
next_transition: "EB_SH020_SH030 (HO_SH020_SH030): light-led visual bridge + P002 prop anchor + L-cut chime into birdsong to SH030"
edit_notes: "Generate 10 s; trim 0.7 s head handle and 0.8 s tail handle for 8.5 s edit length. Cut to SH030 at 18.5 s while the amber light ribbon is still actively gliding rightward across the petals."
risks:
  - "prism swings too fast or produces flickering neon rainbow streaks"
  - "camellia bud unnaturally blooms open mid-shot instead of staying a poised dewy bud"
  - "downward tilt overshoots P002 or loses crisp focus"
fallback_plan: "If prism glare flickers at top, trim head later onto steady downward glow; if tilt fails to land cleanly on P002, switch to a locked-off close-up of P002 with the golden prism light sweeping across it from off-screen top-right."
```

- **Manifest hints (`references/filmflow_handoff.md`):** `id: SH020`, `title: "The prism wakes"`, `mode: first`, `first: keyframes/SH020.png`, `last: null`, `after: null`, `prompt: prompts/video/SH020.txt`, `gen_seconds: 10`, `edit_seconds: 8.5`, `audio: false`, `checks: []`.

---

## SH030 — Warmth arrives

```yaml
shot_id: SH030
scene_id: S001
covers: [SH030]
purpose: "Deliver the emotional payoff and closing image: golden morning light washes over Maren, turning quiet waiting into peaceful release as the pull-back reveals the sunlit glasshouse."
mode: first
after: null
gen_seconds: 12
edit_seconds: 10.0
shot_size: "medium close-up widening to medium shot"
camera_movement: "gentle pull-back reveal (steady, unhurried backward dolly along the aisle, holding steady on the final 2 seconds)"
composition: "16:9 balanced portrait-to-medium frame; Maren (C001) on screen-left/center-left facing three-quarter right (preserving 180-degree axis from SH010); sunlit matte charcoal clay pot with pale camellia bud (P002) softly anchored in lower-right foreground; rain-beaded east glass wall glowing warm honey-amber behind right while dark green ferns hold cool shadow depth on far left."
character_state: "Maren (C001) stands calmly beside the oak bench in identical slate-blue linen shirt, plain ochre-yellow canvas apron, and loose dark low bun; hands stay relaxed below bottom frame edge; eyes angled gently downward-right toward P002."
action_start: "A warm band of honey-amber sunlight glides off the lower-right camellia bud (P002) and washes softly upward across Maren's ochre apron and right cheek from screen-right."
action_end: "Maren releases a soft, faint breath in the cool sunlit air, lets her shoulders relax slightly downward, and holds a quiet closed-mouth smile looking down at P002 as the camera glides smoothly back into calm golden stillness."
emotion_start: "gentle wonder"
emotion_end: "warm peaceful release"
receiver_in: "receives the sweeping honey-amber light band from screen-right, the P002 camellia pot anchored in lower-right foreground, and the decaying glass chime blending into morning birdsong from SH020"
handoff_out: "closing hold — steady golden sunlight streaming through wet rain-beaded glass panes with faint rising mist motes, clean 1.0 s fade to black over lingering morning birdsong"
motion_vector: "light washes softly upward-left from lower-right across Maren's face; camera pulls steadily backward; shoulders drop gently downward"
spatial_bridge: "P002 resting on the oak bench in lower-right foreground connects directly to SH020's end frame, while the arched dark-green iron ribs behind Maren reconnect to SH010's establishing geography"
occlusion_carrier: "soft out-of-focus foreground fern tip entering the far left frame edge during the final pull-back"
visual_bridge: "identical warm honey-amber sunrise key light from screen-right, identical dewy pale camellia bud (P002) in lower-right foreground, and Maren's ochre apron glowing warmly against cool botanical shadows"
handoff_risk_reduction: "receiving the exact light color, direction, and P002 hero object from SH020 makes returning to Maren feel seamless while the gentle pull-back gives an unhurried closing beat"
dialogue: ""
hero_objects:
  - P002
reference_images:
  - C001_turnaround
  - S001_establishing
  - P002_master
first_frame: KF_SH030_first
last_frame: null
video_prompt: "plan/07_video_prompts/video_prompts.md#SH030 (exported: prompts/video/SH030.txt)"
prev_transition: "EB_SH020_SH030 (HO_SH020_SH030): light-led visual bridge + P002 prop anchor + L-cut chime into birdsong from SH020"
next_transition: "closing — 1.0 s fade to black (27.5–28.5 s) plus 1.5 s birdsong tail to silence (30.0 s)"
edit_notes: "Generate 12 s; trim 1.0 s head handle and 1.0 s tail handle for 10.0 s edit length. Begin 1.0 s video fade to black at 27.5 s while morning birdsong decays gently to 30.0 s. Keep hands below bottom frame edge."
risks:
  - "facial identity drifts subtly from SH010 or smile becomes overly wide"
  - "visible breath vapor looks too thick like winter smoke"
  - "background glass dries out completely, losing rain-beaded continuity"
fallback_plan: "If face drifts late in the pull-back, begin the fade to black 1.0 s earlier on the cleanest smile beat; if breath mist looks heavy, remove the breath cue and rely on shoulder relaxation and eye warmth; regenerate only after checking KF_SH030_first against C001_turnaround."
```

- **Manifest hints (`references/filmflow_handoff.md`):** `id: SH030`, `title: "Warmth arrives"`, `mode: first`, `first: keyframes/SH030.png`, `last: null`, `after: null`, `prompt: prompts/video/SH030.txt`, `gen_seconds: 12`, `edit_seconds: 10.0`, `audio: false`, `checks: [faces]`.

---

## Why all three shots use `mode: first`

Neither cut requires strict pixel-to-pixel frame matching (`SH010 -> SH020` cuts on an eyeline and sun-glint match; `SH020 -> SH030` cuts on a sweeping light and `P002` prop-anchor match). Using `first` mode keeps keyframe work to three clean approved images (`keyframes/SH010.png`, `keyframes/SH020.png`, `keyframes/SH030.png`), avoids the stiff interpolation and trailing-frame color jumps typical of unnecessary `first_last` constraints, and keeps draft costs low.
