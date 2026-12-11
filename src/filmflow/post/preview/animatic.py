"""Build a keyframe animatic with explicit BT.709 color tags at 24 fps."""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from PIL import Image, ImageDraw

from ...config import FilmflowError
from ...manifest import ratio_value
from ...media.probe import BT709_FRAMES, ENCODE_COLOR, ffmpeg, probe, video_input
from .. import common
from ._util import (choose_font, load_font, load_project, missing_card, missing_glyphs,
                    project_inputs, resolve_keyframe, warn_missing_glyphs)

VIDEO_SUFFIXES = (".mp4", ".mov")
DEFAULT_FPS = 24
DEFAULT_HEIGHT = 1080
SAMPLE_RATE = 48000


def _cover_crop(image: Image.Image, target_ratio: float) -> Image.Image:
    """Center-crop ``image`` to ``target_ratio`` while keeping full source resolution."""
    w, h = image.size
    if w / h > target_ratio:
        nw = max(1, round(h * target_ratio))
        x0 = (w - nw) // 2
        return image.crop((x0, 0, x0 + nw, h))
    nh = max(1, round(w / target_ratio))
    y0 = (h - nh) // 2
    return image.crop((0, y0, w, y0 + nh))


def _label_image(size: tuple[int, int], text: str, font_path: Path | None, missing: set[str]) -> Image.Image:
    """Render a small semi-transparent top-left shot-id badge on an RGBA overlay."""
    w, h = size
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    font = load_font(font_path, max(10, round(h * 0.026)))
    missing.update(missing_glyphs(text, font))
    margin = max(4, round(h * 0.02))
    pad_x = max(4, round(h * 0.012))
    pad_y = max(2, round(h * 0.007))
    box = draw.textbbox((0, 0), text, font=font)
    tw, th = box[2] - box[0], box[3] - box[1]
    rect = (margin, margin, margin + tw + pad_x * 2, margin + th + pad_y * 2)
    draw.rounded_rectangle(rect, radius=max(2, round(h * 0.006)), fill=(12, 16, 22, 185))
    draw.text((margin + pad_x - box[0], margin + pad_y - box[1]), text, font=font, fill=(245, 247, 250, 235))
    return overlay


def _verify_audio_file(path: Path) -> Path:
    resolved = Path(path).expanduser()
    if not resolved.is_file():
        raise FilmflowError(f"Audio file is missing: {resolved}")
    try:
        result = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "a:0",
                "-show_entries",
                "stream=codec_type",
                "-of",
                "json",
                "-protocol_whitelist",
                "file,pipe",
                str(resolved.resolve()),
            ],
            capture_output=True,
            check=True,
            timeout=60,
        )
    except FileNotFoundError as exc:
        raise FilmflowError("ffprobe is required on PATH") from exc
    except subprocess.CalledProcessError as exc:
        detail = exc.stderr.decode(errors="replace").strip().splitlines()
        raise FilmflowError("Cannot inspect audio file: " + (" ".join(detail[-2:]) if detail else str(resolved))) from exc
    streams = json.loads(result.stdout).get("streams", [])
    if not streams:
        raise FilmflowError(f"No audio stream found in {resolved}")
    return resolved


def _encode_segment(
    still_path: Path,
    segment_path: Path,
    size: tuple[int, int],
    count: int,
    fps: int,
    *,
    move: str,
    push_scale: float,
    label_path: Path | None,
) -> None:
    w, h = size
    if move == "none":
        vf = f"scale={w}:{h}:out_color_matrix=bt709:out_range=tv,setsar=1,format=yuv420p,{BT709_FRAMES}"
        ffmpeg(
            "-loop",
            "1",
            "-framerate",
            str(fps),
            *video_input(still_path),
            "-map",
            "0:V:0",
            "-vf",
            vf,
            "-frames:v",
            str(count),
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-threads",
            "2",
            *ENCODE_COLOR,
            "-video_track_timescale",
            str(fps * 1000),
            str(segment_path),
            timeout=300,
        )
        return

    zoom_max = 1.0 / push_scale
    scale_factor = 4 if w <= 640 else 2
    denom = max(1, count - 1)
    zoom_expr = f"1+({zoom_max - 1.0:.6f})*(1-cos(PI*on/{denom}))/2"
    zoom_chain = (
        f"scale={w * scale_factor}:{h * scale_factor}:flags=bicubic,"
        f"zoompan=z='{zoom_expr}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={count}:s={w}x{h}:fps={fps}"
    )
    color_tail = f"scale=out_color_matrix=bt709:out_range=tv,setsar=1,format=yuv420p,{BT709_FRAMES}"

    if label_path is not None:
        graph = f"[0:v]{zoom_chain}[vid];[vid][1:v]overlay=0:0,{color_tail}[out]"
        ffmpeg(
            *video_input(still_path),
            *video_input(label_path),
            "-filter_complex",
            graph,
            "-map",
            "[out]",
            "-frames:v",
            str(count),
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-threads",
            "2",
            *ENCODE_COLOR,
            "-video_track_timescale",
            str(fps * 1000),
            str(segment_path),
            timeout=300,
        )
    else:
        ffmpeg(
            *video_input(still_path),
            "-map",
            "0:V:0",
            "-vf",
            f"{zoom_chain},{color_tail}",
            "-frames:v",
            str(count),
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-threads",
            "2",
            *ENCODE_COLOR,
            "-video_track_timescale",
            str(fps * 1000),
            str(segment_path),
            timeout=300,
        )


def build_animatic(
    out: Path,
    *,
    root: str | None = None,
    move: str = "none",
    push_scale: float = 0.92,
    audio: Path | None = None,
    labels: bool = False,
    fps: int = DEFAULT_FPS,
    height: int = DEFAULT_HEIGHT,
    font_path: Path | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Render an animatic video from a filmflow project's keyframes."""
    if move not in ("none", "push"):
        raise FilmflowError("--move must be none or push")
    if not math.isfinite(push_scale) or not 0.5 < push_scale < 1.0:
        raise FilmflowError("--push-scale must be strictly between 0.5 and 1.0")
    if fps < 1:
        raise FilmflowError("--fps must be an integer >= 1")
    if height < 16 or height % 2 != 0:
        raise FilmflowError("--height must be an even integer >= 16")
    audio_path = _verify_audio_file(audio) if audio is not None else None
    settings, shots_map = load_project(root)
    shots = list(shots_map.values())
    label_text = {shot.id: f"{shot.id}  {shot.edit_seconds:g}s" for shot in shots} if labels else {}
    font_path = choose_font(font_path, "\n".join(label_text.values()))

    ratio = ratio_value(shots[0].ratio)
    width = min(3840, max(2, round(height * ratio / 2) * 2))
    size = (width, height)

    resolved_sources: list[tuple[Path | None, str | None, str | None]] = [
        resolve_keyframe(settings.root, shots_map, shot) for shot in shots
    ]
    input_paths = project_inputs(settings, font_path)
    input_paths.extend(path for path, _, _ in resolved_sources if path is not None)
    if audio_path is not None:
        input_paths.append(audio_path)

    target = common.output(out, input_paths, VIDEO_SUFFIXES, force=force, sidecar=True)

    warnings: list[str] = []
    missing: set[str] = set()
    shot_records: list[dict[str, Any]] = []
    timeline = 0.0
    rendered = 0
    frame_counts = []
    for shot in shots:
        timeline += shot.edit_seconds
        end = round(timeline * fps)
        count = end - rendered
        if count == 0:
            raise FilmflowError(f"{shot.id} rounds to zero frames at {fps} fps")
        frame_counts.append(count)
        rendered = end

    with TemporaryDirectory(prefix="filmflow-animatic-") as temp_dir:
        scratch = Path(temp_dir)
        concat_lines: list[str] = []

        for index, (shot, (kf_path, rel_label, kf_warning), count) in enumerate(
            zip(shots, resolved_sources, frame_counts)
        ):
            if kf_warning is not None:
                warnings.append(kf_warning)
                print(f"Warning: {kf_warning}", file=sys.stderr)

            is_missing = kf_path is None
            still_img: Image.Image | None = None
            if kf_path is not None:
                try:
                    with Image.open(kf_path) as opened:
                        still_img = _cover_crop(opened.convert("RGB"), width / height)
                except (OSError, ValueError, Image.DecompressionBombError) as exc:
                    warn = f"{shot.id}: cannot read keyframe {rel_label} ({exc}); using grey card"
                    warnings.append(warn)
                    print(f"Warning: {warn}", file=sys.stderr)
                    is_missing = True

            if is_missing or still_img is None:
                still_img = missing_card(size, shot.id, "missing keyframe", font_path)
                shot_move = "none"
            else:
                shot_move = move
                if shot_move == "none" and still_img.size != size:
                    still_img = still_img.resize(size, Image.Resampling.LANCZOS)

            label_path: Path | None = None
            if labels:
                badge = _label_image(size, label_text[shot.id], font_path, missing)
                if shot_move == "none":
                    still_img = Image.alpha_composite(still_img.convert("RGBA"), badge).convert("RGB")
                else:
                    label_path = scratch / f"label-{index:05d}.png"
                    badge.save(label_path, format="PNG")

            still_path = scratch / f"still-{index:05d}.png"
            still_img.save(still_path, format="PNG")

            seg_path = scratch / f"seg-{index:05d}.mov"
            _encode_segment(
                still_path,
                seg_path,
                size,
                count,
                fps,
                move=shot_move,
                push_scale=push_scale,
                label_path=label_path,
            )
            concat_lines.append(f"file '{seg_path.name}'\nduration {count / fps:.9f}\n")
            shot_records.append({
                "id": shot.id,
                "edit_seconds": shot.edit_seconds,
                "frames": count,
                "source": rel_label,
                "missing": is_missing,
            })

        listing = scratch / "concat.txt"
        listing.write_text("".join(concat_lines), encoding="utf-8")
        total_seconds = rendered / fps
        movflags = ("-movflags", "+faststart") if target.suffix.lower() == ".mp4" else ()

        if audio_path is not None:
            ffmpeg(
                "-f",
                "concat",
                "-safe",
                "1",
                "-i",
                str(listing),
                "-threads",
                "1",
                "-protocol_whitelist",
                "file,pipe",
                "-i",
                str(audio_path),
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-b:a",
                "160k",
                "-ar",
                str(SAMPLE_RATE),
                "-ac",
                "2",
                "-af",
                f"aresample={SAMPLE_RATE},apad",
                "-t",
                f"{total_seconds:.9f}",
                "-video_track_timescale",
                str(fps * 1000),
                *movflags,
                str(target),
                timeout=300,
            )
        else:
            ffmpeg(
                "-f",
                "concat",
                "-safe",
                "1",
                "-i",
                str(listing),
                "-map",
                "0:v:0",
                "-c:v",
                "copy",
                "-an",
                "-video_track_timescale",
                str(fps * 1000),
                *movflags,
                str(target),
                timeout=300,
            )

    warn_missing_glyphs(missing, warnings)
    media_info = probe(target, count_frames=True)
    report_data = {
        "command": "animatic",
        "inputs": {
            "project_root": str(settings.root),
            "project": settings.project,
            "audio": str(audio_path) if audio_path is not None else None,
        },
        "parameters": {
            "fps": fps,
            "size": [width, height],
            "move": move,
            "push_scale": push_scale,
            "labels": labels,
            "font": str(font_path) if font_path is not None else None,
        },
        "measurements": {
            "shot_count": len(shot_records),
            "frames": rendered,
            "duration": round(rendered / fps, 6),
            "missing_keyframes": sum(1 for row in shot_records if row["missing"]),
            "shots": shot_records,
            "media": media_info,
        },
        "warnings": warnings,
    }
    common.report(target, report_data)
    return report_data


def _handle(args: argparse.Namespace) -> int:
    build_animatic(
        args.out,
        root=getattr(args, "root", None),
        move=args.move,
        push_scale=args.push_scale,
        audio=args.audio,
        labels=args.labels,
        fps=args.fps,
        height=args.height,
        font_path=args.font,
        force=args.force,
    )
    print(Path(args.out).expanduser())
    return 0


def register(cmds: Any) -> None:
    parser = cmds.add_parser(
        "animatic",
        help="build a 24 fps BT.709 animatic from a project's keyframes",
    )
    parser.add_argument("--out", required=True, type=Path, metavar="FILE", help="output video path (.mp4 or .mov)")
    parser.add_argument("--root", metavar="DIR", default=argparse.SUPPRESS, help="project root containing filmflow.yaml")
    parser.add_argument(
        "--move",
        choices=("none", "push"),
        default="none",
        help="per-shot camera move on stills (default none)",
    )
    parser.add_argument(
        "--push-scale",
        type=float,
        default=0.92,
        metavar="F",
        help="final crop fraction for --move push, in (0.5, 1.0) (default 0.92)",
    )
    parser.add_argument("--audio", type=Path, metavar="FILE", help="optional temp audio track to mux")
    parser.add_argument("--labels", action="store_true", help="overlay a small shot-id label (off by default)")
    parser.add_argument("--fps", type=int, default=DEFAULT_FPS, metavar="N", help="output frame rate (default 24)")
    parser.add_argument("--height", type=int, default=DEFAULT_HEIGHT, metavar="PX", help="output height in pixels (default 1080)")
    parser.add_argument("--font", type=Path, metavar="FILE", help="optional TrueType font path for labels and cards")
    parser.add_argument("--force", action="store_true", help="replace an existing output file")
    parser.set_defaults(handler=_handle)
