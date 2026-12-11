"""Sequential RGB frame I/O and output validation for picture commands."""
from __future__ import annotations

import json
import subprocess
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from fractions import Fraction
from itertools import islice
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from ...config import FilmflowError
from ...media.probe import BT709_FRAMES, ENCODE_COLOR, frame, probe, require_unrotated, video_input
from .. import common

VIDEO_SUFFIXES = (".mp4", ".mov", ".mkv")
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp", ".bmp")
FFMPEG = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-xerror",
          "-filter_threads", "1", "-filter_complex_threads", "1"]


def local_input(path: Path) -> Path:
    path = path.expanduser().resolve()
    if not path.is_file():
        raise FilmflowError(f"Input file is missing: {path}")
    return path


def protected_output(path: Path, inputs: list[Path], suffixes: tuple[str, ...], force: bool) -> Path:
    path = path.expanduser()
    if path.is_symlink() or (path.exists() and (not path.is_file() or path.stat().st_nlink > 1)):
        raise FilmflowError(f"Output must be an ordinary file: {path}")
    return common.output(path, inputs, suffixes, force)


def destination(args, inputs: list[Path], suffixes: tuple[str, ...] = VIDEO_SUFFIXES) -> Path:
    path = protected_output(args.out, inputs, suffixes, args.force)
    protected_output(Path(f"{path}.json"), inputs, (".json",), args.force)
    return path


def finish(args, out: Path, inputs: list[Path], measurements: dict, warnings: Iterable[str] = ()) -> int:
    options = {key: value for key, value in vars(args).items()
               if key not in ("handler", "command", "action", "root", "out", "force")
               and not isinstance(value, Path)}
    common.report(out, {"command": f"{args.command} {args.action}", "inputs": [str(path) for path in inputs],
                        "parameters": options, "measurements": measurements, "warnings": list(warnings)})
    print(out)
    return 0


@contextmanager
def pipe(command: list[str], **kwargs):
    try:
        process = subprocess.Popen(command, **kwargs)
    except FileNotFoundError as exc:
        raise FilmflowError(f"{command[0]} is required on PATH") from exc
    try:
        yield process
    finally:
        if process.poll() is None:
            process.kill()
        process.wait()
        if process.stdout is not None:
            process.stdout.close()
        if process.stdin is not None:
            try:
                process.stdin.close()
            except BrokenPipeError:
                pass


class Video:
    def __init__(self, path: Path):
        self.path = local_input(path)
        meta = probe(self.path, stream_details=True)
        self.size = (meta["width"], meta["height"])
        self.fps = meta["fps"]
        self.has_audio = meta["has_audio"]
        self.sar = meta["sample_aspect_ratio"].replace(":", "/")
        self.rotation = meta["rotation"]
        if self.fps <= 0:
            raise FilmflowError(f"Invalid frame rate in {self.path}")
        untagged = (None, "unknown", "unspecified")
        if (meta["color_primaries"] not in (*untagged, "bt709")
                or meta["color_transfer"] not in (*untagged, "bt709", "iec61966-2-1")):
            raise FilmflowError(f"BT.709/sRGB-compatible SDR video is required: {self.path}")
        matrix = meta["color_space"]
        if matrix in untagged:
            matrix = "bt709" if self.size[0] >= 1280 or self.size[1] > 576 else "bt601"
        self.matrix = {"smpte170m": "bt601", "bt470bg": "bt601", "bt2020nc": "bt2020"}.get(matrix, matrix)

    @contextmanager
    def frames(self, start: int = 0, stop: int | None = None) -> Iterator[Iterator[np.ndarray]]:
        width, height = self.size
        filters = []
        if start or stop is not None:
            end = f":end_frame={stop}" if stop is not None else ""
            filters.append(f"trim=start_frame={start}{end}")
        if self.matrix in ("bt709", "bt601", "bt2020", "smpte240m", "fcc"):
            filters.append(f"scale=in_color_matrix={self.matrix}:out_range=pc")
        vf = ["-vf", ",".join(filters)] if filters else []
        limit = ["-frames:v", str(stop - start)] if stop is not None else []
        command = [*FFMPEG, "-noautorotate", *video_input(self.path), "-map", "0:V:0", *vf, *limit,
                   "-fps_mode", "passthrough", "-threads", "1", "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1"]
        byte_count = width * height * 3
        with pipe(command, stdout=subprocess.PIPE) as process:
            def read():
                count = 0
                while data := process.stdout.read(byte_count):
                    if len(data) != byte_count:
                        raise FilmflowError(f"Incomplete decoded frame {start + count} in {self.path}")
                    count += 1
                    yield np.frombuffer(data, dtype=np.uint8).reshape(height, width, 3)
                if process.wait():
                    raise FilmflowError(f"FFmpeg could not decode {self.path}")
                if count == 0 or (stop is not None and count != stop - start):
                    raise FilmflowError(f"Requested frame range is outside {self.path}")
            yield read()

    def at(self, index: int) -> np.ndarray:
        with self.frames(index, index + 1) as frames:
            pictures = list(frames)
        return pictures[0]


def picture(path: Path, index: int = 0) -> np.ndarray:
    if path.suffix.lower() in IMAGE_SUFFIXES:
        if index != 0:
            raise FilmflowError("A still image has only frame 0")
        return np.asarray(frame(local_input(path)))
    return Video(path).at(index)


@contextmanager
def paired(source: Video, reference: Video, *, start: int = 0, stop: int | None = None,
           reference_start: int = 0):
    if abs(source.fps - reference.fps) > 0.001:
        raise FilmflowError("Paired videos must have the same frame rate")
    with source.frames(start, stop) as a, reference.frames(reference_start) as b:
        def pairs():
            for i, image in enumerate(a, start):
                match = next(b, None)
                if match is None:
                    raise FilmflowError(f"{reference.path} ends before the match for frame {i}")
                yield image, match
        yield pairs()


def sampled(frames: Iterable, stride: int):
    """Decimate measurements while still draining the decoder for range validation."""
    for index, value in enumerate(frames):
        if index % stride == 0:
            yield value


def timing(video: Video) -> tuple[Fraction, Fraction, int, Fraction, int]:
    """Verify the cadence of displayed frames before using a raw video clock."""
    require_unrotated(video.rotation)
    command = ["ffprobe", "-v", "error", "-threads", "1", "-protocol_whitelist", "file,pipe",
               "-select_streams", "V:0", "-show_frames", "-show_streams", "-show_format", "-show_entries",
               "frame=best_effort_timestamp,duration,pkt_duration:stream=avg_frame_rate,r_frame_rate,time_base:"
               "format=start_time", "-of", "json", str(video.path)]
    try:
        result = subprocess.run(command, check=True, capture_output=True, timeout=120)
        data = json.loads(result.stdout)
        stream = data["streams"][0]
        frames = sorted(data["frames"], key=lambda frame: int(frame["best_effort_timestamp"]))
        stamps = [int(frame["best_effort_timestamp"]) for frame in frames]
        last = frames[-1].get("duration", frames[-1].get("pkt_duration"))
        last_duration = int(last) if last not in (None, "N/A") else None
        tick = Fraction(stream["time_base"])
        start = stamps[0] * tick
        origin = Fraction(data["format"].get("start_time", "0"))
        rates = [Fraction(stream[name]) for name in ("r_frame_rate", "avg_frame_rate")
                 if stream.get(name, "0/0") != "0/0"]
    except FileNotFoundError as exc:
        raise FilmflowError("ffprobe is required on PATH") from exc
    except (subprocess.SubprocessError, KeyError, IndexError, ValueError, ZeroDivisionError) as exc:
        raise FilmflowError(f"Cannot determine frame timing for {video.path}") from exc
    if any(left == right for left, right in zip(stamps, islice(stamps, 1, None))):
        raise FilmflowError(f"Video output requires constant frame timing: {video.path}")
    for rate in rates:
        step = 1 / (rate * tick)
        if last_duration is not None and abs(last_duration - step) >= 1:
            continue
        if all(abs((pts - stamps[0]) * step.denominator - i * step.numerator) <= step.denominator
               for i, pts in enumerate(stamps)):
            return rate, tick, round((start - origin) / tick), origin, len(stamps)
    raise FilmflowError(f"Video output requires constant frame timing: {video.path}")


def write_video(video: Video, out: Path, images: Iterable[np.ndarray],
                *, size: tuple[int, int] | None = None, sar: str | None = None,
                crf: int = 16, force: bool = False) -> int:
    rate, tick, offset, origin, expected = timing(video)
    width, height = size or video.size
    pixel_format = "yuv420p" if width % 2 == height % 2 == 0 else "yuv444p"
    filters = (f"scale=out_color_matrix=bt709:in_range=pc:out_range=tv,format={pixel_format},"
               f"setsar={sar or video.sar}:max=65535,settb={tick},setpts=PTS+({offset}),{BT709_FRAMES}")
    with TemporaryDirectory(prefix=".filmflow-video-", dir=out.parent) as scratch:
        encoded = Path(scratch) / out.name
        audio = [*video_input(video.path), "-map", "0:v:0", "-map", "1:a", "-c:a", "copy"] if video.has_audio else []
        if audio:
            audio = ["-itsoffset", f"{-float(origin):.9f}", *audio]
        command = [*FFMPEG, "-copyts", "-f", "rawvideo", "-pixel_format", "rgb24", "-video_size",
                   f"{width}x{height}", "-framerate", str(rate), "-threads", "1", "-i", "pipe:0",
                   *audio, "-map_metadata", "-1", "-map_chapters", "-1", "-vf", filters,
                   "-fps_mode", "passthrough", "-enc_time_base", str(tick), "-avoid_negative_ts", "disabled",
                   "-c:v", "libx264", "-threads", "1", "-preset", "fast", "-crf", str(crf), "-bf", "0",
                   *ENCODE_COLOR, str(encoded)]
        count = 0
        with pipe(command, stdin=subprocess.PIPE) as process:
            try:
                for image in images:
                    if image.shape != (height, width, 3) or image.dtype != np.uint8:
                        raise FilmflowError("Internal error: expected an RGB24 frame at the output size")
                    process.stdin.write(image.tobytes())
                    count += 1
                process.stdin.close()
            except BrokenPipeError as exc:
                raise FilmflowError(f"FFmpeg could not encode {out}") from exc
            if process.wait() or count == 0:
                raise FilmflowError(f"FFmpeg could not encode {out}")
        if count != expected:
            raise FilmflowError(f"Decoded {count} frames but found {expected} timed frames in {video.path}")
        common.publish(encoded, out, force)
    return count


def frame_range(start: int, stop: int | None) -> None:
    if stop is not None and stop <= start:
        raise FilmflowError("--stop must be greater than --start")
