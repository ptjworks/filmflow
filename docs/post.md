# Post-production with filmflow

This guide is organised by problem. Each section names the symptom, the command that fixes it, the options that matter, a short example, what to read in the report, and one caution. Every option is listed in the [CLI reference](cli.md#post-production-commands). An agent can follow the same map with the [filmflow-production skill](../skills/filmflow-production/SKILL.md).

## Before you start

- **Install.** The audio commands, `colour match`, `colour apply`, `frames dupes`, `animatic` and `boards` work with the base install. The other `frames` commands, `colour lut` and `still` need SciPy and OpenCV from the optional `[post]` extra: install filmflow with it as the [README](../README.md#install) shows, or `pip install -e ".[post]"` in a checkout. A command that needs the extra says so and stops.
- **Outputs.** Every command reads only the files you name and writes to `--out`. Without `--force` it refuses if the output or its report already exists; even with `--force` it never overwrites an input, whatever the letter case or a hard link makes it look like.
- **Reports.** Next to each output it writes `<out>.json` with `inputs`, `parameters`, `measurements` and `warnings`. Read the warnings first, then the measurements this guide points to.
- **No spending.** Post commands never contact a provider. Only `animatic` and `boards` read the project (`filmflow.yaml` and `manifest.yaml`); the others work on any files.
- **Video.** Inputs must be SDR with BT.709 colour (or sRGB transfer, or untagged); HDR and BT.2020 sources are refused. Commands that write video also need a constant frame rate (a last frame held too long counts as variable) and no rotation metadata. Convert such clips first. 10-bit SDR is fine. Outputs are re-encoded as 8-bit H.264 with BT.709 colour tags; the audio track is copied. Frame numbers count from 0.
- **Stills.** Alpha is kept and EXIF orientation is applied. Images deeper than 8 bits per channel are refused.

## Voice-over out of sync with lips

**Symptom.** A recorded or synthesised voice-over starts too early or late against the mouths on screen.

**Command.** `filmflow audio align` places each phrase where you say speech happens in the take. `filmflow audio lipsync` finds the mouth openings itself, from a fixed face box. Then `filmflow audio verify` checks the rendered dialogue against the source.

**Key options.**
- `--voice` the voice-over; `--phrase START END` one slice of it, cut inside pauses (repeat in order).
- `align`: `--take` the picture and `--take-cue START END` where each phrase is spoken in the take (repeat in phrase order).
- `lipsync`: `--face-box X Y WIDTH HEIGHT` in video pixels, `--near SECONDS` to pick among extra openings.
- `verify`: `--render` the finished video with isolated dialogue, `--placements` the report from `align` or `lipsync`, `--protected START END` for words that must not be split.

**Example.**

```bash
filmflow audio align --voice vo.wav --phrase 0.0 1.5 --phrase 2.0 3.5 \
  --take SH010.mp4 --take-cue 0.2 1.7 --take-cue 2.2 3.7 --out SH010_vo.wav
filmflow audio verify --render SH010_final.mp4 --voice vo.wav \
  --placements SH010_vo.wav.json --out SH010_verify.json
```

**Check.** In the `align` or `lipsync` report, `measurements.placements[].onset_error_ms` and `release_error_ms` for each phrase, and a warning for any phrase that misses its target by more than `--onset-tolerance`. In the `verify` report, `measurements.passed`; `verify` also exits with status 1 when it fails.

**Caution.** The voice is moved in whole slices and never time-stretched. If a phrase cannot fit, change the cut or the line; an error about audible samples at a cut means a slice edge is not inside a pause.

`audio measure` reports a recording's speech span, longest inner pause, pitch and level, which helps choose slice edges. `audio pitch` deliberately reshapes one voiced stretch, for example to hold the end of a word with `--length`. It is not for fitting a line into a gap: re-cut the picture or shorten the line instead.

## Music and effects under a cut

**Symptom.** Score and effects need laying under a finished cut, with the music dipping under dialogue and a consistent loudness.

**Command.** `filmflow audio mix` lays the cues from a YAML cue sheet, ducks the score under dialogue, normalises loudness and writes a WAV, and optionally a muxed video.

**Key options.** `--cues` the cue sheet; `--cut` the picture, which sets the length; `--dialogue` a separate dialogue stem (otherwise the cut's own audio); `--duck-db` the dip under dialogue; `--target-lufs` and `--true-peak`; `--mux` to also write the video with the new mix.

**Example.**

```yaml
# cues.yaml: times in cut seconds; files relative to this sheet
score:
  - {file: music.wav, at: 0.0, end: 28.5, fade_in: 1.0, fade_out: 2.0}
sfx:
  - {file: door.wav, at: 4.0, end: 5.0}
```

```bash
filmflow audio mix --cues cues.yaml --cut rough.mp4 --out mix.wav --mux rough_mix.mp4
```

**Check.** `measurements.output_lufs` and `output_true_peak_dbtp` against your targets, and `measurements.cues` for where each cue landed (in samples) and whether it ducked.

**Caution.** Score cues duck by default and effects do not; set `duck: false` on a score cue that must stay level, and listen to the result before you trust the numbers. `--mux` copies the picture without re-encoding, so the cut must be tagged BT.709: filmflow's own outputs are; re-encode anything else with a `colour` command first.

## Colour jumps between shots

**Symptom.** Two shots of the same scene cut together with a visible jump in brightness or tint.

**Command.**
- `filmflow colour match` measures the shot against a reference frame and writes a correction recipe (YAML) in CIE Lab, or applies it directly with `--apply`.
- `filmflow colour apply` applies a recipe or a `.cube` LUT. A recipe can hold several corrections, each limited to a frame range and optionally to a feathered ellipse.
- `filmflow colour lut` fits a `.cube` LUT from two videos showing the same frames, for example a re-render or upscale whose colours drifted from the original.

**Key options.** `match`: `--reference` a still or video, `--reference-frame`, `--start` and `--stop` for the source frames to measure, `--chroma-scale` to bound the colour correction. `apply`: the recipe's `start`, `stop`, `strength`, `ellipse` and `feather` fields. `lut`: `--reference`, `--reference-start` to pair frames.

**Example.**

```bash
filmflow colour match SH030.mp4 --reference SH020_last.png --out SH030_match.yaml
filmflow colour apply SH030.mp4 SH030_match.yaml --out SH030_graded.mp4
```

**Check.** `match`: `measurements.source_lab`, `reference_lab` and the fitted `recipe`. `lut`: `training_rgb_mae_before` should drop clearly in `training_rgb_mae_after`.

**Caution.** Match against a frame from the same light and scene; a LUT is only reliable for colours that appear in the paired frames, and both videos must line up frame for frame.

## Stutter and repeated frames

**Symptom.** Motion hitches because a frame repeats in the middle of movement.

**Command.** `filmflow frames dupes` lists consecutive near-identical frames in a CSV. `filmflow frames repair` replaces isolated repeats with a frame interpolated from optical flow.

**Key options.** `--mean-limit` and `--peak-limit` decide what counts as a repeat; `repair` uses `--motion-min` and `--motion-max` to skip held frames and cuts.

**Example.**

```bash
filmflow frames dupes SH020.mp4 --out SH020_dupes.csv
filmflow frames repair SH020.mp4 --out SH020_fixed.mp4
```

**Check.** `dupes`: `measurements.frame_indices`. `repair`: `measurements.repaired_indices`, then step through those frames.

**Caution.** Only isolated repeats inside motion are replaced; a deliberate hold or a run of repeats stays as it is. Run `dupes` per take on moving shots: on static or very slow footage most frames repeat, and it warns about that.

## Shake in a locked-off shot

**Symptom.** A shot meant to be static creeps, breathes or jitters.

**Command.** `filmflow frames stabilize` locks every frame to a reference frame using features that do not move.

**Key options.** `--box X Y W H` or `--mask IMAGE` to choose the static area (set, wall, horizon) and keep moving people out of it; `--reference-frame`; `--smooth` to fill frames whose registration failed from a window of neighbours (measured frames stay locked exactly).

**Example.**

```bash
filmflow frames stabilize SH010.mp4 --box 0 0 1920 420 --out SH010_locked.mp4
```

**Check.** `measurements.registered_frames` against `frames`, and `fallback_frames`: frames that could not be registered and use a correction interpolated from their neighbours. A warning says how many.

**Caution.** Stabilising moves the picture and fills the uncovered edges by mirroring, so check the edges; if the static area contains motion, the shot will swim.

## Framing jumps or a visible seam at a chained cut

**Symptom.** A take's framing does not match the shot it should match, or a cut inside continuous action jumps in position or brightness.

**Command.**
- `filmflow frames align` moves one take onto another take's framing. It fits a smoothed similarity transform (shift, scale, rotation) and picks the simplest model over time that the data supports.
- `filmflow frames seam` eases the leftover motion and colour step over a few frames on each side of the cut.

**Key options.** `align`: `--reference`, `--reference-start` to pair frames, `--max-order` for how far the fit may vary over time. `seam`: `--cut` the first incoming frame, `--span` frames on each side, `--reference` and `--reference-cut` for an uncut version of the same motion, `--max-shift` and `--max-level` as limits.

**Example.**

```bash
filmflow frames align SH030_take2.mp4 --reference SH030_take1.mp4 --out SH030_take2_aligned.mp4
filmflow frames seam SH030_joined.mp4 --cut 96 --span 6 --out SH030_seamless.mp4
```

**Check.** `align`: `model_order` and `registered_frames`. `seam`: `residual_shift_p95_px` and `level_correction_p95_rgb` show how large the correction was; then watch the cut at full speed and frame by frame.

**Caution.** These hide small mismatches. A large jump means the shots were designed or generated wrong; fix the hand-off or regenerate instead.

## Sharpness breathing or garbled lettering after upscaling

**Symptom.** After upscaling, fine detail pulses from frame to frame, or small lettering turns into noise.

**Command.**
- `filmflow frames detail` evens out short-lived changes in fine and mid detail, and keeps lasting changes.
- `filmflow frames textpatch` restores the detail inside a tracked lettering box from the native-resolution take.
- `filmflow frames qa` finds where problems are: per-frame signals, flagged frames and image strips.

**Key options.** `detail`: `--window` the temporal median window, `--min-gain` and `--max-gain`. `textpatch`: `--native` the original take aligned to the upscale, `--box` the lettering in upscaled pixels at the first processed frame, `--start` and `--stop`. `qa`: `--reference` to compare against the native take.

**Example.**

```bash
filmflow frames qa SH020_up.mp4 --reference SH020.mp4 --out SH020_qa
filmflow frames detail SH020_up.mp4 --out SH020_up_even.mp4
filmflow frames textpatch SH020_up_even.mp4 --native SH020.mp4 --box 1200 400 400 100 --out SH020_up_text.mp4
```

**Check.** `qa` writes `frames.csv`, `summary.md` and `strip-NN.jpg` files (only around flagged frames) in the folder, and `<folder>.json` with `flagged_frames`. `detail`: `adjusted_frames` and `gain_ranges`. `textpatch`: `patched_frames`, `skipped_indices` and `mean_correlation`; skipped frames were tracked with low confidence and left unchanged.

On a finished multi-shot cut, use no reference: `filmflow frames qa rough.mp4 --out rough_qa`. Every shot boundary is flagged there, so run it per take, or ignore the flags at the cut frames.

**Caution.** QA flags only show where to look; review the strips by eye. `textpatch` needs the native take on the same framing, so run `frames align` first if the upscaler moved the picture. See [Upscaling](upscaling.md).

## Fixing a detail in a keyframe

**Symptom.** An approved keyframe has one flaw (a hand, a stray mark), and a model edit of the whole frame changes things that were already approved.

**Command.** `filmflow still patch ORIGINAL EDITED` copies back only the area that changed in the edit, aligned and feathered. `filmflow still fill` paints out small marks from the surrounding pixels.

**Key options.** `patch`: `--box` or `--mask` to limit the area, `--threshold` for what counts as changed, `--grow` and `--feather`, `--align`. `fill`: `--box` or `--mask`, `--mode smooth` or `rows`.

**Example.**

```bash
filmflow still patch keyframes/SH010.png edits/SH010_hand.png --box 800 560 280 240 --out SH010_v2.png
filmflow still fill SH010_v2.png --box 1500 100 20 20 --out SH010_v3.png
```

**Check.** `patch`: `patched_fraction` and `bbox` (a large fraction means the edit changed more than you meant), and `alignment`. `fill`: `filled_pixels` and `bbox`.

**Caution.** Review the patched frame at full size against the original before it replaces the approved keyframe; any video already made from the old frame no longer matches.

## Animatic and boards before paid video

**Symptom.** You want to check story and timing before spending anything on video.

**Command.** `filmflow animatic` holds each shot's keyframe for its `edit_seconds` in manifest order and writes a 24 fps BT.709 video. `filmflow boards` draws one PNG board per shot with its keyframe and video prompt.

**Key options.** `animatic`: `--audio` a temporary voice or music track, `--move push` for a slow push-in, `--labels` for shot IDs. `boards`: shot IDs to limit the set, `--prompt-lines`. Both pick a system font that covers CJK and punctuation; pass `--font` only if the report warns about missing glyphs.

**Example.**

```bash
filmflow animatic --out animatic.mp4 --audio temp_voice.wav --labels
filmflow boards --out boards
```

**Check.** `animatic`: `measurements.duration` and `missing_keyframes`; a missing keyframe shows as a grey card with a warning. `boards`: `board_count` and the warnings.

**Caution.** `chain` shots show their upstream shot's planned frame, not the frame they will really start from. Judge timing in the animatic; judge the frames themselves at full size.
