"""Audit exact sample placements and check continuity of protected source spans."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from ...config import FilmflowError
from ...media.probe import probe
from . import _io
from .alignment import Span, ordered, span


def placements_from(path: Path, rate: int) -> list[tuple[Span, int]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if data["parameters"]["rate_hz"] != rate:
            raise FilmflowError(f"{path}: use the same --rate as the placement report")
        rows = data["measurements"]["placements"]
        fields = "source_start_sample", "source_end_sample", "at_sample"
        coordinates = [tuple(row[key] for key in fields) for row in rows]
        if not coordinates or any(type(value) is not int or value < 0
                                  for row in coordinates for value in row):
            raise ValueError
    except (KeyError, TypeError, ValueError) as exc:
        raise FilmflowError(f"{path}: expected an alignment report with sample placements") from exc
    return [(Span(first, last), at) for first, last, at in coordinates]


def compare(source, rendered, clip: Span, at: int, tolerance: float) -> dict:
    count = min(max(0, len(rendered) - at), clip.length)
    maximum = squared = 0.0
    mismatches = 0
    for start in range(0, count, 65_536):
        end = min(start + 65_536, count)
        difference = np.subtract(source[clip.start + start:clip.start + end], rendered[at + start:at + end],
                                 dtype=np.float64)
        np.abs(difference, out=difference)
        maximum = max(maximum, float(difference.max()))
        mismatches += int(np.count_nonzero(difference > tolerance))
        np.square(difference, out=difference)
        squared += float(difference.sum())
    return {
        "source_start_sample": clip.start, "source_end_sample": clip.end, "at_sample": at,
        "max_abs_error": maximum if count else None,
        "rms_error": float(np.sqrt(squared / count)) if count else None,
        "mismatched_samples": mismatches, "missing_samples": clip.length - count,
        "passed": count == clip.length and not mismatches,
    }


def verify(args) -> int:
    rate = _io.rate_for(args)
    tolerance = _io.number(args.tolerance, "--tolerance", 0)
    voice, render = _io.local(args.voice), _io.local(args.render)
    placement_file = _io.local(args.placements) if args.placements else None
    if placement_file:
        placements = placements_from(placement_file, rate)
    else:
        placements = [(span((start, end), rate, "--slice"), _io.sample(at, rate, "--slice placement"))
                      for start, end, at in args.slice]
    protected = [span(pair, rate, "--protected") for pair in args.protected]
    inputs = [voice, render] + ([placement_file] if placement_file else [])

    with _io.delivery(args, inputs, _io.JSON) as (work, report):
        source = _io.decode(voice, rate)
        ordered([clip for clip, _ in placements], len(source), "Source slices")
        end = 0
        for clip, at in placements:
            if at < end:
                raise FilmflowError("Rendered slice placements must be ordered and non-overlapping")
            end = at + clip.length
        if any(item.end > len(source) for item in protected):
            raise FilmflowError("Protected spans must fit inside the source audio")

        media = probe(render)
        decoded = _io.decode(render, rate, timeline=True) if media["has_audio"] else np.array([], dtype=np.float32)
        rows = [compare(source, decoded, clip, at, tolerance) for clip, at in placements]
        words = []
        for item in protected:
            covering = next(((clip, at) for clip, at in placements
                             if clip.start <= item.start and item.end <= clip.end), None)
            if covering is None:
                words.append({"source_start_sample": item.start, "source_end_sample": item.end,
                              "passed": False, "reason": "Span is not contained in one placed slice"})
            else:
                clip, at = covering
                words.append(compare(source, decoded, item, at + item.start - clip.start, tolerance))
        passed = all(row["passed"] for row in rows + words)
        warnings = []
        if not media["has_audio"]:
            warnings.append("The rendered video has no audio stream")
        if not passed:
            warnings.append("One or more source slices or protected spans failed the waveform check")
        results = {"passed": passed, "slices": rows, "protected_spans": words}
        work.write_text(_io.dumps(results), encoding="utf-8")
        report.update(_io.payload({"voice": voice, "render": render, "placements": placement_file},
                                  {"rate_hz": rate, "tolerance": tolerance}, results, warnings))
    if not passed:
        raise FilmflowError("Dialogue verification failed; see the JSON output")
    return 0
