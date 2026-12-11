"""Arrange local score and sound-effect cues on a dialogue timeline."""
from __future__ import annotations

import json
import math
import re
from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import yaml

from ...config import FilmflowError
from ...media.probe import ffmpeg, probe, video_input
from .. import common
from . import _io

CUE_HELP = """Cue sheet (YAML)
  score:
    - file: music.wav
      at: 0.25
      end: 2.25
      src: 0.5
      gain_db: -12
      fade_in: 0.10
      fade_out: 0.25
      duck: true
  sfx:
    - {file: effect.wav, at: 1.1, end: 1.4}

Both lists are optional. Each entry requires file, at and end. Relative files
resolve from the cue sheet directory. at/end are cut seconds, src is the
source offset in seconds, and fades are durations in seconds. src and both
fades default to zero. Score defaults to -12 dB and ducks under dialogue.
Effects default to 0 dB and do not duck. Cues must fit their sources and the
cut. Overlapping cues are summed.
"""


@dataclass(frozen=True)
class Cue:
    layer: str
    path: Path
    at: int
    end: int
    source: int
    gain_db: float
    fade_in: int
    fade_out: int
    duck: bool


def cue_sheet(path: Path, rate: int) -> list[Cue]:
    try:
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise FilmflowError(f"{path}: invalid YAML ({exc})") from exc
    if not isinstance(document, dict) or set(document) - {"score", "sfx"}:
        raise FilmflowError(f"{path}: expected a mapping containing score and/or sfx cue lists")

    cues = []
    fields = {"file", "at", "end", "src", "gain_db", "fade_in", "fade_out", "duck"}
    for layer in ("score", "sfx"):
        rows = document.get(layer, [])
        if not isinstance(rows, list):
            raise FilmflowError(f"{path}: {layer} must be a list")
        for index, row in enumerate(rows, 1):
            name = f"{layer} cue {index}"
            if not isinstance(row, dict) or not {"file", "at", "end"} <= row.keys() or set(row) - fields:
                raise FilmflowError(f"{name}: expected file, at and end with optional src, gain_db, fade_in, fade_out and duck")
            if not isinstance(row["file"], str) or not row["file"].strip():
                raise FilmflowError(f"{name}.file must be a local path")
            media = _io.local(path.parent / Path(row["file"]).expanduser())
            at, end, source, fade_in, fade_out = (
                _io.sample(row.get(key, 0), rate, f"{name}.{key}")
                for key in ("at", "end", "src", "fade_in", "fade_out")
            )
            if not at < end or fade_in + fade_out > end - at:
                raise FilmflowError(f"{name}: end must follow at, and fades must fit the cue")
            gain = _io.number(row.get("gain_db", -12 if layer == "score" else 0), f"{name}.gain_db", -160, 60)
            duck = row.get("duck", layer == "score")
            if type(duck) is not bool:
                raise FilmflowError(f"{name}.duck must be true or false")
            cues.append(Cue(layer, media, at, end, source, gain, fade_in, fade_out, duck))
    return cues


def duck_curve(dialogue: np.ndarray, hop: int, width: int, threshold: float) -> tuple[np.ndarray, np.ndarray]:
    active = _io.levels(dialogue, hop) > threshold
    # Average a centered, zero-padded activity mask using cumulative sums.
    leading = width // 2
    indices = np.arange(len(active))
    start = np.maximum(0, indices - leading)
    stop = np.minimum(len(active), indices + width - leading)
    sums = np.r_[0, np.cumsum(active)]
    envelope = (sums[stop] - sums[start]) / width
    return indices * hop + np.minimum(hop, len(dialogue) - indices * hop) // 2, envelope


def lay_cue(timeline, cue: Cue, rate: int, duck: tuple[np.ndarray, np.ndarray] | None, depth: float) -> dict:
    count = cue.end - cue.at
    source = _io.decode(cue.path, rate, start=cue.source, stop=cue.source + count)
    if len(source) != count:
        raise FilmflowError(f"{cue.path}: cue at {cue.at / rate:g}s exceeds the available source duration")
    segment = source * np.float32(10 ** (cue.gain_db / 20))
    if cue.fade_in:
        segment[:cue.fade_in] *= np.linspace(0, 1, cue.fade_in, dtype=np.float32)
    if cue.fade_out:
        segment[-cue.fade_out:] *= np.linspace(1, 0, cue.fade_out + 1, dtype=np.float32)[1:]
    if cue.duck and duck is not None:
        positions, envelope = duck
        for first in range(0, count, rate):
            last = min(first + rate, count)
            activity = np.interp(np.arange(cue.at + first, cue.at + last), positions, envelope)
            segment[first:last] *= 1 + (depth - 1) * activity
    timeline[cue.at:cue.end] += segment
    return {
        "layer": cue.layer, "file": str(cue.path), "at_sample": cue.at, "end_sample": cue.end,
        "source_start_sample": cue.source, "gain_db": cue.gain_db, "duck": cue.duck,
        "fade_in_samples": cue.fade_in, "fade_out_samples": cue.fade_out,
    }


def loudness(*input_args: str, settings: str, pcm: np.ndarray | None = None, output: tuple[str, ...] = ()) -> dict:
    result = _io.audio_ffmpeg(
        *input_args, "-map", "0:a:0", "-af", settings,
        *(output or ("-f", "null", "-")), pcm=pcm, level="info",
    )
    text = result.stderr.decode(errors="replace")
    data = re.findall(r'\{\s*"input_i"\s*:.*?\}', text, flags=re.S)
    if not data:
        raise FilmflowError("FFmpeg did not return an integrated loudness measurement")
    return json.loads(data[-1])


def finite_metric(result: dict, name: str) -> float | None:
    value = float(result[name])
    return value if math.isfinite(value) else None


def normalize(work: Path, mixed, rate: int, target: float, true_peak: float, lra: float) -> tuple[dict, list[str]]:
    settings = f"loudnorm=I={target:g}:TP={true_peak:g}:LRA={lra:g}"
    raw = _io.input_pcm(rate)
    initial = loudness(*raw, settings=f"{settings}:print_format=json", pcm=mixed)
    integrated = finite_metric(initial, "input_i")
    peak = finite_metric(initial, "input_tp")
    warnings = []
    mode = "none"
    if integrated is None:
        warnings.append("Integrated loudness is unavailable for this short or quiet track")
        gain_db = min(0.0, true_peak - peak) if peak is not None else 0.0
        _io.wave(work, mixed * np.float32(10 ** (gain_db / 20)), rate)
        if gain_db:
            mode = "peak-only"
    else:
        measured = ":".join(f"measured_{key}={initial[f'input_{key}']}" for key in ("i", "tp", "lra", "thresh"))
        second = f"{settings}:{measured}:offset={initial['target_offset']}:linear=true:print_format=json"
        fitted = f"{second},aresample={rate},apad=whole_len={len(mixed)},atrim=end_sample={len(mixed)}"
        summary = loudness(*raw, settings=fitted, pcm=mixed, output=(*_io.PCM, str(work)))
        mode = summary["normalization_type"]

    actual = loudness(*video_input(work), settings=f"{settings}:print_format=json")
    output_lufs = finite_metric(actual, "input_i")
    output_peak = finite_metric(actual, "input_tp")
    if integrated is not None and (output_lufs is None or abs(output_lufs - target) > 1):
        warnings.append("Measured output loudness differs from the target by more than 1 LU")
    if output_peak is not None and output_peak > true_peak + 0.1:
        warnings.append("Measured output true peak exceeds the requested ceiling")
    return {
        "input_lufs": integrated, "input_true_peak_dbtp": peak,
        "output_lufs": output_lufs, "output_true_peak_dbtp": output_peak, "normalization": mode,
    }, warnings


def mix(args) -> int:
    rate = _io.rate_for(args)
    sheet = _io.local(args.cues)
    cues = cue_sheet(sheet, rate)
    cut = _io.local(args.cut) if args.cut else None
    media = probe(cut, stream_details=True) if cut else None
    dialogue = _io.local(args.dialogue) if args.dialogue else (cut if media and media["has_audio"] else None)
    if args.mux and not cut:
        raise FilmflowError("--mux requires --cut")
    if args.mux and any(media[key] != "bt709" for key in ("color_space", "color_primaries", "color_transfer")):
        raise FilmflowError("--mux requires BT.709 video tags. Re-encode with a colour command first.")
    if args.duration is not None and cut:
        raise FilmflowError("--duration is only available without --cut")
    if args.duration is None and dialogue is None and cut is None:
        raise FilmflowError("Supply --cut, --dialogue or --duration to set the timeline length")

    depth_db = _io.number(args.duck_db, "--duck-db", -160, 0)
    threshold = _io.number(args.duck_threshold_db, "--duck-threshold-db", -160, 0)
    window = _io.sample(args.duck_window, rate, "--duck-window")
    hop = _io.sample(args.duck_hop, rate, "--duck-hop")
    if not hop or window < hop:
        raise FilmflowError("--duck-window must be at least --duck-hop, which must cover at least one sample")
    target = _io.number(args.target_lufs, "--target-lufs", -70, -5)
    peak = _io.number(args.true_peak, "--true-peak", -9, 0)
    lra = _io.number(args.loudness_range, "--loudness-range", 1, 50)

    inputs = [path for path in (sheet, cut, dialogue) if path is not None] + [cue.path for cue in cues]
    mux = None
    if args.mux:
        bitrate = int(_io.number(args.aac_bitrate, "--aac-bitrate", 16, 512))
        mux = _io.destination(args.mux, [args.out, common.report_path(args.out.expanduser()), *inputs],
                              _io.VIDEO, args.force)
    only_inputs = inputs + ([mux] if mux else [])
    with (_io.staged(mux) if mux else nullcontext()) as video_work:
        with _io.delivery(args, only_inputs, _io.WAV) as (work, report):
            requested = media["video_end"] if media is not None else args.duration
            count = _io.sample(requested, rate, "Mix duration") if requested is not None else None
            if count == 0:
                raise FilmflowError("Mix duration must cover at least one sample")
            pcm = _io.decode(dialogue, rate, timeline=(dialogue == cut), stop=count) if dialogue else None
            if count is None:
                count = len(pcm)
            if any(cue.end > count for cue in cues):
                raise FilmflowError("A cue ends after the mix duration")
            timeline = np.zeros(count, dtype=np.float32)
            if pcm is not None:
                timeline[:len(pcm)] = pcm
            duck = None
            if pcm is not None and any(cue.duck for cue in cues):
                duck = duck_curve(timeline, hop, round(window / hop), threshold)
            placements = [lay_cue(timeline, cue, rate, duck, 10 ** (depth_db / 20)) for cue in cues]
            measurement, warnings = normalize(work, timeline, rate, target, peak, lra)

            if mux:
                ffmpeg("-copyts", "-start_at_zero", *video_input(cut), *video_input(work), "-map", "0:V:0", "-map", "1:a:0",
                       "-avoid_negative_ts", "disabled",
                       "-c:v", "copy", "-c:a", "aac", "-b:a", f"{bitrate}k", "-threads", "1", str(video_work))
                measurement["mux"] = {
                    "path": str(mux), "audio_codec": "aac", "picture_copied": True,
                    **{key: media[key] for key in ("color_range", "color_space", "color_primaries", "color_transfer")},
                }
            measurement.update(duration_seconds=count / rate, cues=placements,
                               dialogue_samples=0 if pcm is None else len(pcm))
            report.update(_io.payload({"cue_sheet": sheet, "cut": cut, "dialogue": dialogue}, {
                "rate_hz": rate, "duck_db": depth_db, "duck_threshold_dbfs": threshold,
                "duck_window_seconds": args.duck_window, "duck_hop_seconds": args.duck_hop,
                "target_lufs": target, "true_peak_dbtp": peak, "loudness_range_lu": lra,
                "aac_bitrate_kbps": bitrate if mux else None,
            }, measurement, warnings))
        if mux:
            common.publish(video_work, mux, args.force)
            print(mux)
    return 0
