from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from ..config import FilmflowError
from ..events import State
from ..manifest import Shot, ratio_value
from ..preflight import chain_image
from .probe import BT709_FRAMES, ENCODE_COLOR, ffmpeg, probe, usable_frame_index, video_input

DEFAULT_FPS = 24
DEFAULT_HEIGHT = 1080
SAMPLE_RATE = 48000


def cut_size(shot: Shot) -> tuple[int, int]:
    ratio = ratio_value(shot.ratio)
    if ratio >= 1:
        return min(3840, max(2, round(DEFAULT_HEIGHT * ratio / 2) * 2)), DEFAULT_HEIGHT
    return DEFAULT_HEIGHT, min(3840, round(DEFAULT_HEIGHT / ratio / 2) * 2)


def _source(state: State, shot: Shot, scratch: Path) -> tuple[Path, float, float, int, bool]:
    draft = state.selected(shot.id)
    if draft:
        candidates = [take for take in reversed(state.finals_for(draft)) if take.status == "succeeded"]
        for take in [*candidates, draft]:
            if take.video and (state.root / take.video).is_file():
                interval = draft.decision.get("range")
                start, length = (interval[0], interval[1] - interval[0]) if interval else (0.0, shot.edit_seconds)
                drop = take.end_pop_frames if take.mode == "first_last" else 0
                return state.root / take.video, start, length, drop, False
        print(f"Warning: {shot.id}: selected media is missing; using a still")
    if shot.mode == "chain":
        try:
            image, _, warning = chain_image(state, shot)
        except FilmflowError as exc:
            # An animatic can use the upstream planned keyframe before a draft is selected.
            upstream = state.shot(shot.after)
            while upstream.mode == "chain":
                upstream = state.shot(upstream.after)
            path = state.root / (upstream.last or upstream.first)
            print(f"Warning: {shot.id}: using the planned keyframe from {upstream.id} ({exc})")
        else:
            if warning:
                print(f"Warning: {shot.id}: {warning}")
            extension = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}[image.mime]
            path = scratch / f"chain-{uuid4().hex}.{extension}"
            path.write_bytes(image.data)
    else:
        path = state.root / shot.first
    if not path.is_file():
        raise FilmflowError(f"{shot.id}: missing keyframe {path.relative_to(state.root)}")
    return path, 0, shot.edit_seconds, 0, True


def _segment(source: Path, output: Path, size: tuple[int, int], start: float,
             count: int, drop: int, still: bool) -> None:
    width, height = size
    seconds = count / DEFAULT_FPS
    picture = (f"scale={width}:{height}:force_original_aspect_ratio=decrease:force_divisible_by=2:"
               "out_color_matrix=bt709:out_range=tv,"
               f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p,{BT709_FRAMES}")
    if still:
        inputs = ("-loop", "1", "-framerate", str(DEFAULT_FPS), *video_input(source))
        vf = picture
        has_audio = False
    else:
        inputs = video_input(source)
        info = probe(source)
        # Clone the last usable frame before trimming, including selections entirely in the tail.
        clip = f"trim=end_frame={usable_frame_index(source, drop) + 1}," if drop else ""
        vf = (f"{clip}setpts=PTS-STARTPTS,fps={DEFAULT_FPS},"
              f"tpad=stop_mode=clone:stop_duration={start + seconds:.9f},"
              f"trim=start={start:.9f},setpts=PTS-STARTPTS,{picture}")
        has_audio = info["has_audio"] and start < info["duration"]
    if has_audio:
        audio = ("-map", "0:a:0", "-af", f"atrim=start={start:.9f},asetpts=PTS-STARTPTS,apad")
    else:
        inputs += ("-f", "lavfi", "-i", f"anullsrc=r={SAMPLE_RATE}:cl=stereo")
        audio = ("-map", "1:a:0")
    ffmpeg(*inputs, "-map", "0:V:0", *audio, "-vf", vf,
           "-frames:v", str(count), "-t", f"{seconds:.9f}", "-c:v", "libx264", "-preset", "veryfast",
           "-threads", "2", *ENCODE_COLOR, "-video_track_timescale", str(DEFAULT_FPS * 1000),
           "-c:a", "pcm_s16le", "-ar", str(SAMPLE_RATE), "-ac", "2", str(output), timeout=300)


def assemble(state: State, start: str | None, end: str | None, output: Path | None) -> Path:
    return Path(assemble_data(state, start, end, output)["path"])


def assemble_data(state: State, start: str | None, end: str | None, output: Path | None) -> dict:
    shots = state.section(start, end)
    if not shots:
        raise FilmflowError("No shots to assemble")
    target = output or state.config.runtime / "cuts" / f"{state.machine}-{uuid4().hex[:12]}.mp4"
    if target.suffix.lower() != ".mp4" or target.exists() or target.is_symlink():
        raise FilmflowError("Assembly output must be a new .mp4 file")
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(f".{target.stem}-{uuid4().hex[:12]}.part.mp4")
    size = cut_size(shots[0])
    try:
        with TemporaryDirectory(prefix="filmflow-cut-") as directory:
            scratch = Path(directory)
            lines = []
            timeline = 0.0
            rendered = 0
            for index, shot in enumerate(shots):
                source, offset, length, drop, still = _source(state, shot, scratch)
                timeline += length
                count = max(1, round(timeline * DEFAULT_FPS) - rendered)
                rendered += count
                segment = scratch / f"{index:05d}.mov"
                _segment(source, segment, size, offset, count, drop, still)
                lines.append(f"file '{segment.name}'\nduration {count / DEFAULT_FPS:.9f}\n")
            listing = scratch / "concat.txt"
            listing.write_text("".join(lines), encoding="utf-8")
            ffmpeg("-f", "concat", "-safe", "1", "-i", str(listing), "-c:v", "copy", "-c:a", "aac",
                   "-video_track_timescale", str(DEFAULT_FPS * 1000), "-movflags", "+faststart",
                   str(part), timeout=300)
        # Publish atomically, preserving any file created while this render was running.
        target.hardlink_to(part)
    finally:
        part.unlink(missing_ok=True)
    return {"path": str(target), "duration": rendered / DEFAULT_FPS, "fps": DEFAULT_FPS,
            "size": list(size), "shot_order": [shot.id for shot in shots]}
