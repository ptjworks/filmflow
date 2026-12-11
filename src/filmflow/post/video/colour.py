"""D65 colour matching and display-referred 3D lookup tables."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import yaml
from PIL import Image

from ...config import FilmflowError
from ...media.probe import probe
from .. import common
from .io import (IMAGE_SUFFIXES, VIDEO_SUFFIXES, Video, destination, finish, frame_range, local_input,
                 paired, picture, sampled, write_video)

RGB_XYZ = np.array([[0.4124564, 0.3575761, 0.1804375],
                    [0.2126729, 0.7151522, 0.0721750],
                    [0.0193339, 0.1191920, 0.9503041]], dtype=np.float32)
XYZ_RGB = np.linalg.inv(RGB_XYZ)
D65 = np.array([0.95047, 1.0, 1.08883], dtype=np.float32)
DELTA = 6 / 29
YAML_SUFFIXES = (".yaml", ".yml")
REENCODE = "The full video is re-encoded in BT.709. Source GOPs are not passed through."
MAX_TRAINING_PIXELS = 65_536
ERROR_BATCH_SIZE = 16_384


def to_lab(rgb: np.ndarray) -> np.ndarray:
    display = rgb.astype(np.float32) / 255
    linear = np.where(display <= 0.04045, display / 12.92, ((display + 0.055) / 1.055) ** 2.4)
    xyz = (linear @ RGB_XYZ.T) / D65
    x, y, z = np.moveaxis(np.where(xyz > DELTA**3, np.cbrt(xyz), xyz / (3 * DELTA**2) + 4 / 29), -1, 0)
    return np.stack((116 * y - 16, 500 * (x - y), 200 * (y - z)), axis=-1)


def to_rgb(lab: np.ndarray) -> np.ndarray:
    light, a, b = np.moveaxis(lab, -1, 0)
    y = (np.clip(light, 0, 100) + 16) / 116
    xyz = np.stack((y + a / 500, y, y - b / 200), axis=-1)
    xyz = D65 * np.where(xyz > DELTA, xyz**3, 3 * DELTA**2 * (xyz - 4 / 29))
    linear = np.clip(xyz @ XYZ_RGB.T, 0, 1)
    display = np.where(linear <= 0.0031308, 12.92 * linear, 1.055 * linear ** (1 / 2.4) - 0.055)
    return quantize(display * 255)


def quantize(rgb: np.ndarray) -> np.ndarray:
    return np.rint(np.clip(rgb, 0, 255)).astype(np.uint8)


def thumbnail(image: np.ndarray, width: int) -> np.ndarray:
    h, w = image.shape[:2]
    if w <= width:
        return image
    return np.asarray(Image.fromarray(image).resize((width, max(1, round(h * width / w))), Image.Resampling.BOX))


def lab_statistics(frames: Iterable[np.ndarray], width: int) -> dict:
    count = pixels = 0
    sum_lab = np.zeros(3)
    sum_squared = np.zeros(3)
    for rgb in frames:
        values = to_lab(thumbnail(rgb, width)).reshape(-1, 3)
        sum_lab += values.sum(axis=0, dtype=np.float64)
        sum_squared += np.square(values, dtype=np.float64).sum(axis=0)
        count += 1
        pixels += len(values)
    mean = sum_lab / pixels
    std = np.sqrt(np.maximum(sum_squared / pixels - mean**2, 0))
    return {"sampled_frames": count, "mean": mean.tolist(), "std": std.tolist()}


def match(args) -> int:
    source = local_input(args.source)
    reference = local_input(args.reference)
    is_still = source.suffix.lower() in IMAGE_SUFFIXES
    if args.apply and is_still:
        raise FilmflowError("--apply requires a video input")
    out = destination(args, [source, reference], VIDEO_SUFFIXES if args.apply else YAML_SUFFIXES)
    frame_range(args.start, args.stop)
    if is_still:
        if args.start or args.stop not in (None, 1):
            raise FilmflowError("The only range for a still is [0, 1)")
        source_stats = lab_statistics([picture(source)], args.sample_width)
    else:
        video = Video(source)
        with video.frames(args.start, args.stop) as images:
            source_stats = lab_statistics(sampled(images, args.sample_every), args.sample_width)
    ref_stats = lab_statistics([picture(reference, args.reference_frame)], args.sample_width)
    mean, std = np.array(source_stats["mean"]), np.array(source_stats["std"])
    target_mean, target_std = np.array(ref_stats["mean"]), np.array(ref_stats["std"])
    lo, hi = args.chroma_scale
    if lo > hi:
        raise FilmflowError("--chroma-scale requires MIN <= MAX")
    scales = np.divide(target_std[1:], std[1:], out=np.ones(2), where=std[1:] > 1e-3).clip(lo, hi)
    offsets = target_mean[1:] - scales * mean[1:]
    correction = {"start": args.start, "stop": 1 if is_still else args.stop,
                  "l_offset": float(target_mean[0] - mean[0]),
                  "a_scale": float(scales[0]), "a_offset": float(offsets[0]),
                  "b_scale": float(scales[1]), "b_offset": float(offsets[1])}
    recipe = {"corrections": [correction]}
    warnings = []
    measurements = {"source_lab": source_stats, "reference_lab": ref_stats, "recipe": recipe}
    if args.apply:
        corrections = parse_recipe(recipe, video.size)
        measurements["frames"] = apply_recipe(video, out, corrections, args.crf, args.force)
        warnings.append(REENCODE)
    else:
        out.write_text(yaml.safe_dump(recipe, sort_keys=False), encoding="utf-8")
    return finish(args, out, [source, reference], measurements, warnings)


@dataclass(frozen=True)
class Correction:
    start: int
    stop: int | None
    offset: np.ndarray
    scale: np.ndarray
    strength: float
    ellipse: tuple[float, ...] | None
    feather: float

    def grade(self, image: np.ndarray) -> np.ndarray:
        if self.strength == 0:
            return image
        if self.ellipse is None:
            lab = to_lab(image)
            return to_rgb(lab + self.strength * (lab * (self.scale - 1) + self.offset))
        cx, cy, rx, ry = self.ellipse
        h, w = image.shape[:2]
        left, right = max(0, int(np.floor(cx - rx))), min(w, int(np.ceil(cx + rx)))
        top, bottom = max(0, int(np.floor(cy - ry))), min(h, int(np.ceil(cy + ry)))
        pixels = image[top:bottom, left:right]
        x = (np.arange(left, right, dtype=np.float32) + 0.5 - cx) / rx
        y = (np.arange(top, bottom, dtype=np.float32) + 0.5 - cy) / ry
        dist = np.hypot(x[None, :], y[:, None])
        alpha = np.clip((1 - dist) / self.feather, 0, 1) if self.feather else dist <= 1
        lab = to_lab(pixels)
        result = image.copy()
        result[top:bottom, left:right] = to_rgb(lab + (self.strength * alpha[..., None]) *
                                                (lab * (self.scale - 1) + self.offset))
        return result


def parse_recipe(data: dict, size: tuple[int, int]) -> list[Correction]:
    if not isinstance(data, dict) or not isinstance(data.get("corrections"), list) or not data["corrections"]:
        raise FilmflowError("YAML must contain a nonempty corrections list")
    defaults = {"l_offset": 0, "a_scale": 1, "a_offset": 0, "b_scale": 1, "b_offset": 0,
                "strength": 1, "feather": 0.3}
    corrections = []
    for index, row in enumerate(data["corrections"], 1):
        try:
            if not isinstance(row, dict) or set(row) - (defaults.keys() | {"start", "stop", "ellipse"}):
                raise ValueError
            start, stop = row.get("start", 0), row.get("stop")
            if type(start) is not int or start < 0 or (stop is not None and (type(stop) is not int or stop <= start)):
                raise ValueError
            values = {key: float(row.get(key, default)) for key, default in defaults.items()}
            if not np.isfinite(list(values.values())).all():
                raise ValueError
            strength, feather = values["strength"], values["feather"]
            if not (0 <= strength <= 1 and 0 <= feather <= 1 and min(values["a_scale"], values["b_scale"]) >= 0):
                raise ValueError
            ellipse = None
            if "ellipse" in row:
                cx, cy, rx, ry = ellipse = tuple(map(float, row["ellipse"]))
                w, h = size
                if not (np.isfinite(ellipse).all() and rx > 0 and ry > 0
                        and -rx < cx < w + rx and -ry < cy < h + ry):
                    raise ValueError
            scale = np.array([1, values["a_scale"], values["b_scale"]], dtype=np.float32)
            offset = np.array([values["l_offset"], values["a_offset"], values["b_offset"]], dtype=np.float32)
        except (ValueError, TypeError, OverflowError) as exc:
            raise FilmflowError(f"Invalid Lab correction at entry {index}") from exc
        corrections.append(Correction(start, stop, offset, scale, strength, ellipse, feather))
    corrections.sort(key=lambda correction: correction.start)
    for a, b in zip(corrections, corrections[1:]):
        if a.stop is None or a.stop > b.start:
            raise FilmflowError("Lab correction ranges must not overlap")
    return corrections


def apply_recipe(video: Video, out: Path, corrections: list[Correction], crf: int, force: bool) -> int:
    def grade(images):
        active = iter(corrections)
        correction = next(active)
        for i, rgb in enumerate(images):
            if correction is not None and correction.stop is not None and i >= correction.stop:
                correction = next(active, None)
            yield correction.grade(rgb) if correction is not None and i >= correction.start else rgb
        last = corrections[-1]
        if i < last.start or (last.stop is not None and i + 1 < last.stop):
            raise FilmflowError("Lab correction range extends past the end of the video")

    with video.frames() as images:
        return write_video(video, out, grade(images), crf=crf, force=force)


@dataclass(frozen=True)
class Cube:
    grid: np.ndarray
    low: np.ndarray
    high: np.ndarray

    def interpolate(self, rgb: np.ndarray) -> np.ndarray:
        end = self.grid.shape[0] - 1
        scaled = np.clip((rgb - self.low) / (self.high - self.low), 0, 1) * end
        lower = np.minimum(scaled.astype(np.intp), end - 1)
        r, g, b = np.moveaxis(lower, -1, 0)
        fr, fg, fb = np.moveaxis(scaled - lower, -1, 0)
        result = np.zeros_like(rgb, dtype=np.float32)
        for dr, wr in ((0, 1 - fr), (1, fr)):
            for dg, wg in ((0, 1 - fg), (1, fg)):
                for db, wb in ((0, 1 - fb), (1, fb)):
                    result += (wr * wg * wb)[..., None] * self.grid[r + dr, g + dg, b + db]
        return result

    def grade(self, rgb: np.ndarray) -> np.ndarray:
        graded = np.empty_like(rgb)
        for y in range(0, len(rgb), 32):
            rows = rgb[y:y + 32].astype(np.float32) / 255
            graded[y:y + 32] = quantize(255 * self.interpolate(rows))
        return graded


def read_cube(path: Path) -> Cube:
    n = 0
    low, high = np.zeros(3, np.float32), np.ones(3, np.float32)
    values = []
    try:
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            fields = line.split("#", 1)[0].split()
            if not fields or fields[0] == "TITLE":
                continue
            key, *args = fields
            if key == "LUT_3D_SIZE" and n == 0:
                n, = map(int, args)
                if not 2 <= n <= 128:
                    raise ValueError
            elif key in ("DOMAIN_MIN", "DOMAIN_MAX"):
                limits = np.array(args, dtype=np.float32)
                if len(limits) != 3:
                    raise ValueError
                if key == "DOMAIN_MIN":
                    low = limits
                else:
                    high = limits
            elif key == "LUT_3D_INPUT_RANGE":
                start, stop = map(float, args)
                low.fill(start)
                high.fill(stop)
            elif n and len(fields) == 3 and len(values) < n**3:
                values.append([float(value) for value in fields])
            else:
                raise ValueError
        table = np.array(values, dtype=np.float32)
        if not n or len(values) != n**3 or not np.isfinite(table).all():
            raise ValueError
        if not np.isfinite([low, high]).all() or np.any(high <= low):
            raise ValueError
    except (ValueError, UnicodeError) as exc:
        raise FilmflowError(f"Invalid 3D .cube LUT: {path}") from exc
    return Cube(table.reshape(n, n, n, 3).transpose(2, 1, 0, 3), low, high)


def apply(args) -> int:
    video = Video(args.source)
    settings = local_input(args.correction)
    out = destination(args, [video.path, settings])
    if settings.suffix.lower() == ".cube":
        cube = read_cube(settings)
        with video.frames() as images:
            count = write_video(video, out, (cube.grade(rgb) for rgb in images), crf=args.crf, force=args.force)
        measurements = {"lut_size": len(cube.grid), "frames": count}
    elif settings.suffix.lower() in YAML_SUFFIXES:
        try:
            data = yaml.safe_load(settings.read_text(encoding="utf-8"))
        except (yaml.YAMLError, UnicodeError) as exc:
            raise FilmflowError(f"Invalid YAML correction: {settings}") from exc
        corrections = parse_recipe(data, video.size)
        count = apply_recipe(video, out, corrections, args.crf, args.force)
        measurements = {"corrections": len(corrections), "frames": count}
    else:
        raise FilmflowError("Correction must be a .yaml, .yml or .cube file")
    return finish(args, out, [video.path, settings], measurements, [REENCODE])


def training_pixels(a: np.ndarray, b: np.ndarray, width: int, percentile: float, limit: int):
    a = thumbnail(a, width)
    h, w = a.shape[:2]
    b = np.asarray(Image.fromarray(b).resize((w, h), Image.Resampling.BOX))
    x, y = a.astype(np.float32) / 255, b.astype(np.float32) / 255
    # Screen gradients in both images so small registration errors at edges
    # have less influence on the fit.
    gradient = np.zeros((h, w), np.float32)
    for rgb in (x, y):
        dx = np.abs(np.diff(rgb, axis=1, prepend=rgb[:, :1])).max(axis=-1)
        dy = np.abs(np.diff(rgb, axis=0, prepend=rgb[:1])).max(axis=-1)
        gradient = np.maximum(gradient, np.maximum(dx, dy))
    eligible = gradient <= np.percentile(gradient, percentile)
    x, y = x[eligible], y[eligible]
    if len(x) > limit:
        rows = np.linspace(0, len(x) - 1, limit, dtype=np.intp)
        x, y = x[rows], y[rows]
    return x, y


def fit_cube(x: np.ndarray, y: np.ndarray, size: int, ridge: float, sigma: float):
    ndimage = common.need("scipy.ndimage")
    # A regularized affine map supplies values where little colour evidence exists.
    design = np.column_stack((x - x.mean(axis=0), np.ones(len(x))))
    residual = y - x
    weights = np.ones(len(x))
    penalty = np.diag([ridge * len(x)] * 3 + [0])
    for _ in range(4):
        gram = design.T @ (weights[:, None] * design)
        matrix = np.linalg.solve(gram + penalty, design.T @ (weights[:, None] * residual))
        error = np.linalg.norm(residual - design @ matrix, axis=1)
        cutoff = float(np.median(error) + 3 * np.median(np.abs(error - np.median(error))))
        weights = np.minimum(1, max(cutoff, 1 / 255) / np.maximum(error, 1e-5))
    residual -= design @ matrix
    coords = np.rint(x * (size - 1)).astype(np.intp)
    shape = (size,) * 3
    index = np.ravel_multi_index(coords.T, shape)
    mass = np.bincount(index, weights, minlength=size**3).reshape(shape)
    density = ndimage.gaussian_filter(mass, sigma, mode="nearest")
    totals = np.stack([np.bincount(index, weights * channel, minlength=size**3).reshape(shape)
                       for channel in residual.T], axis=-1)
    totals = ndimage.gaussian_filter(totals, (sigma, sigma, sigma, 0), mode="nearest")
    axis = np.linspace(0, 1, size, dtype=np.float32)
    grid = np.stack(np.meshgrid(axis, axis, axis, indexing="ij"), axis=-1)
    prior = grid + (grid - x.mean(axis=0)) @ matrix[:3] + matrix[3]
    correction = totals / (density[..., None] + max(0.01, 0.01 * density.max()))
    cube = Cube(np.clip(prior + correction, 0, 1).astype(np.float32), np.zeros(3), np.ones(3))
    before = after = 0.0
    for start in range(0, len(x), ERROR_BATCH_SIZE):
        batch = slice(start, start + ERROR_BATCH_SIZE)
        before += np.abs(y[batch] - x[batch]).sum(dtype=np.float64)
        after += np.abs(y[batch] - cube.interpolate(x[batch])).sum(dtype=np.float64)
    scale = 255 / x.size
    return cube, {"paired_pixels": len(x), "sampled_grid_cells": int(np.count_nonzero(mass)),
                  "training_rgb_mae_before": float(before * scale), "training_rgb_mae_after": float(after * scale)}


def lut(args) -> int:
    source, reference = Video(args.source), Video(args.reference)
    out = destination(args, [source.path, reference.path], (".cube",))
    frame_range(args.start, args.stop)
    common.need("scipy.ndimage")
    stop = args.stop if args.stop is not None else probe(source.path, count_frames=True)["frames"]
    eligible = range(args.start, stop, args.sample_every)
    if not eligible:
        raise FilmflowError(f"Requested frame range is outside {source.path}")
    sample_count = min(len(eligible), args.max_samples)
    last_step = len(eligible) - 1
    steps = [last_step // 2] if sample_count == 1 else np.rint(np.linspace(0, last_step, sample_count)).astype(np.intp)
    indices = {eligible[step] for step in steps}
    per_frame = MAX_TRAINING_PIXELS // sample_count
    patches = []
    with paired(source, reference, start=args.start, stop=args.stop, reference_start=args.reference_start) as images:
        for index, (a, b) in enumerate(images, args.start):
            if index in indices:
                patches.append(training_pixels(a, b, args.sample_width, args.gradient_percentile, per_frame))
    x, y = (np.concatenate(parts) for parts in zip(*patches))
    cube, measurements = fit_cube(x, y, args.size, args.ridge, args.lut_sigma)
    rows = cube.grid.transpose(2, 1, 0, 3).reshape(-1, 3)
    with out.open("w", encoding="utf-8") as stream:
        stream.write(f"LUT_3D_SIZE {args.size}\nDOMAIN_MIN 0 0 0\nDOMAIN_MAX 1 1 1\n")
        np.savetxt(stream, rows, fmt="%.7f")
    measurements["sampled_frames"] = len(patches)
    warnings = ["The fit is reliable only over colours represented in the paired frames. Check that both videos are spatially aligned."]
    return finish(args, out, [source.path, reference.path], measurements, warnings)
