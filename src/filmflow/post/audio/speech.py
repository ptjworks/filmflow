"""Fundamental-frequency analysis and pitch-synchronous editing."""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from ...config import FilmflowError
from . import _io
from .alignment import span


@dataclass(frozen=True)
class PitchRange:
    rate: int
    window: int
    low_lag: int
    high_lag: int
    confidence: float


def pitch_range(args, rate: int) -> PitchRange:
    low = _io.number(args.min_hz, "--min-hz", 1, rate / 2)
    high = _io.number(args.max_hz, "--max-hz", low, rate / 2)
    confidence = _io.number(args.min_correlation, "--min-correlation", 0.01, 1)
    window = _io.sample(args.pitch_window, rate, "--pitch-window")
    first, last = int(np.ceil(rate / high)), int(np.floor(rate / low))
    if first > last or window < 2 * (last + 1):
        raise FilmflowError("The pitch range must fit within the analysis window; use a longer --pitch-window")
    return PitchRange(rate, window, first, last, confidence)


def period(pcm: np.ndarray, center: int, settings: PitchRange) -> float | None:
    width = min(len(pcm), settings.window)
    start = min(max(center - width // 2, 0), len(pcm) - width)
    signal = pcm[start:start + width].astype(np.float64)
    signal -= signal.mean()
    if width <= 2 * settings.high_lag or not np.any(signal):
        return None
    spectrum = np.fft.rfft(signal, 2 * width)
    dots = np.fft.irfft(spectrum * spectrum.conj())[:settings.high_lag + 2]
    energy = np.r_[0, np.cumsum(signal ** 2)]
    lags = np.arange(len(dots))
    denominator = np.sqrt(energy[width - lags] * (energy[-1] - energy[lags]))
    corr = dots / np.maximum(denominator, np.finfo(float).tiny)
    left, right = settings.low_lag, settings.high_lag + 1
    candidates = np.flatnonzero((corr[left:right] >= corr[left - 1:right - 1])
                                & (corr[left:right] > corr[left + 1:right + 1])) + left
    if not len(candidates):
        return None
    strengths = corr[candidates]
    gate = max(settings.confidence, 0.9 * strengths.max())
    good = candidates[strengths >= gate]
    if not len(good):
        return None
    lag = int(good[0])
    earlier, middle, later = corr[lag - 1:lag + 2]
    return float(lag + 0.5 * (earlier - later) / (earlier - 2 * middle + later))


def analysis_marks(pcm: np.ndarray, settings: PitchRange) -> list[tuple[int, int]]:
    def at(sample):
        estimated = period(pcm, sample, settings)
        if estimated is None:
            raise FilmflowError(f"Could not establish a pitch period at {sample / settings.rate:.3f}s into the span")
        return round(estimated)

    step = at(0)
    mark = int(np.argmax(pcm[:step]))
    marks = [(mark, step)]
    while mark + step < len(pcm):
        step = at(mark)
        guess = mark + step
        radius = max(1, step // 6)
        first, last = max(mark + 1, guess - radius), guess + radius + 1
        if last > len(pcm):
            break
        mark = first + int(np.argmax(pcm[first:last]))
        marks.append((mark, step))
    return marks


def reshape(pcm: np.ndarray, settings: PitchRange, source_start: int, length: float,
            points: list[tuple[int, float]], blend: int) -> np.ndarray:
    marks = analysis_marks(pcm, settings)
    positions = np.array([mark for mark, _ in marks])
    times, factors = zip(*points)
    count = round(len(pcm) * length)
    if count < 1:
        raise FilmflowError("--length reduces the voiced span to fewer than one sample")
    if length == 1 and all(factor == 1 for factor in factors):
        return pcm

    # Extend each edge by repeating its local cycle so grains centered near
    # the cut have the same support as grains from the body of the span.
    padding = max(step for _, step in marks) + 1
    first_step, last_step = marks[0][1], marks[-1][1]
    leading = pcm[np.arange(-padding, 0) % first_step]
    trailing = np.resize(pcm[-last_step:], padding)
    padded = np.concatenate((leading, pcm, trailing))

    result = np.zeros(count, dtype=np.float32)
    weight = np.zeros_like(result)
    center = marks[0][0] * length
    spacing = first_step / factors[0]
    center = center % spacing - spacing
    index = 0
    while center < count + padding:
        source = center / length
        while index + 1 < len(marks) and source >= (positions[index] + positions[index + 1]) / 2:
            index += 1
        mark, step = marks[index]
        next_spacing = step / np.interp(source_start + source, times, factors)
        radius = max(step, math.ceil(max(spacing, next_spacing) / 2) + 1)
        dest = round(center)
        left = max(-radius, -dest)
        right = min(radius + 1, count - dest)
        if left < right:
            window = np.hanning(2 * radius + 1)[left + radius:right + radius]
            section = slice(dest + left, dest + right)
            result[section] += padded[padding + mark + left:padding + mark + right] * window
            weight[section] += window
        center += next_spacing
        spacing = next_spacing

    if np.any(weight <= 0):
        raise FilmflowError("The selected pitch and duration curve leaves gaps in the voiced span")
    # Reduce excess overlap without boosting sparse grains back to full gain.
    result /= np.maximum(weight, 1)
    edge = min(blend, count // 2, len(pcm) // 2)
    if edge:
        ramp = np.linspace(0, 1, edge)
        result[:edge] = pcm[:edge] * (1 - ramp) + result[:edge] * ramp
        result[-edge:] = pcm[-edge:] * ramp + result[-edge:] * (1 - ramp)
    return result


def pitch_parameters(args, rate):
    return {"rate_hz": rate, "min_hz": args.min_hz, "max_hz": args.max_hz,
            "pitch_window_seconds": args.pitch_window, "min_correlation": args.min_correlation}


def pitch(args) -> int:
    rate = _io.rate_for(args)
    settings = pitch_range(args, rate)
    voice = _io.local(args.voice)
    focus = span(args.span, rate, "--span")
    stretch = _io.number(args.length, "--length", 0.1, 10)
    blend = _io.sample(args.blend, rate, "--blend")
    points = [(_io.sample(time, rate, "--point time"), _io.number(factor, "--point factor", 0.5, 2))
              for time, factor in args.point]
    if points[0][0] < focus.start or points[-1][0] > focus.end or any(a[0] >= b[0] for a, b in zip(points, points[1:])):
        raise FilmflowError("--point times must increase strictly within --span")

    with _io.delivery(args, [voice], _io.WAV) as (work, report):
        pcm = _io.decode(voice, rate)
        if focus.end > len(pcm) or focus.length < settings.window:
            raise FilmflowError("--span must fit within the source and cover at least one analysis window")
        replacement = reshape(pcm[focus.start:focus.end], settings, focus.start, stretch, points, blend)
        result = np.concatenate((pcm[:focus.start], replacement, pcm[focus.end:]))
        _io.wave(work, result, rate)
        report.update(_io.payload({"voice": voice}, {
            **pitch_parameters(args, rate), "span_seconds": args.span, "points": args.point,
            "length_factor": stretch, "blend_seconds": args.blend,
        }, {
            "input_duration_seconds": len(pcm) / rate, "output_duration_seconds": len(result) / rate,
            "source_span_samples": focus.length, "output_span_samples": len(replacement),
        }, []))
    return 0


def measure(args) -> int:
    rate = _io.rate_for(args)
    settings = pitch_range(args, rate)
    voice = _io.local(args.voice)
    hop = _io.sample(args.hop, rate, "--hop")
    gate = _io.number(args.pause_db, "--pause-db", -160, 0)
    if not hop:
        raise FilmflowError("--hop must cover at least one sample")

    with _io.delivery(args, [voice], _io.JSON) as (work, report):
        pcm = _io.decode(voice, rate)
        active = _io.levels(pcm, hop) > gate
        indices = np.flatnonzero(active)
        extent, longest = 0, 0
        if len(indices):
            first, last = indices[0], indices[-1]
            extent = (min((last + 1) * hop, len(pcm)) - first * hop) / rate
            longest = max(((b - a) * hop / rate for a, b in _io.runs(~active[first:last + 1])), default=0)
        pitches = []
        for index in indices:
            lag = period(pcm, int(index) * hop + hop // 2, settings)
            if lag is not None:
                pitches.append(rate / lag)
        p10, median, p90 = np.percentile(pitches, [10, 50, 90]).tolist() if pitches else (None, None, None)
        rms = float(np.sqrt(np.mean(np.square(pcm, dtype=np.float64))))
        results = {
            "duration_seconds": len(pcm) / rate, "speech_span_seconds": float(extent),
            "longest_inner_pause_seconds": longest,
            "pitch_hz": {"median": median, "p10": p10, "p90": p90, "voiced_frames": len(pitches)},
            "rms_dbfs": _io.db(rms), "peak_dbfs": _io.db(float(np.max(np.abs(pcm)))),
        }
        work.write_text(_io.dumps(results), encoding="utf-8")
        report.update(_io.payload({"voice": voice}, {
            **pitch_parameters(args, rate), "hop_seconds": args.hop, "pause_dbfs": gate,
        }, results, [] if pitches else ["No voiced pitch frames were detected"]))
    return 0
