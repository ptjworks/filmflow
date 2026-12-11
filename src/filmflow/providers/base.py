from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Protocol

from ..config import FilmflowError


class ProviderError(FilmflowError):
    """A categorized provider failure with an optional retry delay."""

    def __init__(self, category: str, message: str, retry_after: float | None = None):
        super().__init__(message)
        self.category = category
        self.retry_after = retry_after


@dataclass(frozen=True)
class Capabilities:
    min_seconds: float
    max_seconds: float
    resolutions: tuple[str, ...]
    draft_resolution: str | None
    first_last: bool
    returns_last_frame: bool
    end_pop_frames: int
    final_resolution: str | None
    draft_lifetime_hours: float | None
    upgrade_changes_prompt: bool
    upgrade_changes_audio: bool
    max_in_flight: int
    whole_seconds: bool = False

    @property
    def initial_resolution(self) -> str:
        return self.draft_resolution or self.resolutions[0]


@dataclass(frozen=True)
class ImageInput:
    path: str
    data: bytes
    mime: str


@dataclass(frozen=True)
class Request:
    model: str
    mode: str
    seconds: float
    ratio: str
    audio: bool
    resolution: str
    prompt: str = ""
    first: ImageInput | None = None
    last: ImageInput | None = None
    draft_task: str | None = None

    def describe(self) -> dict:
        out = {"model": self.model, "mode": self.mode, "seconds": self.seconds, "ratio": self.ratio,
               "audio": self.audio, "resolution": self.resolution}
        if self.draft_task is not None:
            return {**out, "draft_task": self.draft_task}
        out["prompt"] = self.prompt
        for name, image in (("first", self.first), ("last", self.last)):
            if image:
                out[name] = {"path": image.path, "mime": image.mime, "bytes": len(image.data)}
        return out

    def fingerprint(self, provider: str) -> str:
        data = self.describe()
        for name, image in (("first", self.first), ("last", self.last)):
            if image:
                data[name] = hashlib.sha256(image.data).hexdigest()
        return hashlib.sha256(json.dumps([provider, data], sort_keys=True).encode()).hexdigest()

    @property
    def first_frame_hash(self) -> str | None:
        return hashlib.sha256(self.first.data).hexdigest() if self.first else None

    @property
    def content_hash(self) -> str:
        last_hash = hashlib.sha256(self.last.data).hexdigest() if self.last else None
        content = [self.prompt, self.first_frame_hash, last_hash, self.draft_task]
        return hashlib.sha256(json.dumps(content).encode()).hexdigest()


@dataclass(frozen=True)
class Price:
    tokens_per_second: float
    per_million_tokens: float

    def cost(self, seconds: float, tokens: int | None = None) -> float:
        rate = Decimal(str(self.per_million_tokens)) / 1_000_000
        usage = Decimal(tokens) if tokens is not None else Decimal(str(seconds)) * Decimal(str(self.tokens_per_second))
        return float(usage * rate)


@dataclass(frozen=True)
class Task:
    id: str
    status: str
    created_at: float
    model: str | None = None
    seconds: float | None = None
    resolution: str | None = None
    tokens: int | None = None
    video: str | None = None
    last_frame: str | None = None
    expires_at: float | None = None
    ratio: str | None = None
    audio: bool | None = None
    mode: str | None = None
    first_frame_hash: str | None = None
    content_hash: str | None = None


TASK_STATES = {"queued", "running", "succeeded", "failed", "expired", "cancelled"}


class Adapter(Protocol):
    model: str
    capabilities: Capabilities
    poll_interval: float
    scope: str

    def price(self, resolution: str) -> Price: ...
    def submit(self, request: Request) -> str: ...
    def poll(self, task_id: str) -> Task: ...
    def list_recent(self, since: float) -> list[Task]: ...
    def download(self, locator: str, target: Path) -> None: ...


def image_mime(data: bytes) -> str | None:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp"
    return None
