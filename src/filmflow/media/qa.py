from __future__ import annotations

import io
import json
import math

import numpy as np
from PIL import Image

from ..config import FilmflowError
from ..events import State, Take
from ..manifest import ratio_value
from .probe import ffmpeg, frame, probe, usable_frame_index, video_input
from .sheet import sample_times, write_sheet

DURATION_TOLERANCE = 0.5
ASPECT_TOLERANCE = 0.02
DRIFT_FRACTION = 0.015
ZOOM_FRACTION = 0.02
SIMILARITY_MIN = 0.82
QUIET_DBFS = -38.0
LOUD_DBFS = -8.0
TONE_ENERGY = 0.65
AUDIO_RATE = 8000
COMPARE_SIZE = (128, 72)


def similarity(reference: Image.Image, actual: Image.Image) -> float:
    """Global SSIM on grayscale crops at the same sampling resolution."""
    x, y = [np.asarray(image.convert("L").resize(COMPARE_SIZE), dtype=float) / 255 for image in (reference, actual)]
    mx, my = x.mean(), y.mean()
    vx, vy = x.var(), y.var()
    covariance = np.mean((x - mx) * (y - my))
    return float(((2 * mx * my + 0.01**2) * (2 * covariance + 0.03**2)) /
                 ((mx**2 + my**2 + 0.01**2) * (vx + vy + 0.03**2)))


def drift(reference: Image.Image, actual: Image.Image) -> dict:
    """Estimate centered zoom by a scale search and translation by phase correlation."""
    w, h = COMPARE_SIZE
    ref = reference.convert("L").resize(COMPARE_SIZE)
    cur = np.asarray(actual.convert("L").resize(COMPARE_SIZE), dtype=float)
    window = np.outer(np.hanning(h), np.hanning(w))

    def spectrum(pixels):
        return np.fft.fft2((pixels - pixels.mean()) * window)

    target = spectrum(cur)
    best = (-1.0, 0, 0, 1.0)
    for scale in (1.0, *np.linspace(0.8, 1.2, 41)):
        projected = ref.transform(COMPARE_SIZE, Image.Transform.AFFINE,
                                  (1 / scale, 0, w / 2 * (1 - 1 / scale), 0, 1 / scale, h / 2 * (1 - 1 / scale)),
                                  resample=Image.Resampling.BILINEAR, fillcolor=round(float(np.mean(ref))))
        cross = target * np.conj(spectrum(np.asarray(projected, dtype=float)))
        corr = np.abs(np.fft.ifft2(cross / np.maximum(np.abs(cross), 1e-9)))
        y, x = np.unravel_index(np.argmax(corr), corr.shape)
        score = float(corr[y, x])
        if score > best[0]:
            best = (score, int((x + w // 2) % w - w // 2), int((y + h // 2) % h - h // 2), float(scale))
    score, x, y, scale = best
    return {"shift_fraction": math.hypot(x, y) / w, "scale": scale, "correlation_peak": score}


def _audio(path) -> dict:
    data = ffmpeg(*video_input(path), "-map", "0:a:0", "-vn", "-ac", "1", "-ar", str(AUDIO_RATE),
                  "-f", "f32le", "pipe:1")
    values = np.frombuffer(data, dtype="<f4")
    rms = float(np.sqrt(np.mean(values**2))) if len(values) else 0.0
    result = {"rms_dbfs": 20 * math.log10(max(rms, 1e-6))}
    block = AUDIO_RATE // 2
    count = len(values) // block
    if count >= 2 and rms > 1e-6:
        samples = values[:count * block].reshape(count, block)
        powers = np.abs(np.fft.rfft((samples - samples.mean(axis=1, keepdims=True)) * np.hanning(block)))**2
        dominant = int(np.argmax(powers.mean(axis=0)))
        bins = powers[:, max(0, dominant - 1):dominant + 2].sum(axis=1)
        result.update(tone_hz=dominant * AUDIO_RATE / block,
                      tone_energy_fraction=float(np.min(bins / np.maximum(powers.sum(axis=1), 1e-9))))
    return result


def _reference(state: State, relative: str | None) -> Image.Image:
    if relative is None:
        raise FilmflowError("The current manifest has no matching reference keyframe")
    with Image.open(state.root / relative) as image:
        return image.convert("RGB")


def run(state: State, take: Take) -> dict:
    shot = state.shot(take.shot)
    output = state.config.runtime / "qa" / take.id / state.machine
    output.mkdir(parents=True, exist_ok=True)
    path = state.root / take.video if take.video else None
    flags, metrics = [], {}
    sheet_path = None

    def warn(check, message, t=None):
        flags.append({"level": "warning", "check": check, "message": message, "seconds": t})

    try:
        if path is None:
            raise FilmflowError("Video has not been downloaded")
        info = probe(path)
        metrics["media"] = info
        ffmpeg("-xerror", *video_input(path), "-map", "0:V:0", "-map", "0:a?", "-f", "null", "-")
        metrics["decode_ok"] = True
        if abs(info["duration"] - take.seconds) > DURATION_TOLERANCE:
            warn("duration", f"Measured {info['duration']:.2f}s; requested {take.seconds:g}s")
        if abs(info["aspect"] / ratio_value(take.ratio) - 1) > ASPECT_TOLERANCE:
            warn("aspect", f"Measured aspect {info['aspect']:.3f}; requested {take.ratio}")
        if info["has_audio"] != take.audio:
            warn("audio_presence", "Audio track is missing" if take.audio else "Unexpected audio track")
        try:
            from ..preflight import prompt_times
            hints = prompt_times((state.root / shot.prompt).read_text(encoding="utf-8"))
        except (OSError, UnicodeError):
            hints = ()
        times = sample_times(info, hints=hints)
        frames = [frame(path, seconds=t, width=320) for t in times]
        images = [(f"{t:.2f} s", image) for t, image in zip(times, frames)]
        if shot.mode == "chain":
            try:
                from ..preflight import chain_image
                source, _, warning = chain_image(state, shot)
                with Image.open(io.BytesIO(source.data)) as chain:
                    images.insert(0, ("Upstream", chain.convert("RGB")))
                if warning:
                    warn("chain", warning)
            except FilmflowError as exc:
                warn("chain", str(exc))
        sheet_path = output / "sheet.jpg"
        write_sheet(images, sheet_path)
    except (FilmflowError, OSError, ValueError) as exc:
        metrics.setdefault("decode_ok", False)
        warn("sampling" if metrics["decode_ok"] else "file", str(exc))
    else:
        if "static_camera" in shot.checks:
            metrics["drift"] = []
            for t, image in zip(times[1:], frames[1:]):
                measured = drift(frames[0], image)
                metrics["drift"].append({"seconds": t, **measured})
                if measured["shift_fraction"] > DRIFT_FRACTION or abs(measured["scale"] - 1) > ZOOM_FRACTION:
                    warn("static_camera", f"Shift {measured['shift_fraction']:.1%}, scale {measured['scale']:.3f}", t)
        if take.last_frame_source == "extracted":
            warn("last_frame", "The provider last frame was unavailable; a local frame was extracted")
        if "faces" in shot.checks:
            warn("faces", "Review face continuity manually")
        if take.mode == "first_last" or shot.text_regions or "text_regions" in shot.checks:
            try:
                drop = take.end_pop_frames if take.mode == "first_last" else 0
                last = frame(path, index=usable_frame_index(path, drop), width=320)
                if take.mode == "first_last":
                    metrics["first_last"] = {"first": similarity(_reference(state, shot.first), frames[0]),
                                             "last": similarity(_reference(state, shot.last), last),
                                             "trailing_frames_skipped": drop}
                    for key in ("first", "last"):
                        if metrics["first_last"][key] < SIMILARITY_MIN:
                            warn("first_last", f"{key.title()} frame similarity {metrics['first_last'][key]:.3f}")
                if shot.text_regions or "text_regions" in shot.checks:
                    reference = _reference(state, shot.last or shot.first) if shot.last or shot.first else frames[0]
                    metrics["text_regions"] = []
                    for index, (x, y, w, h) in enumerate(shot.text_regions or [(0, 0, 1, 1)], 1):
                        crops = [image.crop((x * image.width, y * image.height, (x + w) * image.width,
                                             (y + h) * image.height)) for image in (reference, last)]
                        score = similarity(*crops)
                        metrics["text_regions"].append(score)
                        if score < SIMILARITY_MIN:
                            warn("text_regions", f"Region {index} similarity {score:.3f}")
            except (FilmflowError, OSError, ValueError) as exc:
                warn("reference", f"Frame comparison unavailable: {exc}")
        if info["has_audio"]:
            try:
                metrics["audio"] = _audio(path)
                level = metrics["audio"]["rms_dbfs"]
                if not QUIET_DBFS <= level <= LOUD_DBFS:
                    warn("loudness", f"Measured RMS {level:.1f} dBFS")
                if metrics["audio"].get("tone_energy_fraction", 0) > TONE_ENERGY:
                    warn("loudness", f"Persistent tone around {metrics['audio']['tone_hz']:.0f} Hz")
            except FilmflowError as exc:
                warn("loudness", str(exc))
    report_path = output / "report.json"
    report = {"take": take.id, "metrics": metrics, "warnings": flags,
              "sheet": sheet_path.relative_to(state.root).as_posix() if sheet_path else None}
    report_path.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    state.record("qa", take_id=take.id, report=report_path.relative_to(state.root).as_posix())
    return report
