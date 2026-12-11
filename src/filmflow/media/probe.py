from __future__ import annotations

import io
import json
import subprocess
from fractions import Fraction
from pathlib import Path

from PIL import Image

from ..config import FilmflowError

ENCODE_COLOR = ("-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709")
BT709_FRAMES = "setparams=range=limited:color_primaries=bt709:color_trc=bt709:colorspace=bt709"


def _run(tool: str, *args: str, timeout: int) -> bytes:
    try:
        result = subprocess.run([tool, *args], capture_output=True, check=True, timeout=timeout)
        return result.stdout
    except FileNotFoundError as exc:
        raise FilmflowError(f"{tool} is required on PATH") from exc
    except subprocess.TimeoutExpired as exc:
        raise FilmflowError(f"{tool} timed out after {timeout} seconds") from exc
    except subprocess.CalledProcessError as exc:
        detail = exc.stderr.decode(errors="replace").strip().splitlines()
        raise FilmflowError(f"{tool} failed: " + (" ".join(detail[-3:]) if detail else "unknown error")) from exc


def ffmpeg(*args: str, timeout: int = 180) -> bytes:
    return _run("ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error", "-y",
                "-filter_threads", "1", "-filter_complex_threads", "1", *args, timeout=timeout)


def probe(path: Path, *, count_frames: bool = False, stream_details: bool = False) -> dict:
    if not path.is_file():
        raise FilmflowError(f"Media file is missing: {path}")
    options = ["-count_frames"] if count_frames else []
    raw = _run("ffprobe", "-v", "error", *options, "-show_streams", "-show_format", "-of", "json",
               "-protocol_whitelist", "file,pipe", str(path.resolve()), timeout=120)
    data = json.loads(raw)
    streams = data.get("streams", [])
    video = next((row for row in streams if row["codec_type"] == "video" and
                  not row.get("disposition", {}).get("attached_pic")), None)
    audio = next((row for row in streams if row["codec_type"] == "audio"), None)
    try:
        if video is None:
            raise ValueError
        stream_duration = video.get("duration", "N/A")
        duration = data["format"]["duration"] if stream_duration == "N/A" else stream_duration
        fps = float(Fraction(video["avg_frame_rate"]))
        sar = video.get("sample_aspect_ratio", "N/A")
        pixel_ratio = float(Fraction(sar.replace(":", "/"))) if sar not in ("N/A", "0:1") else 1.0
        output = {"duration": float(duration), "width": video["width"], "height": video["height"],
                  "aspect": video["width"] / video["height"] * pixel_ratio, "fps": fps,
                  "has_audio": audio is not None, "bytes": path.stat().st_size}
        if count_frames:
            output["frames"] = int(video["nb_read_frames"])
        for key in ("color_range", "color_space", "color_primaries", "color_transfer"):
            output[key] = video.get(key)
        if stream_details:
            origin = data.get("format", {}).get("start_time", "0")
            video_end = Fraction(duration)
            # The container duration is already measured from the container origin.
            if stream_duration != "N/A":
                video_end += Fraction(video.get("start_time", origin)) - Fraction(origin)
            output.update(video_end=float(video_end),
                          sample_aspect_ratio=sar if sar not in ("N/A", "0:1") else "1:1",
                          rotation=next((side["rotation"] for side in video.get("side_data_list", [])
                                         if "rotation" in side), 0))
        return output
    except (KeyError, ValueError, ZeroDivisionError) as exc:
        raise FilmflowError(f"No timed video stream in {path}") from exc


def require_unrotated(rotation: int) -> None:
    if rotation:
        raise FilmflowError("Video output requires input with rotation baked into its pixels")


def video_input(path: Path) -> tuple[str, ...]:
    return ("-threads", "1", "-protocol_whitelist", "file,pipe", "-i", str(path))


def frame_bytes(path: Path, *, seconds: float | None = None, index: int | None = None,
                width: int | None = None) -> bytes:
    seek = ("-ss", str(seconds)) if seconds is not None else ()
    filters = []
    if index is not None:
        filters.append(f"select=eq(n\\,{index})")
    if width is not None:
        filters.append(f"scale={width}:-1")
    scale = ("-vf", ",".join(filters)) if filters else ()
    data = ffmpeg(*seek, *video_input(path), "-map", "0:V:0", *scale, "-frames:v", "1", "-an",
                  "-map_metadata", "-1", "-bitexact", "-threads", "1", "-c:v", "png", "-f", "image2pipe", "pipe:1")
    if not data:
        raise FilmflowError(f"No video frame available in {path}")
    return data


def frame(path: Path, **kwargs) -> Image.Image:
    with Image.open(io.BytesIO(frame_bytes(path, **kwargs))) as image:
        return image.convert("RGB")


def usable_frame_index(path: Path, drop: int = 0) -> int:
    index = probe(path, count_frames=True)["frames"] - 1 - drop
    if index < 0:
        raise FilmflowError(f"{path.name} has no usable frames after dropping {drop} trailing frames")
    return index
