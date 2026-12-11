"""Shared image I/O and validation helpers for still-image post commands."""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageOps

from ...config import FilmflowError
from .. import common

IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp")


def ndimage() -> Any:
    return common.need("scipy.ndimage")


def oriented(image: Image.Image, path: Path) -> Image.Image:
    # Pillow exposes 16-bit RGB PNGs as RGB even though the decoder downconverts them.
    deep_png = image.format == "PNG" and any(";16" in tile[3] for tile in image.tile)
    deep_tiff = image.format == "TIFF" and max(image.tag_v2.get(258, (8,))) > 8
    if image.mode.startswith("I") or image.mode == "F" or deep_png or deep_tiff:
        raise FilmflowError(f"{path}: still images must have at most 8 bits per channel")
    return ImageOps.exif_transpose(image)


def load_rgb(path: Path) -> tuple[np.ndarray, Image.Image | None]:
    """Read oriented RGB pixels and the original alpha channel, if present."""
    source = Path(path).expanduser()
    if not source.is_file():
        raise FilmflowError(f"Image file is missing: {source}")
    try:
        with Image.open(source) as image:
            image = oriented(image, source)
            alpha = (image.convert("RGBA").getchannel("A")
                     if "A" in image.getbands() or "transparency" in image.info else None)
            return np.asarray(image.convert("RGB"), dtype=np.uint8), alpha
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise FilmflowError(f"Cannot read image {source}: {exc}") from exc


def load_mask(path: Path, size: tuple[int, int]) -> np.ndarray:
    """Read a grayscale mask at ``size`` (width, height) as float32 in [0, 1]."""
    source = Path(path).expanduser()
    if not source.is_file():
        raise FilmflowError(f"Mask file is missing: {source}")
    try:
        with Image.open(source) as image:
            image = oriented(image, source)
            if image.size != size:
                raise FilmflowError(
                    f"Mask {source} is {image.size[0]}x{image.size[1]}; expected {size[0]}x{size[1]}"
                )
            return np.asarray(image.convert("L"), dtype=np.float32) / 255.0
    except FilmflowError:
        raise
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise FilmflowError(f"Cannot read mask {source}: {exc}") from exc


def boxes_mask(shape: tuple[int, int], boxes: list[tuple[int, int, int, int]]) -> np.ndarray:
    """Build a boolean mask for validated (x, y, width, height) boxes."""
    height, width = shape
    mask = np.zeros((height, width), dtype=bool)
    for x, y, w, h in boxes:
        if w <= 0 or h <= 0 or x < 0 or y < 0 or x + w > width or y + h > height:
            raise FilmflowError(f"Box ({x}, {y}, {w}, {h}) must have positive size and fit inside {width}x{height}")
        mask[y:y + h, x:x + w] = True
    return mask


def nonneg_float(value: float, name: str) -> float:
    if not math.isfinite(value) or value < 0:
        raise FilmflowError(f"{name} must be a finite number >= 0")
    return float(value)


def nonneg_int(value: int, name: str) -> int:
    if value < 0:
        raise FilmflowError(f"{name} must be an integer >= 0")
    return int(value)


def save_rgb(array: np.ndarray, path: Path, alpha: Image.Image | None) -> None:
    image = Image.fromarray(np.asarray(array, dtype=np.uint8))
    if alpha is not None:
        image.putalpha(alpha)
    image.save(path)
