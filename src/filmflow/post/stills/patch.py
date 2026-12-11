"""Patch an edited region from a model edit back into an approved keyframe."""
from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from ...config import FilmflowError
from .. import common
from ._util import IMAGE_SUFFIXES, boxes_mask, load_mask, load_rgb, ndimage, nonneg_float, nonneg_int, save_rgb


def _luma(rgb: np.ndarray) -> np.ndarray:
    return rgb[..., 0] * 0.299 + rgb[..., 1] * 0.587 + rgb[..., 2] * 0.114


def _shift_score(
    orig_g: np.ndarray,
    edit_g: np.ndarray,
    ref: np.ndarray,
    bounds: tuple[int, int, int, int],
    dx: int,
    dy: int,
    cap: float | None,
) -> float | None:
    h, w = orig_g.shape
    y0, y1, x0, x1 = bounds
    yy0, yy1 = max(y0, -dy), min(y1, h - dy)
    xx0, xx1 = max(x0, -dx), min(x1, w - dx)
    if yy0 >= yy1 or xx0 >= xx1:
        return None
    sub_ref = ref[yy0:yy1, xx0:xx1]
    if not sub_ref.any():
        return None
    diff = np.abs(orig_g[yy0:yy1, xx0:xx1] - edit_g[yy0 + dy:yy1 + dy, xx0 + dx:xx1 + dx])[sub_ref]
    if cap is not None:
        diff = np.minimum(diff, cap)
    return float(diff.mean())


def _downsample(gray: np.ndarray, ref: np.ndarray, factor: int) -> tuple[np.ndarray, np.ndarray]:
    h = (gray.shape[0] // factor) * factor
    w = (gray.shape[1] // factor) * factor
    small_g = gray[:h, :w].reshape(h // factor, factor, w // factor, factor).mean(axis=(1, 3))
    small_r = ref[:h, :w].reshape(h // factor, factor, w // factor, factor).any(axis=(1, 3))
    return small_g, small_r


def _find_shift(
    orig_g: np.ndarray,
    edit_g: np.ndarray,
    ref: np.ndarray,
    search: int,
    cap: float | None,
) -> tuple[int, int, float, float]:
    h, w = orig_g.shape
    radius = min(search, max(0, min(h, w) // 2 - 1))
    ys, xs = np.nonzero(ref)
    bounds = (int(ys.min()), int(ys.max()) + 1, int(xs.min()), int(xs.max()) + 1)
    d0 = _shift_score(orig_g, edit_g, ref, bounds, 0, 0, cap)
    if d0 is None or radius == 0:
        return 0, 0, float(d0 or 0.0), float(d0 or 0.0)

    best_d, best_dx, best_dy = d0, 0, 0
    area = (bounds[1] - bounds[0]) * (bounds[3] - bounds[2])
    if area > 160_000 and radius > 4:
        factor = 4 if area > 640_000 and radius >= 8 else 2
        og_s, ref_s = _downsample(orig_g, ref, factor)
        eg_s, _ = _downsample(edit_g, ref, factor)
        ys_s, xs_s = np.nonzero(ref_s)
        if xs_s.size:
            b_s = (int(ys_s.min()), int(ys_s.max()) + 1, int(xs_s.min()), int(xs_s.max()) + 1)
            r_s = max(1, (radius + factor - 1) // factor)
            coarse = (float("inf"), 0, 0)
            for dy in range(-r_s, r_s + 1):
                for dx in range(-r_s, r_s + 1):
                    score = _shift_score(og_s, eg_s, ref_s, b_s, dx, dy, cap)
                    if score is not None and score < coarse[0] - 1e-6:
                        coarse = (score, dx, dy)
            cx, cy = coarse[1] * factor, coarse[2] * factor
            for dy in range(max(-radius, cy - factor), min(radius, cy + factor) + 1):
                for dx in range(max(-radius, cx - factor), min(radius, cx + factor) + 1):
                    score = _shift_score(orig_g, edit_g, ref, bounds, dx, dy, cap)
                    if score is not None and score < best_d - 1e-6:
                        best_d, best_dx, best_dy = score, dx, dy
            return best_dx, best_dy, d0, best_d

    for dy in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            score = _shift_score(orig_g, edit_g, ref, bounds, dx, dy, cap)
            if score is not None and score < best_d - 1e-6:
                best_d, best_dx, best_dy = score, dx, dy
    return best_dx, best_dy, d0, best_d


def _align_affine(
    orig_g: np.ndarray,
    edit: np.ndarray,
    edit_g: np.ndarray,
    region: np.ndarray | None,
    dx0: int,
    dy0: int,
    search: int,
    ndi: Any,
) -> tuple[np.ndarray, dict[str, Any]] | None:
    h, w = orig_g.shape
    tile = min(96, max(16, min(h, w) // 4))
    step = max(8, tile // 2)
    local_r = min(max(4, search), max(4, tile // 2))
    excl = None
    if region is not None and region.any():
        pad = min(30, max(4, min(h, w) // 10))
        excl = ndi.binary_dilation(region, iterations=pad)

    points: list[tuple[float, float]] = []
    u_vals: list[float] = []
    v_vals: list[float] = []
    for ty in range(0, h - tile + 1, step):
        for tx in range(0, w - tile + 1, step):
            if excl is not None and excl[ty:ty + tile, tx:tx + tile].any():
                continue
            patch_a = orig_g[ty:ty + tile, tx:tx + tile]
            if float(patch_a.std()) < 10.0:
                continue
            best = (float("inf"), dx0, dy0)
            for dy in range(dy0 - local_r, dy0 + local_r + 1):
                if ty + dy < 0 or ty + tile + dy > h:
                    continue
                for dx in range(dx0 - local_r, dx0 + local_r + 1):
                    if tx + dx < 0 or tx + tile + dx > w:
                        continue
                    score = float(np.abs(patch_a - edit_g[ty + dy:ty + tile + dy, tx + dx:tx + tile + dx]).mean())
                    if score < best[0] - 1e-6:
                        best = (score, dx, dy)
            if best[0] < 14.0:
                points.append((tx + tile / 2.0, ty + tile / 2.0))
                u_vals.append(float(best[1]))
                v_vals.append(float(best[2]))

    if len(points) < 4:
        return None
    pts = np.asarray(points, dtype=np.float64)
    u = np.asarray(u_vals, dtype=np.float64)
    v = np.asarray(v_vals, dtype=np.float64)
    design = np.column_stack([pts[:, 0], pts[:, 1], np.ones(len(pts))])
    keep = np.ones(len(pts), dtype=bool)
    cu = np.zeros(3)
    cv = np.zeros(3)
    res = np.zeros(len(pts))
    for _ in range(3):
        if int(keep.sum()) < 4:
            return None
        cu, *_ = np.linalg.lstsq(design[keep], u[keep], rcond=None)
        cv, *_ = np.linalg.lstsq(design[keep], v[keep], rcond=None)
        res = np.hypot(design @ cu - u, design @ cv - v)
        keep = res < max(1.5, 2.5 * float(np.median(res[keep])))
    if int(keep.sum()) < 4:
        return None

    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    sx = xx + (cu[0] * xx + cu[1] * yy + cu[2])
    sy = yy + (cv[0] * xx + cv[1] * yy + cv[2])
    warped = np.stack([ndi.map_coordinates(edit[..., c], [sy, sx], order=1, mode="nearest") for c in range(3)], axis=-1)
    info = {
        "tiles_used": int(keep.sum()),
        "tiles_total": int(len(pts)),
        "u": [round(float(val), 6) for val in cu],
        "v": [round(float(val), 6) for val in cv],
        "residual_px": round(float(res[keep].mean()), 3),
    }
    return warped, info


def patch_image(
    original: Path,
    edited: Path,
    out: Path,
    *,
    boxes: list[tuple[int, int, int, int]] | None = None,
    mask_path: Path | None = None,
    threshold: float = 14.0,
    diff_blur: float = 2.0,
    closing: int = 6,
    grow: int = 10,
    feather: float = 6.0,
    align: str = "shift",
    search: int = 14,
    ring: int = 40,
    force: bool = False,
) -> dict[str, Any]:
    """Patch changed or masked regions from ``edited`` into ``original``."""
    nonneg_float(threshold, "--threshold")
    nonneg_float(diff_blur, "--diff-blur")
    nonneg_int(closing, "--closing")
    nonneg_int(grow, "--grow")
    nonneg_float(feather, "--feather")
    nonneg_int(search, "--search")
    if ring < 1:
        raise FilmflowError("--ring must be an integer >= 1")
    if align not in ("none", "shift", "affine"):
        raise FilmflowError("--align must be none, shift or affine")

    inputs = [original, edited] + ([mask_path] if mask_path is not None else [])
    target = common.output(out, inputs, IMAGE_SUFFIXES, force=force, sidecar=True)
    ndi = ndimage()

    orig_u8, alpha = load_rgb(original)
    edit_u8, _ = load_rgb(edited)
    h, w = orig_u8.shape[:2]
    warnings: list[str] = []

    if edit_u8.shape[:2] != (h, w):
        ew, eh = edit_u8.shape[1], edit_u8.shape[0]
        warnings.append(f"Resized edited image from {ew}x{eh} to {w}x{h}")
        resized = Image.fromarray(edit_u8, mode="RGB").resize((w, h), Image.Resampling.LANCZOS)
        edit_u8 = np.asarray(resized, dtype=np.uint8)

    box_mask = boxes_mask((h, w), boxes) if boxes else None
    user_mask = load_mask(mask_path, (w, h)) if mask_path is not None else None
    if user_mask is not None and box_mask is not None:
        user_mask = np.where(box_mask, user_mask, 0.0).astype(np.float32)

    orig_f = orig_u8.astype(np.float32)
    edit_f = edit_u8.astype(np.float32)

    # Align EDITED to ORIGINAL before diffing and blending.
    align_info: dict[str, Any] = {"mode": align, "offset": [0, 0]}
    aligned_f = edit_f
    if align != "none" and search > 0:
        orig_g = _luma(orig_f)
        edit_g = _luma(edit_f)
        region = (user_mask > 0.05) if user_mask is not None else box_mask
        if region is not None and region.any():
            inner = ndi.binary_dilation(region, iterations=max(2, int(feather * 2) + 2))
            outer = ndi.binary_dilation(region, iterations=max(ring, int(feather * 2) + 4))
            ref = outer & ~inner
            if not ref.any():
                ref = ~region
            if not ref.any():
                ref = np.ones((h, w), dtype=bool)
            cap = None
        else:
            ref = np.ones((h, w), dtype=bool)
            cap = 25.0

        dx, dy, d0, d1 = _find_shift(orig_g, edit_g, ref, search, cap)
        align_info.update({
            "offset": [dx, dy],
            "ref_diff_before": round(d0, 3),
            "ref_diff_after": round(d1, 3),
        })
        if align == "affine":
            affine = _align_affine(orig_g, edit_f, edit_g, region, dx, dy, search, ndi)
            if affine is not None:
                aligned_f, aff_stats = affine
                aff_g = _luma(aligned_f)
                aff_diff = float(np.abs(orig_g - aff_g)[ref].mean())
                align_info["affine"] = aff_stats
                align_info["ref_diff_after"] = round(aff_diff, 3)
            else:
                warnings.append("Not enough textured tiles for affine alignment; fell back to shift")
                if (dx, dy) != (0, 0):
                    aligned_f = ndi.shift(edit_f, (-dy, -dx, 0), order=1, mode="nearest")
        elif (dx, dy) != (0, 0):
            aligned_f = ndi.shift(edit_f, (-dy, -dx, 0), order=1, mode="nearest")

    # Build blending weights in [0, 1].
    if user_mask is not None:
        if feather > 0:
            weights = ndi.gaussian_filter(user_mask, feather)
            solid = user_mask >= 0.99
            if solid.any():
                core = solid & (ndi.distance_transform_edt(solid) > feather * 2)
                weights[core] = 1.0
            weights = np.clip(weights, 0.0, 1.0)
        else:
            weights = np.clip(user_mask, 0.0, 1.0)
        if box_mask is not None:
            weights[~box_mask] = 0.0
    else:
        raw_diff = np.abs(orig_f - aligned_f).mean(axis=2)
        smoothed = ndi.gaussian_filter(raw_diff, diff_blur) if diff_blur > 0 else raw_diff
        changed = smoothed > threshold
        if box_mask is not None:
            changed &= box_mask
        if changed.any():
            if closing > 0:
                changed = ndi.binary_closing(changed, iterations=closing)
            if grow > 0:
                changed = ndi.binary_dilation(changed, iterations=grow)
            if box_mask is not None:
                changed &= box_mask
            weights = ndi.gaussian_filter(changed.astype(np.float32), feather) if feather > 0 else changed.astype(np.float32)
            if box_mask is not None:
                weights[~box_mask] = 0.0
        else:
            weights = np.zeros((h, w), dtype=np.float32)
            warnings.append("No changed pixels exceeded threshold; output matches original")

    weights[weights < 1e-3] = 0.0
    result = orig_u8.copy()
    active = weights > 0.0
    if active.any():
        blended = orig_f * (1.0 - weights[..., None]) + aligned_f * weights[..., None]
        result[active] = np.clip(blended[active] + 0.5, 0, 255).astype(np.uint8)

    save_rgb(result, target, alpha)
    ys, xs = np.nonzero(active)
    bbox = [int(xs.min()), int(ys.min()), int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)] if xs.size else None
    report_data = {
        "command": "still patch",
        "inputs": {
            "original": str(original),
            "edited": str(edited),
            "mask": str(mask_path) if mask_path is not None else None,
        },
        "parameters": {
            "boxes": [list(b) for b in boxes] if boxes else [],
            "threshold": threshold,
            "diff_blur": diff_blur,
            "closing": closing,
            "grow": grow,
            "feather": feather,
            "align": align,
            "search": search,
            "ring": ring,
        },
        "measurements": {
            "size": [w, h],
            "alignment": align_info,
            "patched_pixels": int((weights > 0.5).sum()),
            "blended_pixels": int(active.sum()),
            "patched_fraction": round(float((weights > 0.5).mean()), 6),
            "bbox": bbox,
        },
        "warnings": warnings,
    }
    common.report(target, report_data)
    return report_data


def _handle(args: argparse.Namespace) -> int:
    boxes = [tuple(b) for b in args.box] if args.box else None
    patch_image(
        args.original,
        args.edited,
        args.out,
        boxes=boxes,
        mask_path=args.mask,
        threshold=args.threshold,
        diff_blur=args.diff_blur,
        closing=args.closing,
        grow=args.grow,
        feather=args.feather,
        align=args.align,
        search=args.search,
        ring=args.ring,
        force=args.force,
    )
    print(args.out)
    return 0


def register(subparsers: Any) -> None:
    parser = subparsers.add_parser(
        "patch",
        help="copy only the changed or masked region of an edited still back into the original",
    )
    parser.add_argument("original", type=Path, metavar="ORIGINAL", help="approved original keyframe")
    parser.add_argument("edited", type=Path, metavar="EDITED", help="edited image from an image model")
    parser.add_argument("--out", required=True, type=Path, metavar="FILE", help="output image path")
    parser.add_argument(
        "--box",
        action="append",
        nargs=4,
        type=int,
        metavar=("X", "Y", "W", "H"),
        help="limit patching to this rectangle (repeatable)",
    )
    parser.add_argument("--mask", type=Path, metavar="PNG", help="grayscale mask for a hand-drawn patch region")
    parser.add_argument("--threshold", type=float, default=14.0, metavar="N", help="mean-RGB change threshold (default 14)")
    parser.add_argument("--diff-blur", type=float, default=2.0, metavar="PX", help="difference blur sigma before thresholding (default 2)")
    parser.add_argument("--closing", type=int, default=6, metavar="N", help="binary closing iterations (default 6)")
    parser.add_argument("--grow", type=int, default=10, metavar="PX", help="mask dilation iterations (default 10)")
    parser.add_argument("--feather", type=float, default=6.0, metavar="PX", help="Gaussian feather radius in pixels (default 6)")
    parser.add_argument(
        "--align",
        choices=("none", "shift", "affine"),
        default="shift",
        help="align edited image to original before blending (default shift)",
    )
    parser.add_argument("--search", type=int, default=14, metavar="PX", help="alignment search radius in pixels (default 14)")
    parser.add_argument("--ring", type=int, default=40, metavar="PX", help="reference ring width around region (default 40)")
    parser.add_argument("--force", action="store_true", help="replace an existing output file")
    parser.set_defaults(handler=_handle)
