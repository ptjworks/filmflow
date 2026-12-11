"""Shared helpers for preview commands (animatic and storyboard boards)."""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from ... import config, manifest
from ...config import Config, FilmflowError
from ...manifest import Shot

NEUTRAL_GREY = (128, 128, 128)
SYSTEM_FONTS = (
    Path("/System/Library/Fonts/PingFang.ttc"),
    Path("/System/Library/Fonts/Supplemental/Arial Unicode.ttf"),
    Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
    Path("/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc"),
    Path("/usr/share/fonts/google-noto-sans-cjk-ttc/NotoSansCJK-Regular.ttc"),
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    Path(r"C:\Windows\Fonts\msyh.ttc"),
    Path(r"C:\Windows\Fonts\arialuni.ttf"),
)


def load_project(root_arg: str | None) -> tuple[Config, dict[str, Shot]]:
    """Load filmflow.yaml and manifest.yaml and verify at least one shot exists."""
    root = config.find_root(root_arg)
    settings = config.load(root)
    shots = manifest.load(settings)
    if not shots:
        raise FilmflowError("Manifest contains no shots")
    return settings, shots


def project_inputs(settings: Config, font_path: Path | None) -> list[Path]:
    paths = [settings.root / "filmflow.yaml", *manifest.paths(settings.root)]
    if font_path is not None:
        paths.append(font_path)
    return paths


def load_font(font_path: Path | None, size: int) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    """Load a TrueType font from ``font_path`` or Pillow's built-in default font."""
    size = max(8, int(size))
    if font_path is not None:
        resolved = Path(font_path).expanduser()
        if not resolved.is_file():
            raise FilmflowError(f"Font file is missing: {resolved}")
        try:
            return ImageFont.truetype(str(resolved), size=size)
        except OSError as exc:
            raise FilmflowError(f"Cannot load font {resolved}: {exc}") from exc
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def missing_glyphs(text: str, font: ImageFont.ImageFont | ImageFont.FreeTypeFont) -> set[str]:
    missing = set()
    if isinstance(font, ImageFont.FreeTypeFont):
        # An unassigned Unicode noncharacter renders as the font's missing glyph.
        mask = font.getmask("\U0010ffff")
        replacement = mask.size, bytes(mask)
    else:
        replacement = None
    for char in set(text) - {"\n"}:
        try:
            mask = font.getmask(char)
        except UnicodeEncodeError:
            missing.add(char)
            continue
        if (mask.size, bytes(mask)) == replacement or (replacement is None and mask.size[0] == 0):
            missing.add(char)
    return missing


def choose_font(font_path: Path | None, text: str) -> Path | None:
    if font_path is not None:
        font_path = font_path.expanduser()
        load_font(font_path, 16)
        return font_path
    if not missing_glyphs(text, load_font(None, 16)):
        return None
    for candidate in SYSTEM_FONTS:
        if not candidate.is_absolute() or not candidate.is_file():
            continue
        try:
            font = load_font(candidate, 16)
        except FilmflowError:
            continue
        if not missing_glyphs(text, font):
            return candidate
    return None


def warn_missing_glyphs(missing: set[str], warnings: list[str]) -> None:
    if missing:
        chars = ", ".join(repr(char) for char in sorted(missing))
        warning = f"Font is missing glyphs for {chars}. Use --font FILE with a font that covers them."
        warnings.append(warning)
        print(f"Warning: {warning}", file=sys.stderr)


def resolve_keyframe(
    root: Path,
    shots: dict[str, Shot],
    shot: Shot,
) -> tuple[Path | None, str | None, str | None]:
    """Return ``(path, rel_label, warning)`` for a shot's planned first keyframe."""
    if shot.mode == "chain":
        upstream = shots[shot.after]
        while upstream.mode == "chain":
            upstream = shots[upstream.after]
        rel = upstream.last or upstream.first
        assert rel is not None
        path = root / rel
        if path.is_file():
            return path, rel, f"{shot.id}: chain shot uses planned keyframe from {upstream.id}"
        return None, rel, f"{shot.id}: missing keyframe {rel} (from {upstream.id})"

    assert shot.first is not None
    path = root / shot.first
    if path.is_file():
        return path, shot.first, None
    return None, shot.first, f"{shot.id}: missing keyframe {shot.first}"


def missing_card(
    size: tuple[int, int],
    title: str,
    subtitle: str,
    font_path: Path | None = None,
    *,
    missing: set[str] | None = None,
) -> Image.Image:
    """Create a neutral grey placeholder card for a missing keyframe."""
    width, height = size
    card = Image.new("RGB", (width, height), NEUTRAL_GREY)
    draw = ImageDraw.Draw(card)
    margin = max(2, min(width, height) // 24)
    draw.rectangle((margin, margin, width - margin - 1, height - margin - 1), outline=(96, 96, 96), width=max(1, height // 270))

    title_font = load_font(font_path, max(10, height // 14))
    sub_font = load_font(font_path, max(8, height // 26))
    show_subtitle = width >= 120 and height >= 60
    if missing is not None:
        missing.update(missing_glyphs(title, title_font))
        if show_subtitle:
            missing.update(missing_glyphs(subtitle, sub_font))
    tb = draw.textbbox((0, 0), title, font=title_font)
    sb = draw.textbbox((0, 0), subtitle, font=sub_font)
    tw, th = tb[2] - tb[0], tb[3] - tb[1]
    sw, sh = sb[2] - sb[0], sb[3] - sb[1]
    gap = max(4, height // 40)
    top = (height - (th + gap + sh)) // 2
    draw.text(((width - tw) // 2, top), title, font=title_font, fill=(240, 240, 240))
    if show_subtitle:
        draw.text(((width - sw) // 2, top + th + gap), subtitle, font=sub_font, fill=(215, 215, 215))
    return card
