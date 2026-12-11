"""Per-frame picture measurements and local anomaly review."""
from __future__ import annotations

import csv
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from ...config import FilmflowError
from .colour import to_lab
from .io import Video, finish, paired, protected_output
from .motion import LUMA, analysis_size, as_gray, flow, opencv, remap, resize
from .restore import detail_bands


def signal(cv, image, previous, args):
    gray = image @ LUMA
    fine, mid = detail_bands(cv, gray, args.fine_sigma, args.mid_sigma)
    colour = to_lab(image).mean(axis=(0, 1))
    row = {"detail_fine": float(np.abs(fine).mean()), "detail_mid": float(np.abs(mid).mean()),
           "flow_residual": None, "motion_p95": None, "colour_step": None,
           "lab_l": float(colour[0]), "lab_a": float(colour[1]), "lab_b": float(colour[2])}
    if previous is not None:
        prev_gray, prev_colour = previous
        motion = flow(cv, np.rint(prev_gray).astype(np.uint8), as_gray(image), args.flow_window)
        corrected = remap(cv, gray, motion, 1)
        row["flow_residual"] = float(np.mean(np.abs(prev_gray - corrected)))
        row["motion_p95"] = float(np.percentile(np.linalg.norm(motion, axis=-1), 95))
        row["colour_step"] = float(np.linalg.norm(colour - prev_colour))
    return row, (gray, colour)


def measure(cv, args, source, reference):
    size = analysis_size(source.size, args.analysis_width)

    def collect(pairs):
        rows = []
        previous, prev_ref = None, None
        for i, (rgb, ref) in enumerate(pairs):
            values, previous = signal(cv, resize(cv, rgb, size), previous, args)
            row = {"frame": i, **values}
            if ref is not None:
                ref_values, prev_ref = signal(cv, resize(cv, ref, size), prev_ref, args)
                row.update({f"reference_{key}": val for key, val in ref_values.items()})
                for key in ("detail_fine", "detail_mid", "flow_residual", "motion_p95", "colour_step"):
                    row[f"delta_{key}"] = None if row[key] is None else row[key] - ref_values[key]
                row["colour_delta_e"] = float(np.linalg.norm(previous[1] - prev_ref[1]))
            rows.append(row)
        return rows

    if reference is None:
        with source.frames() as images:
            return collect((rgb, None) for rgb in images)
    with paired(source, reference, reference_start=args.reference_start) as pairs:
        return collect(pairs)


def flag(rows, args, has_reference):
    floors = {"detail_fine": args.detail_floor, "detail_mid": args.detail_floor,
              "flow_residual": args.residual_floor, "motion_p95": args.motion_floor,
              "colour_step": args.colour_floor}
    if has_reference:
        floors.update({f"delta_{key}": floor for key, floor in list(floors.items())})
        floors["colour_delta_e"] = args.colour_floor
    for row in rows:
        row["anomaly_score"] = 0.0
        row["flags"] = []
    for key, floor in floors.items():
        values = np.array([row[key] for row in rows], dtype=np.float64)
        for i, row in enumerate(rows):
            if not np.isfinite(values[i]):
                continue
            left = values[max(0, i - args.baseline):i]
            right = values[i + 1:i + 1 + args.baseline]
            adjacent = np.concatenate((left, right))
            adjacent = adjacent[np.isfinite(adjacent)]
            if not adjacent.size:
                continue
            center = np.median(adjacent)
            mad = 1.4826 * np.median(np.abs(adjacent - center))
            deviation = abs(values[i] - center)
            row[f"{key}_baseline"] = float(center)
            score = float(deviation / max(floor, args.threshold * mad))
            row["anomaly_score"] = max(score, row["anomaly_score"])
            if score > 1:
                row["flags"].append(key)
    return rows


def strip_thumbnails(video, indices, size):
    first, last = min(indices), max(indices)
    thumbs = {}
    with video.frames(first, last + 1) as frames:
        for i, rgb in enumerate(frames, first):
            if i in indices:
                thumb = Image.fromarray(rgb)
                thumb.thumbnail(size, Image.Resampling.LANCZOS)
                thumbs[i] = thumb
    return thumbs


def write_strips(source, reference, rows, args, directory):
    ranked = sorted((row for row in rows if row["flags"]),
                    key=lambda row: row["anomaly_score"], reverse=True)
    if not ranked:
        return []
    centers = []
    for gap in (2 * args.strip_radius, 0):
        for row in ranked:
            i = row["frame"]
            if len(centers) < args.strips and all(abs(i - old) > gap for old in centers):
                centers.append(i)
    groups = [range(max(0, center - args.strip_radius), min(len(rows), center + args.strip_radius + 1))
              for center in centers]
    indices = {i for group in groups for i in group}
    width = args.strip_width
    tile_h = max(1, round(width * source.size[1] / source.size[0]))
    tile_size = (width, tile_h)
    pictures = strip_thumbnails(source, indices, tile_size)
    references = {}
    if reference is not None:
        references = strip_thumbnails(reference, {i + args.reference_start for i in indices}, tile_size)
    row_h = tile_h + 20
    artifacts = []
    for n, (center, group) in enumerate(zip(centers, groups), 1):
        canvas = Image.new("RGB", (width * len(group), row_h * (2 if reference else 1)), "#222222")
        draw = ImageDraw.Draw(canvas)
        for column, index in enumerate(group):
            entries = [(pictures[index], f"Source {index}")]
            if reference is not None:
                ref_index = index + args.reference_start
                entries.append((references[ref_index], f"Reference {ref_index}"))
            for line, (thumb, label) in enumerate(entries):
                x, y = column * width, line * row_h
                canvas.paste(thumb, (x + (width - thumb.width) // 2, y + (tile_h - thumb.height) // 2))
                draw.text((x + 4, y + tile_h + 3), label, fill="#ffcf65" if index == center else "white")
        name = f"strip-{n:02d}.jpg"
        canvas.save(directory / name, quality=90)
        artifacts.append({"file": name, "center_frame": center})
    return artifacts


def run(args) -> int:
    cv = opencv()
    source = Video(args.source)
    reference = Video(args.reference) if args.reference is not None else None
    if args.reference_start and reference is None:
        raise FilmflowError("--reference-start requires --reference")
    if args.fine_sigma >= args.mid_sigma:
        raise FilmflowError("--fine-sigma must be less than --mid-sigma")
    inputs = [source.path, reference.path] if reference else [source.path]
    out = args.out.expanduser()
    if out.is_symlink() or (out.exists() and not out.is_dir()):
        raise FilmflowError(f"QA output must be a directory: {out}")
    if out.exists() and not args.force:
        raise FilmflowError(f"{out} exists; pass --force to write reports there")
    protected_output(Path(f"{out}.json"), inputs, (".json",), args.force)
    csv_path = protected_output(out / "frames.csv", inputs, (".csv",), args.force)
    summary = protected_output(out / "summary.md", inputs, (".md",), args.force)
    for n in range(1, args.strips + 1):
        protected_output(out / f"strip-{n:02d}.jpg", inputs, (".jpg",), args.force)

    rows = flag(measure(cv, args, source, reference), args, reference is not None)
    strips = write_strips(source, reference, rows, args, out)
    flagged = [row for row in rows if row["flags"]]
    columns = list(dict.fromkeys(key for row in rows for key in row))
    with csv_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows({**row, "flags": " ".join(row["flags"])} for row in rows)
    notes = ["# Frame QA", "", f"Reviewed {len(rows)} frames. Flagged {len(flagged)}.",
             "", "Frame indices start at zero. Flags compare each measurement to its neighbours.",
             "Motion is in analysis pixels, signal levels use 8-bit RGB, and colour uses CIE Lab.", ""]
    if flagged:
        notes += ["| Frame | Signals |", "| ---: | --- |"]
        notes += [f"| {row['frame']} | {', '.join(row['flags'])} |" for row in flagged]
        notes.append("")
    notes += [f"- [{strip['file']}]({strip['file']}) — frame {strip['center_frame']}" for strip in strips]
    summary.write_text("\n".join(notes) + "\n", encoding="utf-8")
    return finish(args, out, inputs, {"frames": len(rows), "flagged_frames": len(flagged), "strips": strips,
                                      "analysis_size": analysis_size(source.size, args.analysis_width)},
                  ["Flags indicate local deviations and require visual review."])
