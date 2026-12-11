"""Paint out small unwanted marks in a still image from their surroundings."""
from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import numpy as np

from ...config import FilmflowError
from .. import common
from ._util import IMAGE_SUFFIXES, boxes_mask, load_mask, load_rgb, ndimage, nonneg_float, nonneg_int, save_rgb

SMOOTH_SCALES = (1, 2, 3, 5, 8, 12, 20, 32, 48, 64)


def _fill_smooth(image: np.ndarray, selection: np.ndarray, ndi: Any) -> np.ndarray:
    h, w = selection.shape
    ys, xs = np.nonzero(selection)
    pad = 48
    y0, y1 = max(0, int(ys.min()) - pad), min(h, int(ys.max()) + 1 + pad)
    x0, x1 = max(0, int(xs.min()) - pad), min(w, int(xs.max()) + 1 + pad)

    reg = image[y0:y1, x0:x1].astype(np.float32)
    sel = selection[y0:y1, x0:x1]
    valid = (~sel).astype(np.float32)
    out = reg.copy()
    todo = sel.copy()

    for sigma in SMOOTH_SCALES:
        if not todo.any():
            break
        den = ndi.gaussian_filter(valid, sigma)
        ok = todo & (den > 0.2)
        if ok.any():
            for channel in range(3):
                num = ndi.gaussian_filter(reg[..., channel] * valid, sigma)
                out[..., channel][ok] = num[ok] / den[ok]
            todo &= ~ok

    if todo.any():
        # For marks larger than the largest Gaussian kernel, fill remaining pixels from nearest valid pixels.
        _, indices = ndi.distance_transform_edt(sel, return_indices=True)
        out[todo] = reg[indices[0][todo], indices[1][todo]]

    result = image.copy()
    filled_u8 = np.clip(out + 0.5, 0, 255).astype(np.uint8)
    result[y0:y1, x0:x1][sel] = filled_u8[sel]
    return result


def _fill_rows(
    image: np.ndarray,
    selection: np.ndarray,
    ndi: Any,
    *,
    noise: float,
    smooth_width: int,
) -> tuple[np.ndarray, int]:
    h, w = selection.shape
    reg = image.astype(np.float32)
    rng = np.random.default_rng(1)
    unfilled_columns = 0

    for x in range(w):
        col = selection[:, x]
        if not col.any():
            continue
        y = 0
        while y < h:
            if not col[y]:
                y += 1
                continue
            start = y
            while y < h and col[y]:
                y += 1
            end = y
            top = reg[start - 1, x] if start > 0 else (reg[end, x] if end < h else None)
            bot = reg[end, x] if end < h else top
            if top is None:
                unfilled_columns += 1
                continue
            span = end - start + 1
            for row in range(start, end):
                t = (row - start + 1) / span
                value = top * (1.0 - t) + bot * t
                if noise > 0:
                    value = value + rng.normal(0.0, noise, 3)
                reg[row, x] = value

    if smooth_width > 1:
        smoothed = np.stack([ndi.uniform_filter1d(reg[..., c], smooth_width, axis=1) for c in range(3)], axis=-1)
        reg[selection] = smoothed[selection]

    result = image.copy()
    result[selection] = np.clip(reg[selection] + 0.5, 0, 255).astype(np.uint8)
    return result, unfilled_columns


def fill_image(
    source: Path,
    out: Path,
    *,
    mask_path: Path | None = None,
    boxes: list[tuple[int, int, int, int]] | None = None,
    mode: str = "smooth",
    grow: int = 0,
    noise: float = 0.0,
    smooth_width: int = 3,
    force: bool = False,
) -> dict[str, Any]:
    """Fill masked or boxed pixels from their surroundings."""
    if mask_path is None and not boxes:
        raise FilmflowError("Pass --mask or at least one --box to select pixels to fill")
    if mode not in ("smooth", "rows"):
        raise FilmflowError("--mode must be smooth or rows")
    nonneg_int(grow, "--grow")
    nonneg_float(noise, "--noise")
    nonneg_int(smooth_width, "--smooth-width")

    inputs = [source] + ([mask_path] if mask_path is not None else [])
    target = common.output(out, inputs, IMAGE_SUFFIXES, force=force, sidecar=True)
    ndi = ndimage()

    image, alpha = load_rgb(source)
    h, w = image.shape[:2]
    box_mask = boxes_mask((h, w), boxes) if boxes else None
    if mask_path is not None:
        selection = load_mask(mask_path, (w, h)) > 0.0
        if box_mask is not None:
            selection &= box_mask
    else:
        assert box_mask is not None
        selection = box_mask.copy()

    if grow > 0 and selection.any():
        if mode == "rows":
            structure = np.ones((2 * grow + 1, 1), dtype=bool)
            selection = ndi.binary_dilation(selection, structure=structure)
        else:
            selection = ndi.binary_dilation(selection, iterations=grow)

    if selection.all():
        raise FilmflowError("Selection covers the entire image; no surrounding pixels to fill from")

    warnings: list[str] = []
    if not selection.any():
        result = image.copy()
        warnings.append("No pixels selected to fill; output matches input")
    elif mode == "smooth":
        result = _fill_smooth(image, selection, ndi)
    else:
        result, unfilled_cols = _fill_rows(image, selection, ndi, noise=noise, smooth_width=smooth_width)
        if unfilled_cols:
            warnings.append(f"{unfilled_cols} column(s) were completely masked and could not be interpolated vertically")

    save_rgb(result, target, alpha)
    ys, xs = np.nonzero(selection)
    bbox = [int(xs.min()), int(ys.min()), int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)] if xs.size else None
    report_data = {
        "command": "still fill",
        "inputs": {
            "image": str(source),
            "mask": str(mask_path) if mask_path is not None else None,
        },
        "parameters": {
            "boxes": [list(b) for b in boxes] if boxes else [],
            "mode": mode,
            "grow": grow,
            "noise": noise,
            "smooth_width": smooth_width,
        },
        "measurements": {
            "size": [w, h],
            "filled_pixels": int(selection.sum()),
            "filled_fraction": round(float(selection.mean()), 6),
            "bbox": bbox,
        },
        "warnings": warnings,
    }
    common.report(target, report_data)
    return report_data


def _handle(args: argparse.Namespace) -> int:
    boxes = [tuple(b) for b in args.box] if args.box else None
    fill_image(
        args.image,
        args.out,
        mask_path=args.mask,
        boxes=boxes,
        mode=args.mode,
        grow=args.grow,
        noise=args.noise,
        smooth_width=args.smooth_width,
        force=args.force,
    )
    print(args.out)
    return 0


def register(subparsers: Any) -> None:
    parser = subparsers.add_parser(
        "fill",
        help="paint out small unwanted marks from surrounding pixels",
    )
    parser.add_argument("image", type=Path, metavar="IMAGE", help="input still image")
    parser.add_argument("--out", required=True, type=Path, metavar="FILE", help="output image path")
    parser.add_argument("--mask", type=Path, metavar="PNG", help="grayscale mask of pixels to fill (non-zero)")
    parser.add_argument(
        "--box",
        action="append",
        nargs=4,
        type=int,
        metavar=("X", "Y", "W", "H"),
        help="rectangle to fill, or limit --mask to (repeatable)",
    )
    parser.add_argument(
        "--mode",
        choices=("smooth", "rows"),
        default="smooth",
        help="fill from neighbours (smooth) or interpolate vertically per column (rows)",
    )
    parser.add_argument("--grow", type=int, default=0, metavar="PX", help="expand selection by N pixels (default 0)")
    parser.add_argument("--noise", type=float, default=0.0, metavar="N", help="optional grain sigma in rows mode (default 0)")
    parser.add_argument(
        "--smooth-width",
        type=int,
        default=3,
        metavar="PX",
        help="horizontal smoothing kernel width in rows mode; 0 or 1 disables (default 3)",
    )
    parser.add_argument("--force", action="store_true", help="replace an existing output file")
    parser.set_defaults(handler=_handle)
