# Edit plan

Rhythm is stated in seconds. Fix timing, warmth, and minor seams in the edit first—never by re-generating a usable take. Target master: `1920x1080`, `16:9`, `30.0 s` exact runtime (`28.5 s` picture + `1.5 s` closing audio tail).

## Assembly timeline

| Order | Shot | edit s | Head trim | Tail trim | Cut into next | Audio carry-over | Hand-off to keep | Rhythm note |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `SH010` | `10.0` (`0.0–10.0 s`) | `0.5 s` raw (`0.5 s` fade-in overlaid on `0.0–0.5 s`) | `0.5 s` raw | Straight hard cut at `10.0 s` (`EB_SH010_SH020`) | Soft rain tapers to sparse glass drips (`0.0–9.2 s`); delicate glass chime + soft draft enter at `9.5 s` (`0.5 s` J-cut) | Keep upper-right amber sun glint and Maren's settled upward-right gaze | Let the first `7.5 s` hold quiet cool stillness so the `2.5 s` sunrise turn feels earned |
| 2 | `SH020` | `8.5` (`10.0–18.5 s`) | `0.7 s` raw | `0.8 s` raw | Straight hard cut at `18.5 s` (`EB_SH020_SH030`) | Glass chime rings and decays `0.5 s` into `SH030` (`10.0–19.0 s`, L-cut); distant morning birdsong enters at `18.1 s` (`0.4 s` J-cut) | Cut while golden light ribbon is still actively sweeping rightward across dewy pale petals of `P002` | Trim head until prism swing is already fluid on frame 1; tighter `8.5 s` pacing gives the film's middle beat a gentle pulse |
| 3 | `SH030` | `10.0` (`18.5–28.5 s`) | `1.0 s` raw | `1.0 s` raw (`1.0 s` fade-out overlaid on `27.5–28.5 s`) | `1.0 s` fade to black ending at `28.5 s`, plus `1.5 s` black tail (`28.5–30.0 s`) | Chime decays out by `19.0 s`; warm morning birdsong + gentle glass-pane breeze + soft exhale at `21.5 s`, fading to silence at `30.0 s` | Preserve the soft shoulder drop and closed-mouth smile before starting fade-out at `27.5 s` | Trim head until pull-back dolly is already moving smoothly; start fade earlier if any late facial drift appears |

## Sound stems (Stage 10)

Because `filmflow` defaults to `audio: false` on video generation, build a clean 3-stem stereo soundscape in post:
1. **Ambience bed:** Continuous quiet glasshouse room tone (`0.0–30.0 s`), fading post-rain drips (`0.0–9.2 s`), warm morning breeze and distant birdsong (`18.1–30.0 s`).
2. **Hero foley / SFX:** Single delicate glass-and-brass chime (`9.5–19.0 s` natural decay) anchoring `SH020`, plus one quiet soft exhale (`21.5–22.5 s`) synced to Maren's shoulder release in `SH030`.
3. **Optional underscore:** Keep scoreless for pure naturalism, or add a single quiet warm felt-piano/cello pad entering softly at `18.5 s` and resolving on the final fade.

## Finishing and colour rules (Stage 11–12)

- **Edit and grade before regenerating:** Fix minor timing, highlight warmth, or contrast differences in the edit and color pass first; never spend re-generation budget on issues solved by a `0.3 s` trim or white-balance tweak.
- **Film grain (optional, off by default):** Never generate film grain inside AI video clips—animated grain reads as camera shake or shimmer. Leave clips clean and stable by default; if an editor wants film grain on the final master, apply a uniform post-production grain pass only here in Stage 12 finishing.
- **Explicit color tags:** Export rough cuts and final master at `1920x1080`, `16:9`, with explicit Rec.709 (`bt709`) color metadata so cool slate-blue shadows and honey-amber highlights stay consistent across players. Verify rain droplets remain visible on the east glass in `SH030`.
