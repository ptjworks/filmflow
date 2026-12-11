from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

from ..config import FilmflowError
from .probe import frame, probe

THUMB_SIZE = (240, 135)
MAX_TIMES = 24


def sample_times(info: dict, explicit: list[float] | None = None, hints=()) -> list[float]:
    duration = info["duration"]
    end = max(0, duration - 1 / info["fps"])
    if explicit is not None:
        if not 1 <= len(explicit) <= MAX_TIMES or any(not math.isfinite(t) or not 0 <= t < duration for t in explicit):
            raise FilmflowError(f"Provide 1–{MAX_TIMES} sample times within the video duration ({duration:g}s)")
        return [min(t, end) for t in explicit]
    count = min(8, max(2, round(duration * info["fps"])))
    endpoints = [i * end / (count - 1) for i in range(count)]
    return sorted({round(t, 6) for t in [*endpoints, *(min(end, t) for t in list(hints)[:8] if 0 <= t < duration)]})


def write_sheet(images: list[tuple[str, Image.Image]], output: Path) -> None:
    if not images:
        raise FilmflowError("No frames to put on the contact sheet")
    width, height = THUMB_SIZE
    cols = min(4, len(images))
    rows = math.ceil(len(images) / cols)
    canvas = Image.new("RGB", (cols * width, rows * (height + 24)), "#171b23")
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default()
    for index, (label, image) in enumerate(images):
        x, y = index % cols * width, index // cols * (height + 24)
        canvas.paste(ImageOps.pad(image, THUMB_SIZE, color="#171b23"), (x, y))
        draw.text((x + 8, y + height + 4), label, font=font, fill="white")
    output.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(output, format="JPEG", quality=88)


def make_sheet(path: Path, output: Path, explicit: list[float] | None = None) -> list[float]:
    times = sample_times(probe(path), explicit)
    write_sheet([(f"{t:.2f} s", frame(path, seconds=t, width=320)) for t in times], output)
    return times
