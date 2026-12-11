# Script analysis

| Scene | Beat | Emotional change | Key action | Key information | Shot strategy | Cut / hand-off opportunity |
| --- | --- | --- | --- | --- | --- | --- |
| `S001` | Beat 1 — Stillness in the mist (`SH010`) | Patient stillness -> quiet curiosity | Maren stands motionless facing right, then slowly lifts her chin and gaze upward-right as golden light strikes upper-right glass | Establishes geography (Maren screen-left, oak bench and east glass screen-right), cool slate-blue mood, and first amber glint on `P001` | Wide-medium interior establishing shot with subtle slow push-in toward Maren and the brightening east glass | Eyeline match upward-right + upper-right amber light glint + fern-edge motion + 0.5 s J-cut glass chime |
| `S001` | Beat 2 — The prism wakes (`SH020`) | Quiet curiosity -> gentle wonder | Prism swings slowly once left-to-right on a breeze; refracted golden light sweeps downward onto the dewy pale camellia bud (`P002`) | Connects sky/sunbeam to interior warmth without human faces or hands; introduces `P002` clearly | Tight close-up / macro insert with one smooth prop-led downward tilt tracking the prism beam onto `P002` | Light-led visual bridge (amber beam moving rightward across `P002`) + prop anchor + L-cut chime into birdsong |
| `S001` | Beat 3 — Warmth arrives (`SH030`) | Gentle wonder -> warm peaceful release | Golden beam washes across Maren's face; she exhales softly, drops her shoulders, and smiles quietly down at `P002` | Resolves color shift (cool slate -> golden dawn), preserves screen-left/right axis, widens to show transformed glasshouse | Medium close-up widening via gentle pull-back reveal to medium shot with `P002` anchored in lower-right foreground | Held golden stillness into 1.0 s fade to black + 1.5 s lingering birdsong tail |

## Why three shots fit this story

- **One beat per shot:** Setup (`SH010`), turn (`SH020`), and release (`SH030`) each own one clear action chain and one distinct camera move (`slow push-in` -> `prop-led slow tilt-down` -> `pull-back reveal`).
- **Built-in continuity shield:** Placing the pure prop/light insert (`SH020`) between the two character shots (`SH010` and `SH030`) removes direct face-to-face jump cuts while keeping the 180-degree axis obvious.
- **Zero high-risk mechanics:** No walking cycles, no grasping fingers, no dialogue lip-sync, and no on-screen text.

## Generation risks

| Risk | Scenes / characters | Cause | Prevention |
| --- | --- | --- | --- |
| Identity drift | `SH010`, `SH030` (`C001`) | Two character clips generated independently | Lock distinctive silhouette (loose low dark bun, slate-blue linen shirt, plain ochre canvas apron) in `C001_turnaround` and both locked first frames; separate them with `SH020` |
| Broken action / prism flicker | `SH020` (`P001`) | Fast swinging or harsh prismatic rainbow caustics flicker in video models | Keep swing slow (one gentle arc across 8.5 s) and ask for soft warm honey-amber glow, clean stable image, no film grain |
| Space jump | `SH010`–`SH030` (`S001`) | Flipping window side or bench placement across shots | Lock south-west aisle camera zone, east glass wall strictly on screen-right, and upper-right sunlight in `S001_establishing` and `continuity.md` |
| Hero object changes | `P001`, `P002` | Recurring objects redrawn differently per keyframe | Create one master reference per hero object (`P001_master`, `P002_master`) and attach them to every keyframe request showing that object |
| Failed hand-off | `SH010 -> SH020`, `SH020 -> SH030` | Cut relies on vague interpolation instead of shared visual/audio clues | Pass explicit batons: upward-right eyeline + amber glint + J-cut chime (`HO_SH010_SH020`), then rightward amber light + `P002` foreground anchor + birdsong (`HO_SH020_SH030`) |
| Accidental text or plant labels | All shots (`S001`, `P002`) | Training bias adds greenhouse tags or chalkboards | Forbid plant stakes, chalkboards, stickers, and pot stamps in every prompt and check strictly in `keyframe_review.md` |
| Content filter on faces | `SH010`, `SH030` (`C001`) | False-positive provider image filter | Calm, modest, well-lit framing; if a false positive ever happens, resubmit unchanged up to project limit or reframe—never alter an image to evade a filter |
