"""Place complete speech slices on reviewed or visually measured cues."""
from __future__ import annotations

import math
import subprocess
from dataclasses import dataclass

import numpy as np

from ...config import FilmflowError
from ...media.probe import probe, require_unrotated, video_input
from ..video.io import FFMPEG, pipe
from . import _io


@dataclass(frozen=True)
class Span:
    start: int
    end: int

    @property
    def length(self) -> int:
        return self.end - self.start


@dataclass(frozen=True)
class Phrase:
    clip: Span
    speech: Span


def span(pair, rate, name) -> Span:
    first, last = (_io.sample(value, rate, name) for value in pair)
    if first >= last:
        raise FilmflowError(f"{name} must have positive duration at the working rate")
    return Span(first, last)


def ordered(spans: list[Span], limit: int, name: str) -> None:
    previous = 0
    for item in spans:
        if not previous <= item.start < item.end <= limit:
            raise FilmflowError(f"{name} must be ordered, non-overlapping, and within the media duration")
        previous = item.end


def read_phrases(args, pcm, rate, window, gate) -> list[Phrase]:
    clips = [span(pair, rate, "--phrase") for pair in args.phrase]
    ordered(clips, len(pcm), "--phrase spans")
    if args.voice_cue and len(args.voice_cue) != len(clips):
        raise FilmflowError("Supply one --voice-cue per --phrase, or omit all voice cues")

    # Include both sides of each interior boundary and the entire removed gap.
    cuts = [(clips[0].start, clips[0].start)]
    cuts.extend((left.end, right.start) for left, right in zip(clips, clips[1:]))
    cuts.append((clips[-1].end, clips[-1].end))
    for first, last in cuts:
        if first == last and first in (0, len(pcm)):
            continue
        region = pcm[max(0, first - window):min(len(pcm), last + window)]
        if np.any(_io.levels(region, window) > gate):
            raise FilmflowError(
                f"Source cut at {first / rate:g}–{last / rate:g}s contains audible samples. "
                "Choose edges inside a pause or keep the speech in a single phrase."
            )

    phrases = []
    for index, clip in enumerate(clips):
        if args.voice_cue:
            active = span(args.voice_cue[index], rate, "--voice-cue")
            if not clip.start <= active.start < active.end <= clip.end:
                raise FilmflowError(f"Voice cue {index + 1} must be inside its source phrase")
        else:
            audible = np.flatnonzero(_io.levels(pcm[clip.start:clip.end], window) > gate)
            if not len(audible):
                raise FilmflowError(f"No speech above --pause-db in phrase {index + 1}; supply a reviewed --voice-cue")
            active = Span(clip.start + int(audible[0]) * window,
                          min(clip.end, clip.start + (int(audible[-1]) + 1) * window))
        phrases.append(Phrase(clip, active))
    return phrases


def schedule(phrases: list[Phrase], targets: list[int], length: int, gap: int) -> list[int]:
    # Remove fixed clip lengths from the timeline. The remaining shifts must
    # increase monotonically between zero and the available free space.
    offsets = [0]
    for phrase in phrases[:-1]:
        offsets.append(offsets[-1] + phrase.clip.length + gap)
    free = length - offsets[-1] - phrases[-1].clip.length
    if free < 0:
        raise FilmflowError("The original slices and minimum gaps do not fit within the output duration")

    desired = [target - (phrase.speech.start - phrase.clip.start) - offset
               for phrase, target, offset in zip(phrases, targets, offsets)]
    error, highest = 0, desired[0]
    for value in desired:
        highest = max(highest, value)
        error = max(error, -value, value - free, (highest - value + 1) // 2)

    ceilings = []
    cap = free
    for value in reversed(desired):
        cap = min(cap, value + error)
        ceilings.append(cap)
    positions = []
    shift = 0
    for value, cap, offset in zip(desired, reversed(ceilings), offsets):
        shift = min(cap, max(shift, value))
        positions.append(offset + shift)
    return positions


def place(args, voice, take, duration, targets, releases, extra_parameters=None, extra_measurements=None) -> int:
    rate = _io.rate_for(args)
    length = _io.sample(duration, rate, "Output duration")
    gap = _io.sample(args.min_gap, rate, "--min-gap")
    tolerance = _io.sample(args.onset_tolerance, rate, "--onset-tolerance")
    window = _io.sample(args.pause_window, rate, "--pause-window")
    gate = _io.number(args.pause_db, "--pause-db", -160, 0)
    if not window:
        raise FilmflowError("--pause-window must cover at least one sample")
    if len(targets) != len(args.phrase):
        raise FilmflowError("Supply one target cue per phrase")
    if any(target < 0 or target >= length for target in targets):
        raise FilmflowError("Every target onset must fall inside the output duration")

    with _io.delivery(args, [voice, take], _io.WAV) as (work, report):
        pcm = _io.decode(voice, rate)
        phrases = read_phrases(args, pcm, rate, window, gate)
        positions = schedule(phrases, targets, length, gap)
        result = np.zeros(length, dtype=np.float32)
        rows, warnings = [], []
        if extra_measurements:
            warnings.append("Mouth openings are estimated from luminance changes in a fixed crop")
        for index, (phrase, at, target, release) in enumerate(zip(phrases, positions, targets, releases), 1):
            clip, speech = phrase.clip, phrase.speech
            result[at:at + clip.length] = pcm[clip.start:clip.end]
            onset = at + speech.start - clip.start
            end = onset + speech.length
            rows.append({
                "source_start_sample": clip.start, "source_end_sample": clip.end, "at_sample": at,
                "source_onset_seconds": speech.start / rate, "source_release_seconds": speech.end / rate,
                "target_onset_seconds": target / rate, "onset_seconds": onset / rate,
                "onset_error_ms": (onset - target) * 1000 / rate, "release_seconds": end / rate,
                "target_release_seconds": None if release is None else release / rate,
                "release_error_ms": None if release is None else (end - release) * 1000 / rate,
            })
            if abs(onset - target) > tolerance:
                warnings.append(f"Phrase {index} misses its target onset by {rows[-1]['onset_error_ms']:+.1f} ms")
        _io.wave(work, result, rate)
        report.update(_io.payload({"voice": voice, "take": take}, {
            "rate_hz": rate, "min_gap_seconds": args.min_gap, "pause_window_seconds": args.pause_window,
            "pause_dbfs": gate, "onset_tolerance_seconds": args.onset_tolerance,
            "voice_cue_method": "reviewed" if args.voice_cue else "rms",
            **(extra_parameters or {}),
        }, {
            "duration_seconds": length / rate, "placements": rows, **(extra_measurements or {}),
        }, warnings))
    return 0


def align(args) -> int:
    rate = _io.rate_for(args)
    voice, take = _io.local(args.voice), _io.local(args.take)
    duration = _io.reference_duration(take)
    if args.duration is not None:
        duration = _io.number(args.duration, "--duration", 0, duration)
    cues = [span(pair, rate, "--take-cue") for pair in args.take_cue]
    ordered(cues, _io.sample(duration, rate, "Output duration"), "--take-cue spans")
    return place(args, voice, take, duration, [cue.start for cue in cues], [cue.end for cue in cues])


def mouth_crop(face, relative, width: int, height: int) -> tuple[int, int, int, int]:
    x, y, w, h = face
    if x < 0 or y < 0 or w < 1 or h < 1 or x + w > width or y + h > height:
        raise FilmflowError("--face-box must fit inside the decoded video")
    left, top, across, down = (_io.number(value, "--mouth-box", 0, 1) for value in relative)
    if left + across > 1 or top + down > 1:
        raise FilmflowError("--mouth-box must fit inside the face box")
    x0, y0 = x + round(left * w), y + round(top * h)
    mw = x + round((left + across) * w) - x0
    mh = y + round((top + down) * h) - y0
    if mw < 2 or mh < 2:
        raise FilmflowError("--mouth-box must cover at least two pixels in each dimension")
    return x0, y0, mw, mh


def mouth_events(aperture: list[float], window: int, minimum: float, gap: int) -> list[tuple[int, float]]:
    # Compare each opening with the lowest nearby aperture. Moving the baseline
    # forward through closing frames prevents a sustained open pose from retriggering.
    found = []
    for index in range(1, len(aperture)):
        if aperture[index] <= aperture[index - 1]:
            continue
        first = max(0, index - window)
        valley = first + int(np.argmin(aperture[first:index][::-1]))
        onset = index - (valley - first)
        rise = float(aperture[index] - aperture[onset - 1])
        if rise < minimum:
            continue
        if found and onset - found[-1][0] < gap:
            old_onset, old_rise = found[-1]
            found[-1] = old_onset, max(old_rise, rise)
        else:
            found.append((onset, rise))
    return found


def match_openings(times: list[float], hints: list[float], search: float) -> list[int]:
    # Match all hints in order, minimizing total distance to distinct openings.
    costs = [0.0] * (len(times) + 1)
    paths = []
    for hint in hints:
        row = [math.inf]
        chosen = [False]
        for index, time in enumerate(times):
            distance = abs(hint - time)
            pair = costs[index] + distance if distance <= search else math.inf
            chosen.append(pair <= row[-1] and math.isfinite(pair))
            row.append(min(pair, row[-1]))
        paths.append(chosen)
        costs = row
    if not math.isfinite(costs[-1]):
        raise FilmflowError("Could not match a distinct opening to every --near hint within --search")
    indices = []
    column = len(times)
    for chosen in reversed(paths):
        while not chosen[column]:
            column -= 1
        indices.append(column - 1)
        column -= 1
    return indices[::-1]


def lipsync(args) -> int:
    rate = _io.rate_for(args)
    voice, take = _io.local(args.voice), _io.local(args.take)
    media = probe(take, stream_details=True)
    require_unrotated(media["rotation"])
    crop = mouth_crop(args.face_box, args.mouth_box, media["width"], media["height"])
    fps = _io.number(args.analysis_fps if args.analysis_fps is not None else media["fps"],
                     "Analysis FPS", 1, 240)
    ratio = _io.number(args.dark_ratio, "--dark-ratio", 0.01, 0.99)
    opening = _io.number(args.min_opening, "--min-opening", 0.001, 1)
    window = _io.number(args.opening_window, "--opening-window", 0.001)
    gap = _io.number(args.event_gap, "--event-gap", 0.001)
    search = _io.number(args.search, "--search", 0)

    x, y, w, h = crop
    aw, ah = min(w, 96), min(h, 64)
    vf = (f"setpts=PTS-STARTPTS,fps={fps}:round=up,crop={w}:{h}:{x}:{y}:exact=1,"
          f"scale={aw}:{ah}:flags=area,format=gray")
    command = [*FFMPEG, *video_input(take), "-map", "0:V:0", "-vf", vf, "-an",
               "-threads", "1", "-c:v", "rawvideo", "-f", "rawvideo", "pipe:1"]
    aperture = []
    with pipe(command, stdout=subprocess.PIPE) as process:
        while raw := process.stdout.read(aw * ah):
            frame = np.frombuffer(raw, dtype=np.uint8).reshape(aw * ah)
            bright = np.percentile(frame, 75)
            aperture.append(float(np.mean(frame < bright * ratio)))
        if process.wait():
            raise FilmflowError(f"FFmpeg could not decode {take}")
    if len(aperture) < 2:
        raise FilmflowError("Take has too few analysis frames to measure mouth openings")

    events = mouth_events(aperture, max(1, round(window * fps)), opening, max(1, round(gap * fps)))
    times = [frame / fps for frame, _ in events]
    if args.near:
        hints = [_io.number(value, "--near", 0, media["duration"]) for value in args.near]
        if len(hints) != len(args.phrase) or any(a >= b for a, b in zip(hints, hints[1:])):
            raise FilmflowError("Supply one strictly increasing --near hint per phrase")
        selected = match_openings(times, hints, search)
    elif len(events) == len(args.phrase):
        selected = list(range(len(events)))
    else:
        raise FilmflowError(f"Measured {len(events)} openings for {len(args.phrase)} phrases. "
                            "Adjust the mouth box or sensitivity, or guide selection with --near.")
    targets = [round(times[index] * rate) for index in selected]
    return place(args, voice, take, media["duration"], targets, [None] * len(targets), {
        "face_box": args.face_box, "mouth_box": args.mouth_box, "analysis_fps": fps,
        "dark_ratio": ratio, "min_opening": opening, "opening_window_seconds": window,
        "event_gap_seconds": gap, "near_seconds": args.near, "search_seconds": search,
    }, {"mouth_openings": [{"seconds": frame / fps, "aperture_increase": rise}
                           for frame, rise in events], "selected_openings": selected})
