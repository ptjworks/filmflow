from __future__ import annotations

import io
import json
import shutil
import time
from fractions import Fraction
from pathlib import Path
from uuid import uuid4

from PIL import Image, ImageOps

from ..config import FilmflowError, fields, integer
from ..media.probe import BT709_FRAMES, ENCODE_COLOR, ffmpeg, video_input
from .base import Capabilities, Price, ProviderError, Request, Task

CAPABILITIES = Capabilities(0.25, 30, ("480p", "1080p"), "480p", True, True, 0,
                            "1080p", 14 * 24, False, False, 3)
OUTCOMES = {"accept", "filter_image", "filter_text", "rate", "lost", "failed", "param", "auth_or_balance"}
FPS = 24


def _frame_size(resolution: str, ratio: str) -> tuple[int, int]:
    aspect = Fraction(ratio.replace(":", "/"))
    short_side = int(resolution.removesuffix("p"))
    if aspect >= 1:
        return min(3840, round(short_side * aspect / 2) * 2), short_side
    return short_side, min(3840, round(short_side / aspect / 2) * 2)


def _push_in(last_index: int) -> str:
    # Move each edge in by 5% over the take, with subpixel sampling.
    x = f"W*0.05*on/{last_index}"
    y = f"H*0.05*on/{last_index}"
    return (f"perspective=x0={x}:y0={y}:x1=W-{x}:y1={y}:"
            f"x2={x}:y2=H-{y}:x3=W-{x}:y3=H-{y}:eval=frame")


def _still_input(path: Path) -> list[str]:
    return ["-f", "image2", "-framerate", str(FPS), "-pattern_type", "none", *video_input(path)]


class Fake:
    capabilities = CAPABILITIES
    model = "fake"
    poll_interval = 0.0

    def __init__(self, options: dict, path: Path, name: str):
        fields(options, "adapter script polls last_frame", "Fake provider")
        self.path = path
        self.scope = f"fake:{name}"
        self.script = options.get("script", [])
        if not isinstance(self.script, list) or any(not isinstance(x, str) or x not in OUTCOMES for x in self.script):
            raise FilmflowError(f"Fake script must be a list of: {', '.join(sorted(OUTCOMES))}")
        self.polls = integer(options.get("polls", 1), "Fake polls")
        self.last_frame = options.get("last_frame", True)
        if type(self.last_frame) is not bool:
            raise FilmflowError("Fake last_frame must be a boolean")

    def _read(self) -> dict:
        return json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {"posts": 0, "tasks": {}}

    def _write(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        part = self.path.with_suffix(".part")
        part.write_text(json.dumps(data), encoding="utf-8")
        part.replace(self.path)

    def price(self, resolution: str) -> Price:
        return Price(0, 0)

    def _keyframe_dir(self, task_id: str) -> Path:
        return self.path.with_suffix("") / task_id

    def _save_keyframes(self, task_id: str, request: Request) -> None:
        folder = self._keyframe_dir(task_id)
        if request.draft_task is not None:
            draft = self._keyframe_dir(request.draft_task)
            if draft.is_dir():
                shutil.copytree(draft, folder)
            return
        inputs = {"first": request.first}
        if request.mode == "first_last":
            inputs["last"] = request.last
        size = _frame_size(request.resolution, request.ratio)
        pictures = {}
        for name, source in inputs.items():
            if source is None:
                return
            try:
                with Image.open(io.BytesIO(source.data)) as image:
                    pictures[name] = ImageOps.fit(image.convert("RGB"), size, Image.Resampling.LANCZOS)
            except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
                return
        folder.mkdir(parents=True)
        for name, picture in pictures.items():
            picture.save(folder / f"{name}.png")

    def submit(self, request: Request) -> str:
        data = self._read()
        index = data["posts"]
        outcome = self.script[index] if index < len(self.script) else "accept"
        data["posts"] += 1
        task_id = uuid4().hex
        if outcome in ("accept", "lost") and (request.draft_task is None or request.draft_task in data["tasks"]):
            self._save_keyframes(task_id, request)
        if outcome in ("accept", "lost", "failed"):
            data["tasks"][task_id] = {"status": "queued", "created_at": time.time(),
                                     "duration": request.seconds, "resolution": request.resolution,
                                     "ratio": request.ratio, "audio": request.audio, "polls": self.polls,
                                     "mode": request.mode, "first_frame_hash": request.first_frame_hash,
                                     "content_hash": request.content_hash,
                                     "end": "failed" if outcome == "failed" else "succeeded",
                                     "last_frame": self.last_frame}
        self._write(data)
        if outcome != "accept" and outcome != "failed":
            category = "uncertain" if outcome == "lost" else outcome
            raise ProviderError(category, f"Fake provider: {outcome}", 0 if category == "rate" else None)
        return task_id

    def _task(self, task_id: str, row: dict) -> Task:
        ready = row["status"] == "succeeded"
        return Task(task_id, row["status"], row["created_at"], self.model, row["duration"], row["resolution"],
                    video=f"{task_id}:video" if ready else None,
                    last_frame=f"{task_id}:image" if ready and row["last_frame"] else None,
                    ratio=row["ratio"], audio=row["audio"], mode=row.get("mode"),
                    first_frame_hash=row.get("first_frame_hash"), content_hash=row.get("content_hash"))

    def poll(self, task_id: str) -> Task:
        data = self._read()
        row = data["tasks"].get(task_id)
        if row is None:
            raise ProviderError("param", "Fake task not found")
        if row["status"] in ("queued", "running"):
            row["status"] = "running" if row["polls"] else row["end"]
            row["polls"] = max(0, row["polls"] - 1)
            self._write(data)
        return self._task(task_id, row)

    def list_recent(self, since: float) -> list[Task]:
        return [self._task(task_id, row) for task_id, row in self._read()["tasks"].items() if row["created_at"] >= since]

    def download(self, locator: str, target: Path) -> None:
        task, kind = locator.split(":")
        row = self._read()["tasks"][task]
        width, height = _frame_size(row["resolution"], row["ratio"])
        if kind == "image":
            Image.new("RGB", (width, height), "#507898").save(target, format="PNG")
            return

        folder = self._keyframe_dir(task)
        first, last = folder / "first.png", folder / "last.png"
        filters = ["-vf", BT709_FRAMES]
        if first.is_file() and (row.get("mode") != "first_last" or last.is_file()):
            args = _still_input(first)
            still = (f"scale={width}:{height}:out_color_matrix=bt709:out_range=tv,"
                     "setsar=1,format=yuv444p,loop=-1:1")
            last_index = max(1, int(row["duration"] * FPS + 0.5) - 1)
            if row.get("mode") == "first_last":
                args += _still_input(last)
                blend = f"blend=all_expr='A+(B-A)*min(T*{FPS}/{last_index},1)'"
                filters = ["-filter_complex",
                           f"[0:v]{still}[first];[1:v]{still}[last];[first][last]{blend},{BT709_FRAMES}"]
            else:
                filters = ["-vf", f"{still},{_push_in(last_index)},{BT709_FRAMES}"]
        else:
            args = ["-f", "lavfi", "-i", f"color=c=0x507898:s={width}x{height}:r={FPS}"]
        if row["audio"]:
            args += ["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000", "-c:a", "aac"]
        ffmpeg(*args, "-t", str(row["duration"]), "-c:v", "libx264", "-threads", "1",
               *filters, "-pix_fmt", "yuv420p", *ENCODE_COLOR, "-f", "mp4", str(target))
