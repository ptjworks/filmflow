"""Draw deterministic per-shot storyboard PNG boards with Pillow."""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageOps

from ...config import FilmflowError
from ...manifest import Shot, ratio_value
from .. import common
from ._util import (choose_font, load_font, load_project, missing_card, missing_glyphs,
                    project_inputs, resolve_keyframe, warn_missing_glyphs)

DEFAULT_WIDTH = 1600
DEFAULT_HEIGHT = 900
DEFAULT_PROMPT_LINES = 12

BG = "#12161d"
HEADER_BG = "#171c25"
PANEL_BG = "#1a202b"
FRAME_BG = "#0d1016"
BORDER = "#2d3646"
ACCENT = "#e6a756"
TEXT = "#f2f4f8"
MUTED = "#9aa4b4"


def _wrap_text(
    text: str,
    font: Any,
    max_width: int,
    draw: ImageDraw.ImageDraw,
    max_lines: int,
) -> list[str]:
    """Wrap text deterministically into at most ``max_lines`` lines fitting ``max_width``."""
    if max_lines <= 0:
        return []
    lines: list[str] = []
    paragraphs = text.splitlines() or [""]
    truncated = False

    for para_index, raw in enumerate(paragraphs):
        stripped = raw.strip()
        if not stripped:
            if lines and lines[-1] != "" and len(lines) < max_lines:
                lines.append("")
            continue
        tokens = re.findall(r"[A-Za-z0-9_'-]+|\s+|.", stripped)
        current = ""
        for tok in tokens:
            candidate = current + tok
            if not current or draw.textlength(candidate, font=font) <= max_width:
                current = candidate
            else:
                lines.append(current.rstrip())
                current = tok.lstrip()
                if len(lines) >= max_lines:
                    truncated = True
                    break
        if truncated:
            break
        if current.strip():
            lines.append(current.rstrip())
            if len(lines) >= max_lines:
                if para_index < len(paragraphs) - 1 and any(p.strip() for p in paragraphs[para_index + 1:]):
                    truncated = True
                break

    if truncated and lines:
        last = lines[-1]
        ellipsis = "..."
        while last and draw.textlength(last + ellipsis, font=font) > max_width:
            last = last[:-1].rstrip()
        lines[-1] = (last + ellipsis) if last else ellipsis
    return lines[:max_lines]


def _paste_frame(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    image: Image.Image,
    badge: str,
    badge_font: Any,
) -> None:
    x0, y0, x1, y1 = box
    bw, bh = x1 - x0, y1 - y0
    draw.rectangle(box, fill=FRAME_BG, outline=BORDER, width=2)
    inner_w, inner_h = max(1, bw - 4), max(1, bh - 4)
    fitted = ImageOps.contain(image, (inner_w, inner_h), method=Image.Resampling.LANCZOS)
    px = x0 + 2 + (inner_w - fitted.width) // 2
    py = y0 + 2 + (inner_h - fitted.height) // 2
    canvas.paste(fitted, (px, py))

    tb = draw.textbbox((0, 0), badge, font=badge_font)
    tw, th = tb[2] - tb[0], tb[3] - tb[1]
    pad_x, pad_y = 8, 4
    draw.rectangle((x0 + 2, y0 + 2, x0 + 2 + tw + pad_x * 2, y0 + 2 + th + pad_y * 2), fill="#12161d")
    draw.text((x0 + 2 + pad_x - tb[0], y0 + 2 + pad_y - tb[1]), badge, font=badge_font, fill=ACCENT)


def _load_or_card(
    path: Path | None,
    fallback_size: tuple[int, int],
    title: str,
    subtitle: str,
    font_path: Path | None,
    warnings: list[str],
    shot_id: str,
    missing: set[str],
) -> tuple[Image.Image, bool]:
    if path is not None:
        try:
            with Image.open(path) as opened:
                return opened.convert("RGB"), False
        except (OSError, ValueError, Image.DecompressionBombError) as exc:
            warn = f"{shot_id}: cannot read image {path.name} ({exc}); using grey card"
            warnings.append(warn)
            print(f"Warning: {warn}", file=sys.stderr)
    return missing_card(fallback_size, title, subtitle, font_path, missing=missing), True


def _render_board(
    project_name: str,
    shot: Shot,
    first_img: Image.Image,
    first_badge: str,
    last_img: Image.Image | None,
    prompt_text: str,
    *,
    size: tuple[int, int],
    prompt_lines: int,
    font_path: Path | None,
    missing: set[str],
) -> Image.Image:
    w, h = size
    scale = min(w / DEFAULT_WIDTH, h / DEFAULT_HEIGHT)
    canvas = Image.new("RGB", (w, h), BG)
    draw = ImageDraw.Draw(canvas)

    f_id = load_font(font_path, max(12, round(32 * scale)))
    f_title = load_font(font_path, max(11, round(24 * scale)))
    f_sec = load_font(font_path, max(9, round(15 * scale)))
    f_body = load_font(font_path, max(9, round(17 * scale)))
    f_badge = load_font(font_path, max(8, round(14 * scale)))

    def draw_text(xy: tuple[int, int], text: str, font: Any, fill: str) -> None:
        missing.update(missing_glyphs(text, font))
        draw.text(xy, text, font=font, fill=fill)

    # Header bar.
    header_h = max(36, round(h * 0.10))
    pad = max(8, round(24 * scale))
    draw.rectangle((0, 0, w, header_h), fill=HEADER_BG)
    draw.line((0, header_h, w, header_h), fill=BORDER, width=2)

    id_box = draw.textbbox((0, 0), shot.id, font=f_id)
    id_w, id_h = id_box[2] - id_box[0], id_box[3] - id_box[1]
    draw_text((pad, (header_h - id_h) // 2 - id_box[1]), shot.id, f_id, ACCENT)

    if shot.title and shot.title != shot.id:
        t_box = draw.textbbox((0, 0), shot.title, font=f_title)
        t_h = t_box[3] - t_box[1]
        draw_text((pad + id_w + pad, (header_h - t_h) // 2 - t_box[1]), shot.title, f_title, TEXT)

    summary = f"{project_name}  |  {shot.mode}  |  gen {shot.gen_seconds:g}s / edit {shot.edit_seconds:g}s"
    s_box = draw.textbbox((0, 0), summary, font=f_sec)
    s_w, s_h = s_box[2] - s_box[0], s_box[3] - s_box[1]
    draw_text((w - pad - s_w, (header_h - s_h) // 2 - s_box[1]), summary, f_sec, MUTED)

    # Main content area: left visual frames, right metadata + prompt card.
    top = header_h + pad
    bottom = h - pad
    avail_h = max(20, bottom - top)
    gap = max(8, round(20 * scale))
    left_w = round((w - 2 * pad - gap) * 0.58)
    left_x0, left_x1 = pad, pad + left_w
    right_x0, right_x1 = left_x1 + gap, w - pad

    missing.update(missing_glyphs(first_badge, f_badge))
    if last_img is not None:
        missing.update(missing_glyphs("LAST", f_badge))
        if ratio_value(shot.ratio) < 1.0:
            half_w = (left_w - gap) // 2
            _paste_frame(canvas, draw, (left_x0, top, left_x0 + half_w, bottom), first_img, first_badge, f_badge)
            _paste_frame(canvas, draw, (left_x0 + half_w + gap, top, left_x1, bottom), last_img, "LAST", f_badge)
        else:
            half_h = (avail_h - gap) // 2
            _paste_frame(canvas, draw, (left_x0, top, left_x1, top + half_h), first_img, first_badge, f_badge)
            _paste_frame(canvas, draw, (left_x0, top + half_h + gap, left_x1, bottom), last_img, "LAST", f_badge)
    else:
        _paste_frame(canvas, draw, (left_x0, top, left_x1, bottom), first_img, first_badge, f_badge)

    # Right info card.
    draw.rectangle((right_x0, top, right_x1, bottom), fill=PANEL_BG, outline=BORDER, width=2)
    inner_pad = max(8, round(20 * scale))
    tx = right_x0 + inner_pad
    ty = top + inner_pad
    text_w = max(40, (right_x1 - right_x0) - 2 * inner_pad)
    line_step = max(12, round(24 * scale))
    sec_step = max(14, round(22 * scale))
    sec_gap = max(8, round(16 * scale))

    def draw_heading(label: str) -> None:
        nonlocal ty
        if ty + sec_step > bottom - inner_pad:
            return
        draw_text((tx, ty), label, f_sec, ACCENT)
        ty += sec_step

    def draw_lines(rows: list[str], color: str = TEXT) -> None:
        nonlocal ty
        for row in rows:
            if ty + line_step > bottom - inner_pad:
                break
            if row:
                draw_text((tx, ty), row, f_body, color)
            ty += line_step

    draw_heading("SHOT")
    mode_detail = f"{shot.mode} (after {shot.after})" if shot.mode == "chain" else shot.mode
    checks_text = ", ".join(shot.checks) if shot.checks else "none"
    meta_rows = [
        f"Title: {shot.title}",
        f"Mode: {mode_detail}",
        f"Timing: gen {shot.gen_seconds:g}s  |  edit {shot.edit_seconds:g}s",
        f"Format: {shot.ratio}  |  Provider: {shot.provider}  |  Audio: {'yes' if shot.audio else 'no'}",
        f"Checks: {checks_text}",
    ]
    for item in meta_rows:
        draw_lines(_wrap_text(item, f_body, text_w, draw, 2))
    ty += sec_gap

    draw_heading("NOTE")
    note_text = shot.note.strip() if shot.note and shot.note.strip() else "-"
    draw_lines(_wrap_text(note_text, f_body, text_w, draw, 4), color=TEXT if note_text != "-" else MUTED)
    ty += sec_gap

    draw_heading("VIDEO PROMPT")
    remaining_lines = max(0, (bottom - inner_pad - ty) // line_step)
    shown_lines = min(prompt_lines, remaining_lines)
    if shown_lines > 0:
        draw_lines(_wrap_text(prompt_text, f_body, text_w, draw, shown_lines))

    return canvas


def build_boards(
    out_dir: Path,
    *,
    root: str | None = None,
    ids: list[str] | None = None,
    width: int = DEFAULT_WIDTH,
    height: int = DEFAULT_HEIGHT,
    prompt_lines: int = DEFAULT_PROMPT_LINES,
    font_path: Path | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Render one deterministic PNG storyboard board per selected shot."""
    if width < 320 or height < 180:
        raise FilmflowError("--width must be >= 320 and --height must be >= 180")
    if prompt_lines < 1:
        raise FilmflowError("--prompt-lines must be >= 1")
    target_dir = Path(out_dir).expanduser()
    resolved_dir = target_dir.resolve()
    if resolved_dir.name == "":
        raise FilmflowError(f"{target_dir}: --out must name a directory path")
    if target_dir.exists() and not target_dir.is_dir():
        raise FilmflowError(f"{target_dir} exists and is not a directory")
    if not force and target_dir.is_dir() and next(target_dir.iterdir(), None) is not None:
        raise FilmflowError(f"{target_dir} is not empty; pass --force to render into it")

    settings, shots_map = load_project(root)
    if ids:
        selected: list[Shot] = []
        for sid in dict.fromkeys(ids):
            if sid not in shots_map:
                raise FilmflowError(f"Unknown shot ID: {sid}")
            selected.append(shots_map[sid])
    else:
        selected = list(shots_map.values())

    sources = {shot.id: resolve_keyframe(settings.root, shots_map, shot) for shot in selected}
    prompts = {}
    text = [settings.project]
    for shot in selected:
        _, rel_first, _ = sources[shot.id]
        prompt_file = settings.root / shot.prompt
        try:
            prompt_text = prompt_file.read_text(encoding="utf-8").strip() or "(empty prompt)"
            prompt_warning = None
        except (OSError, UnicodeError) as exc:
            prompt_text = f"(missing prompt: {shot.prompt})"
            prompt_warning = f"{shot.id}: cannot read prompt {shot.prompt} ({exc})"
        prompts[shot.id] = prompt_text, prompt_warning
        text.extend([shot.id, shot.title, shot.note, prompt_text, rel_first or "", shot.last or ""])
    font_path = choose_font(font_path, "\n".join(text))

    # Collect inputs and validate every board output path up front.
    input_paths = project_inputs(settings, font_path)
    for shot in selected:
        first_path, _, _ = sources[shot.id]
        if first_path is not None:
            input_paths.append(first_path)
        if shot.last is not None and (settings.root / shot.last).is_file():
            input_paths.append(settings.root / shot.last)
        prompt_file = settings.root / shot.prompt
        if prompt_file.is_file():
            input_paths.append(prompt_file)

    report_base = target_dir if target_dir.name else resolved_dir
    common.check_output(common.report_path(report_base), input_paths, force)
    board_paths = [
        common.output(target_dir / f"{shot.id}.png", input_paths, (".png",), force=force)
        for shot in selected
    ]

    warnings: list[str] = []
    missing: set[str] = set()
    board_records: list[dict[str, Any]] = []
    card_size = (max(160, width // 2), max(90, height // 2))

    for shot, board_path in zip(selected, board_paths):
        first_path, rel_first, first_warn = sources[shot.id]
        if first_warn is not None:
            warnings.append(first_warn)
            print(f"Warning: {first_warn}", file=sys.stderr)
        first_img, first_missing = _load_or_card(
            first_path,
            card_size,
            shot.id,
            f"missing: {rel_first}",
            font_path,
            warnings,
            shot.id,
            missing,
        )
        first_badge = f"CHAIN <- {shot.after}" if shot.mode == "chain" else "FIRST"

        last_img: Image.Image | None = None
        last_missing = False
        if shot.mode == "first_last":
            assert shot.last is not None
            last_path = settings.root / shot.last
            if not last_path.is_file():
                warn = f"{shot.id}: missing last keyframe {shot.last}"
                warnings.append(warn)
                print(f"Warning: {warn}", file=sys.stderr)
                last_path = None
            last_img, last_missing = _load_or_card(
                last_path,
                card_size,
                f"{shot.id} (last)",
                f"missing: {shot.last}",
                font_path,
                warnings,
                shot.id,
                missing,
            )

        prompt_text, prompt_warning = prompts[shot.id]
        if prompt_warning is not None:
            warnings.append(prompt_warning)
            print(f"Warning: {prompt_warning}", file=sys.stderr)

        board = _render_board(
            settings.project,
            shot,
            first_img,
            first_badge,
            last_img,
            prompt_text,
            size=(width, height),
            prompt_lines=prompt_lines,
            font_path=font_path,
            missing=missing,
        )
        board.save(board_path, format="PNG")
        board_records.append({
            "id": shot.id,
            "path": str(board_path),
            "mode": shot.mode,
            "first_missing": first_missing,
            "last_missing": last_missing,
            "prompt_missing": prompt_warning is not None,
        })

    warn_missing_glyphs(missing, warnings)

    report_data = {
        "command": "boards",
        "inputs": {
            "project_root": str(settings.root),
            "project": settings.project,
            "ids": [shot.id for shot in selected],
        },
        "parameters": {
            "size": [width, height],
            "prompt_lines": prompt_lines,
            "font": str(font_path) if font_path is not None else None,
        },
        "measurements": {
            "board_count": len(board_records),
            "boards": board_records,
        },
        "warnings": warnings,
    }
    common.report(report_base, report_data)
    return report_data


def _handle(args: argparse.Namespace) -> int:
    build_boards(
        args.out,
        root=getattr(args, "root", None),
        ids=args.ids or None,
        width=args.width,
        height=args.height,
        prompt_lines=args.prompt_lines,
        font_path=args.font,
        force=args.force,
    )
    print(Path(args.out).expanduser())
    return 0


def register(cmds: Any) -> None:
    parser = cmds.add_parser(
        "boards",
        help="draw one deterministic PNG storyboard board per shot with Pillow",
    )
    parser.add_argument("--out", required=True, type=Path, metavar="DIR", help="output directory for board PNGs")
    parser.add_argument("--root", metavar="DIR", default=argparse.SUPPRESS, help="project root containing filmflow.yaml")
    parser.add_argument("ids", nargs="*", metavar="ID", help="optional shot IDs to render (default: all shots)")
    parser.add_argument("--width", type=int, default=DEFAULT_WIDTH, metavar="PX", help="board width in pixels (default 1600)")
    parser.add_argument("--height", type=int, default=DEFAULT_HEIGHT, metavar="PX", help="board height in pixels (default 900)")
    parser.add_argument(
        "--prompt-lines",
        type=int,
        default=DEFAULT_PROMPT_LINES,
        metavar="N",
        help="maximum wrapped lines of the video prompt (default 12)",
    )
    parser.add_argument("--font", type=Path, metavar="FILE", help="optional TrueType font path")
    parser.add_argument("--force", action="store_true", help="replace existing board PNGs in DIR")
    parser.set_defaults(handler=_handle)
