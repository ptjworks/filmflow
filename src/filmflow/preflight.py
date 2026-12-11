from __future__ import annotations

import io
import re
from dataclasses import dataclass

from PIL import Image

from .config import FilmflowError
from .events import OPEN, State, total
from .manifest import Shot
from .media.probe import frame_bytes, usable_frame_index
from .providers.base import ImageInput, Request, image_mime

FRAME_RATIO_TOLERANCE = 0.02
PROMPT_TIME = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)(?:\s*[-–—]\s*(\d+(?:\.\d+)?))?\s*(?:seconds?|secs?|s)\b",
                         re.IGNORECASE)


def prompt_times(text: str) -> list[float]:
    return [float(value) for match in PROMPT_TIME.finditer(text) for value in match.groups() if value is not None]


def read_image(state: State, path: str, data: bytes | None = None) -> tuple[ImageInput, float]:
    try:
        data = (state.root / path).read_bytes() if data is None else data
        mime = image_mime(data)
        if mime is None:
            raise FilmflowError(f"{path} must contain a PNG, JPEG or WebP image")
        with Image.open(io.BytesIO(data)) as image:
            width, height = image.size
            image.verify()
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise FilmflowError(f"Cannot read image {path}: {exc}") from exc
    return ImageInput(path, data, mime), width / height


def chain_image(state: State, shot: Shot) -> tuple[ImageInput, float, str | None]:
    upstream = state.selected(shot.after)
    if upstream is None:
        raise FilmflowError(f"Upstream shot {shot.after} needs a selected draft")
    if upstream.mode != "first_last" or not upstream.end_pop_frames:
        if upstream.last_frame and (state.root / upstream.last_frame).is_file():
            image, ratio = read_image(state, upstream.last_frame)
            warning = "Chain uses a locally extracted frame" if upstream.last_frame_source == "extracted" else None
            return image, ratio, warning
    if upstream.video is None or not (state.root / upstream.video).is_file():
        raise FilmflowError(f"Chain source for {shot.after} is missing. Wait for the upstream media to sync or resume its download.")
    drop = upstream.end_pop_frames if upstream.mode == "first_last" else 0
    video = state.root / upstream.video
    index = usable_frame_index(video, drop)
    image, ratio = read_image(state, f"{upstream.video}#frame={index}", frame_bytes(video, index=index))
    warning = f"Chain uses an extracted frame before {drop} trailing frames" if drop else "Chain uses a locally extracted frame"
    return image, ratio, warning


@dataclass(frozen=True)
class Card:
    shot: Shot
    request: Request
    estimate: float
    warnings: tuple[str, ...]

    @property
    def hash(self) -> str:
        return self.request.fingerprint(self.shot.provider)


def prepare(state: State, shot: Shot) -> Card:
    adapter = state.adapter(shot.provider)
    cap = adapter.capabilities
    if not cap.min_seconds <= shot.gen_seconds <= cap.max_seconds:
        raise FilmflowError(f"gen_seconds must be {cap.min_seconds:g}–{cap.max_seconds:g} for {shot.provider}")
    if cap.whole_seconds and not shot.gen_seconds.is_integer():
        raise FilmflowError(f"{shot.provider} requires whole seconds")
    if shot.mode == "first_last" and not cap.first_last:
        raise FilmflowError(f"{shot.provider} does not support first_last")
    try:
        text = (state.root / shot.prompt).read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError) as exc:
        raise FilmflowError(f"Cannot read prompt {shot.prompt}: {exc}") from exc
    if not text or re.search(r"\bTODO\b", text, re.IGNORECASE):
        raise FilmflowError(f"{shot.prompt} is empty or contains a TODO marker")
    times = prompt_times(text)
    if times and max(times) > shot.gen_seconds:
        raise FilmflowError(f"Prompt time {max(times):g}s exceeds gen_seconds ({shot.gen_seconds:g}s)")
    for term, replacement in state.config.banned_terms.items():
        if term.casefold() in text.casefold():
            hint = f"; suggested replacement: {replacement!r}" if replacement is not None else ""
            raise FilmflowError(f"Prompt contains banned term {term!r}{hint}")
    warnings = []
    if shot.mode == "chain":
        first, first_ratio, warning = chain_image(state, shot)
        if warning:
            warnings.append(warning)
    else:
        first, first_ratio = read_image(state, shot.first)
    last = None
    if shot.last is not None:
        last, last_ratio = read_image(state, shot.last)
        if abs(last_ratio / first_ratio - 1) > FRAME_RATIO_TOLERANCE:
            raise FilmflowError("First and last keyframe aspect ratios differ by more than 2%")
    request = Request(adapter.model, shot.mode, shot.gen_seconds, shot.ratio, shot.audio,
                      cap.initial_resolution, text, first, last)
    return Card(shot, request, adapter.price(request.resolution).cost(request.seconds), tuple(warnings))


def redo_count(state: State, shot: Shot, fingerprint: str | None = None) -> int:
    redos = [take for take in state.for_shot(shot.id) if take.verdict in ("redo", "reject")]
    if not redos:
        return 0
    if fingerprint is None:
        try:
            fingerprint = prepare(state, shot).hash
        except FilmflowError:
            return 0
    return sum(take.fingerprint == fingerprint for take in redos)


def stages(state: State, shot: Shot, ignore: str | None = None) -> tuple[str, str]:
    orphan = state.orphan_for_shot(shot.id)
    if orphan:
        return "blocked", f"orphan take {orphan.id}, run resume --assign/--release"
    drafts = [take for take in state.for_shot(shot.id) if take.id != ignore]
    selected = state.selected(shot.id)
    if selected:
        finals = state.finals_for(selected)
        if any(take.status == "succeeded" for take in finals):
            return "final_ready", "selected draft has a successful final"
        if any(take.status in OPEN for take in finals):
            return "final_running", "selected draft has a final in flight"
        return "selected", "a draft is already selected"
    if any(take.verdict == "post" and take.status == "succeeded" for take in drafts):
        return "post", "a draft was sent to post-production"
    if any(take.status in OPEN for take in drafts):
        return "running", "a draft is in flight or needs reconciliation"
    completed = [take for take in drafts if take.status == "succeeded"]
    if completed and completed[-1].verdict is None:
        return "review", "the latest draft needs a decision"
    if shot.mode == "chain" and state.selected(shot.after) is None:
        return "blocked", f"upstream shot {shot.after} needs a selected draft"
    if completed and completed[-1].verdict in ("redo", "reject"):
        return "redo", "a new draft was requested"
    return "todo", "ready for preflight"


def redo_problem(state: State, shot: Shot, fingerprint: str | None = None) -> str | None:
    count = redo_count(state, shot, fingerprint)
    limit = state.config.redo_limit
    if count and count >= limit:
        return f"input has {count} redo or reject decisions (limit {limit}); change the input or use --force"
    return None


def pending(state: State, shots: list[Shot], count: int, force: bool, skip: bool, *,
            report=None, blocked: list[tuple[Shot, str]] | None = None) -> list[Shot]:
    result = []
    for shot in shots:
        if len(result) == count:
            break
        status, reason = stages(state, shot)
        hold = state.foreign_hold(shot.id)
        if hold and status in ("todo", "redo", "blocked", "running"):
            if report:
                report(f"Skipping {shot.id}: {hold[1]}")
            continue
        if status in ("todo", "redo"):
            problem = None if force else redo_problem(state, shot)
            if not problem:
                result.append(shot)
                continue
            status, reason = "blocked", problem
        if status == "blocked":
            if blocked is not None:
                blocked.append((shot, reason))
            if report:
                report(f"{'Skipping' if skip else 'Blocked at'} {shot.id}: {reason}")
            if not skip:
                break
    return result


def check_spend(state: State, estimates, cap: float | None, run_costs=(), *, ignore: str | None = None) -> None:
    incoming = total(estimates)
    ceiling = state.config.per_run_max if cap is None else min(cap, state.config.per_run_max)
    if total(run_costs) + incoming > total([ceiling]):
        raise FilmflowError(f"Per-run cap exceeded ({ceiling:g} {state.config.currency})")
    if total(take.cost for take in state.takes.values() if take.id != ignore) + incoming > total([state.config.total]):
        raise FilmflowError(f"Project budget exceeded ({state.config.total:g} {state.config.currency})")
