"""Local media I/O and delivery shared by the audio commands."""
from __future__ import annotations

import json
import math
import subprocess
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from ...config import FilmflowError
from ...media.probe import ffmpeg, video_input
from .. import common

WAV = (".wav",)
JSON = (".json",)
VIDEO = (".mp4", ".mov", ".mkv")
PCM = ("-c:a", "pcm_f32le")


def number(value, name: str, low: float, high: float = math.inf) -> float:
    if type(value) not in (int, float) or not low <= value <= high or value == math.inf:
        limit = f"between {low:g} and {high:g}" if math.isfinite(high) else f"at least {low:g}"
        raise FilmflowError(f"{name} must be a finite number {limit}")
    return float(value)


def sample(value, rate: int, name: str) -> int:
    return round(number(value, name, 0, (2**53 - 1) / rate) * rate)


def rate_for(args) -> int:
    return int(number(args.rate, "--rate", 1000, 192000))


def local(path: Path) -> Path:
    path = path.expanduser().resolve()
    if not path.is_file():
        raise FilmflowError(f"Input file is missing: {path}")
    return path


def run(tool: str, *options: str, pcm: np.ndarray | None = None) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            [tool, *options], input=None if pcm is None else memoryview(pcm.astype("<f4", copy=False)).cast("B"),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True, timeout=180,
        )
    except FileNotFoundError as exc:
        raise FilmflowError(f"{tool} is required on PATH") from exc
    except subprocess.TimeoutExpired as exc:
        raise FilmflowError(f"{tool} timed out after 180 seconds") from exc
    except subprocess.CalledProcessError as exc:
        detail = exc.stderr.decode(errors="replace").strip().splitlines()
        raise FilmflowError(f"{tool} failed: " + (" ".join(detail[-3:]) if detail else "unknown error")) from exc


def reference_duration(path: Path) -> float:
    result = run("ffprobe", "-v", "error", "-protocol_whitelist", "file,pipe",
                 "-show_streams", "-show_format", "-of", "json", str(path))
    info = json.loads(result.stdout)
    streams = info.get("streams", [])
    video = next((s for s in streams if s["codec_type"] == "video"
                  and not s.get("disposition", {}).get("attached_pic")), None)
    stream = video or next((s for s in streams if s["codec_type"] == "audio"), {})
    duration = stream.get("duration")
    if duration in (None, "N/A"):
        duration = info.get("format", {}).get("duration")
    try:
        seconds = float(duration)
    except (ValueError, TypeError):
        raise FilmflowError(f"Could not determine the reference duration of {path}") from None
    return number(seconds, "Reference duration", 0)


def decode(path: Path, rate: int, *, timeline: bool = False,
           start: int = 0, stop: int | None = None) -> np.ndarray:
    resample = f"aresample={rate}" + (":first_pts=0" if timeline else "")
    if start or stop is not None:
        resample += f",atrim=start_sample={start}"
        if stop is not None:
            resample += f":end_sample={stop}"
        resample += ",asetpts=PTS-STARTPTS"
    limit = ("-t", str((stop - start) / rate)) if stop is not None else ()
    clock = ("-copyts", "-start_at_zero") if timeline else ()
    raw = ffmpeg(*clock, *video_input(path), "-map", "0:a:0", "-ac", "1", "-af", resample,
                 *limit, *PCM, "-f", "f32le", "pipe:1")
    pcm = np.frombuffer(raw, dtype="<f4")
    if not len(pcm):
        raise FilmflowError(f"No audio samples in the requested range of {path}")
    if not np.isfinite(pcm).all():
        raise FilmflowError(f"Non-finite audio samples in {path}")
    return pcm


def input_pcm(rate: int) -> tuple[str, ...]:
    return ("-f", "f32le", "-ar", str(rate), "-ac", "1", "-i", "pipe:0")


def audio_ffmpeg(*options: str, pcm: np.ndarray | None = None, level: str = "error"):
    return run("ffmpeg", "-hide_banner", "-nostdin", "-loglevel", level,
               "-filter_threads", "1", "-filter_complex_threads", "1", "-threads", "1",
               *options, pcm=pcm)


def wave(path: Path, pcm: np.ndarray, rate: int) -> None:
    audio_ffmpeg(*input_pcm(rate), *PCM, str(path), pcm=pcm)


def dumps(data: dict) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n"


def payload(inputs: dict, parameters: dict, measurements: dict, warnings: list[str]) -> dict:
    return {"inputs": {key: str(value) for key, value in inputs.items() if value is not None},
            "parameters": parameters, "measurements": measurements, "warnings": warnings}


def destination(path: Path, inputs: list[Path], suffixes: tuple[str, ...], force: bool) -> Path:
    result = common.output(path, inputs, suffixes, force)
    if result.is_symlink() or (result.exists() and not result.is_file()):
        raise FilmflowError(f"{result}: choose a regular output path")
    return result


@contextmanager
def staged(path: Path):
    # Staging on the destination filesystem allows an atomic install.
    with TemporaryDirectory(prefix=".filmflow-audio-", dir=path.parent) as folder:
        yield Path(folder) / path.name


@contextmanager
def delivery(args, inputs: list[Path], suffixes: tuple[str, ...]):
    path = destination(args.out, inputs, suffixes, args.force)
    sidecar = destination(common.report_path(path), [path, *inputs], JSON, args.force)
    result: dict = {}
    with staged(path) as work:
        yield work, result
        side = common.report(work, result)
        common.publish(work, path, args.force)
        common.publish(side, sidecar, args.force)
    print(path)


def db(value: float) -> float | None:
    return 20 * math.log10(value) if value > 0 else None


def levels(pcm: np.ndarray, window: int) -> np.ndarray:
    starts = np.arange(0, len(pcm), window)
    sizes = np.minimum(window, len(pcm) - starts)
    power = np.square(pcm, dtype=np.float64)
    return 10 * np.log10(np.maximum(np.add.reduceat(power, starts) / sizes, 1e-30))


def runs(mask: np.ndarray) -> list[tuple[int, int]]:
    edges = np.flatnonzero(np.diff(np.r_[False, mask, False])).tolist()
    return list(zip(edges[::2], edges[1::2]))
