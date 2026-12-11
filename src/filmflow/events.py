from __future__ import annotations

import fcntl
import hashlib
import json
import os
import time
from contextlib import contextmanager
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from . import manifest, providers
from .config import (ID, MACHINE, Config, FilmflowError, integer, machine_id, mapping, number,
                     relative_path, string, load as load_config)
from .providers.base import Price, TASK_STATES

OPEN = {"posting", "uncertain", "queued", "running"}
UNKNOWN = {"posting", "uncertain"}
VERDICTS = ("select", "redo", "post", "reject")
CLAIM_SECONDS = 45 * 60


def now() -> float:
    return time.time()


def total(costs) -> Decimal:
    return sum((Decimal(str(cost)) for cost in costs), Decimal(0))


@dataclass
class Take:
    id: str
    shot: str
    machine: str
    provider: str
    scope: str
    model: str
    kind: str
    mode: str
    fingerprint: str
    version: int
    attempt: int
    seconds: float
    ratio: str
    audio: bool
    resolution: str
    estimate: float
    token_price: float
    end_pop_frames: int
    draft_lifetime_hours: float | None
    currency: str
    from_draft: str | None = None
    quote_id: str | None = None
    status: str = "posting"
    posted_at: float = 0
    response_lost_at: float | None = None
    task_id: str | None = None
    created_at: float | None = None
    expires_at: float | None = None
    tokens: int | None = None
    video: str | None = None
    last_frame: str | None = None
    last_frame_source: str | None = None
    qa: str | None = None
    decision: dict | None = None
    decision_index: int = 0
    first_frame_hash: str | None = None
    content_hash: str | None = None
    orphan: bool = False

    @property
    def cost(self) -> float:
        if self.tokens is not None:
            actual = Price(0, self.token_price).cost(self.seconds, self.tokens)
            return max(self.estimate, actual) if self.status in OPEN else actual
        return self.estimate if self.task_id or self.status in UNKNOWN else 0.0

    @property
    def expiry(self) -> float | None:
        if self.expires_at is not None:
            return self.expires_at
        if self.created_at is not None and self.draft_lifetime_hours is not None:
            return self.created_at + 3600 * self.draft_lifetime_hours
        return None

    @property
    def verdict(self) -> str | None:
        return self.decision["verdict"] if self.decision else None


@dataclass(frozen=True)
class Problem:
    path: Path
    line: int
    message: str
    raw: bytes
    quarantinable: bool = True

    def describe(self) -> str:
        return f"{self.path.name}:{self.line}: {self.message}"


@dataclass(frozen=True)
class Quote:
    id: str
    machine: str
    at: float
    items: dict[str, dict]
    currency: str


@contextmanager
def locked(config: Config, machine: str | None = None):
    path = config.runtime / (f".lock.{machine}" if machine else "lock")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as file:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            purpose = "writing on this machine" if machine else "submitting for this project"
            raise FilmflowError(f"Another filmflow process is {purpose}") from exc
        yield


def append(path: Path, event: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as file:
        file.seek(0, os.SEEK_END)
        if file.tell():
            file.seek(-1, os.SEEK_END)
            if file.read(1) != b"\n":
                raise FilmflowError(f"{path.name} has a partial last line. Run resume --repair.")
        file.write(json.dumps(event, ensure_ascii=False, allow_nan=False).encode() + b"\n")
        file.flush()
        os.fsync(file.fileno())


def identifier(value, label: str) -> str:
    if not ID.fullmatch(string(value, label)):
        raise FilmflowError(f"Invalid {label}")
    return value


def optional_number(value, label: str) -> float | None:
    return number(value, label) if value is not None else None


class State:
    def __init__(self, config: Config):
        self.root = config.root
        self.machine = machine_id()
        self.reload()

    def reload(self) -> None:
        self.config = load_config(self.root)
        self.shots = manifest.load(self.config)
        self.adapters = providers.load(self.config, self.machine)
        self.takes: dict[str, Take] = {}
        self.intents: dict[str, dict] = {}
        self.decisions: dict[str, dict[str, dict]] = {}
        self.quotes: dict[str, Quote] = {}
        self.claims: dict[str, dict[str, tuple[float, float]]] = {}
        self.tasks: dict[tuple[str, str], str] = {}
        self.problems: list[Problem] = []
        self.logs = sorted((self.config.runtime / "events").glob("*.jsonl"))
        self.logs = [path for path in self.logs if ".sync-conflict-" not in path.name]
        self._replay()

    @property
    def own_log(self) -> Path:
        return self.config.runtime / "events" / f"{self.machine}.jsonl"

    def _replay(self) -> None:
        rows = []
        for path in self.logs:
            high_water = 0.0
            for index, raw in enumerate(path.read_bytes().splitlines(keepends=True), 1):
                try:
                    if not raw.endswith(b"\n"):
                        raise FilmflowError("partial last line")
                    if not raw.strip():
                        continue
                    event = mapping(json.loads(raw), "event")
                    if not MACHINE.fullmatch(path.stem) or event.get("machine") != path.stem:
                        raise FilmflowError("machine disagrees with log filename")
                    high_water = max(high_water, number(event["at"], "event time"))
                    rows.append((high_water, path, index, raw, event))
                except (ValueError, KeyError, FilmflowError) as exc:
                    self.problems.append(Problem(path, index, str(exc), raw))
        rows.sort(key=lambda row: row[:3])
        # Cross-machine decisions can have timestamps earlier than the intent or download.
        rows.sort(key=lambda row: row[4].get("type") in ("decision", "qa"))
        for _, path, index, raw, event in rows:
            try:
                self.apply(event)
            except (KeyError, TypeError, ValueError, FilmflowError) as exc:
                orphan_receipt = (event.get("type") in ("submitted", "assigned", "status") and event.get("task_id")
                                  and isinstance(event.get("take_id"), str) and event["take_id"] not in self.takes)
                self.problems.append(Problem(path, index, f"invalid event: {exc}", raw, not orphan_receipt))
        self._choose_decisions()

    def apply(self, event: dict) -> None:
        kind, machine, at = event["type"], event["machine"], event["at"]
        if kind == "claim":
            sid = identifier(event["shot"], "claimed shot ID")
            expiry = number(event["until"], "claim expiry")
            claims = self.claims.setdefault(sid, {})
            old = claims.get(machine)
            if old and old[1] > at:
                at = old[0]
            claims[machine] = (at, expiry)
            return
        if kind == "unclaim":
            self.claims.get(identifier(event["shot"], "claimed shot ID"), {}).pop(machine, None)
            return
        if kind == "note":
            string(event["why"], "note reason")
            return
        if kind == "quote":
            qid = identifier(event["quote_id"], "quote ID")
            if qid in self.quotes:
                raise FilmflowError("duplicate quote ID")
            if not isinstance(event["items"], list) or not event["items"]:
                raise FilmflowError("quote items must be a nonempty list")
            items = {}
            for item in event["items"]:
                tid = identifier(item["take"], "quote take ID")
                number(item["estimate"], "quote estimate")
                number(item["token_price"], "quote token price")
                string(item["resolution"], "quote resolution")
                if tid in items:
                    raise FilmflowError("quote includes a take twice")
                items[tid] = item
            self.quotes[qid] = Quote(qid, machine, at, items, string(event["currency"], "quote currency"))
            return
        tid = identifier(event["take_id"], "take ID")
        if kind == "intent":
            if tid in self.takes:
                raise FilmflowError("duplicate take ID")
            self.takes[tid] = self._intent(event)
            self.intents[tid] = event
            return
        if tid not in self.takes and kind in ("submitted", "assigned", "status") and event.get("task_id"):
            self._recover_orphan(event)
            if kind != "status":
                return
        take = self.take(tid)
        if kind not in ("decision", "qa") and take.machine != machine:
            raise FilmflowError("only the submitting machine may update a task")
        if kind == "posting" and take.status in ("rejected", "rate"):
            take.status, take.posted_at = "posting", at
        elif kind in ("rejected", "rate", "uncertain") and take.status == "posting":
            take.status = kind
            if kind == "uncertain":
                take.response_lost_at = at
        elif kind in ("submitted", "assigned") and take.status in UNKNOWN:
            self._bind_task(take, event["task_id"])
        elif kind == "assigned" and take.orphan:
            if event["task_id"] != take.task_id:
                raise FilmflowError(f"Orphan {tid} already records provider task {take.task_id}")
            take.orphan = False
        elif kind == "released" and (take.status in UNKNOWN or take.orphan):
            take.status = "released"
            take.orphan = False
        elif kind == "status" and take.task_id:
            status = event["status"]
            if status not in TASK_STATES or take.status not in ("queued", "running", status):
                raise FilmflowError("invalid provider status transition")
            created = optional_number(event.get("created_at"), "task creation time")
            expires = optional_number(event.get("expires_at"), "task expiry")
            tokens = event.get("tokens")
            if tokens is not None:
                take.tokens = integer(tokens, "completion tokens")
            take.status, take.created_at, take.expires_at = status, created, expires
        elif kind == "downloaded" and take.status == "succeeded":
            video = relative_path(self.root, event["video"], "video")
            image = event.get("last_frame")
            source = event.get("last_frame_source")
            if source not in (None, "provider", "extracted") or (source is None) != (image is None):
                raise FilmflowError("invalid last frame source")
            last_frame = relative_path(self.root, image, "last frame") if image is not None else None
            take.video, take.last_frame = video, last_frame
            take.last_frame_source = source
        elif kind == "qa" and take.status in ("succeeded", "released"):
            take.qa = relative_path(self.root, event["report"], "QA report")
        elif kind == "decision" and take.kind == "draft" and take.status in ("succeeded", "released"):
            if event["verdict"] not in VERDICTS:
                raise FilmflowError("invalid decision verdict")
            interval = event.get("range")
            if interval is not None:
                if not isinstance(interval, list) or len(interval) != 2 or event["verdict"] != "select":
                    raise FilmflowError("invalid selection range")
                start, end = (number(value, "range endpoint") for value in interval)
                if not start < end <= take.seconds:
                    raise FilmflowError("selection range falls outside the take")
            decision_id = event.get("decision_id")
            if decision_id is None:
                digest = hashlib.sha256(json.dumps(event, sort_keys=True).encode()).hexdigest()
                decision_id = f"legacy-{digest}"
            identifier(decision_id, "decision ID")
            if event.get("supersedes") is not None:
                identifier(event["supersedes"], "superseded decision ID")
            self.decisions.setdefault(tid, {})[decision_id] = {**event, "decision_id": decision_id}
        else:
            raise FilmflowError(f"unexpected {kind!r} event for take in state {take.status}")

    def _choose_decisions(self) -> None:
        winners = []
        for entries in self.decisions.values():
            superseded = {event.get("supersedes") for event in entries.values()}
            leaves = [event for key, event in entries.items() if key not in superseded]
            if leaves:
                winners.append(max(leaves, key=lambda event: (event["at"], event["decision_id"])))
        for index, event in enumerate(sorted(winners, key=lambda event: (event["at"], event["decision_id"])), 1):
            take = self.take(event["take_id"])
            take.decision, take.decision_index = event, index

    def _bind_task(self, take: Take, task_id: str) -> None:
        key = (take.scope, string(task_id, "provider task ID"))
        if key in self.tasks:
            raise FilmflowError("provider task ID already belongs to another take")
        self.tasks[key] = take.id
        take.task_id, take.status = task_id, "queued"

    def _recover_orphan(self, event: dict) -> None:
        tid = event["take_id"]
        snapshot = event.get("intent")
        if snapshot is None:
            # Older receipts only carry the local take ID and the provider task ID.
            prefix, version, attempt, _, _ = tid.rsplit("_", 4)
            matches = [shot for shot in self.shots.values() if f"T-{shot.id[:48]}" == prefix]
            if len(matches) != 1:
                raise FilmflowError(f"Cannot recover the shot for orphan take {tid}")
            shot = matches[0]
            adapter = self.adapter(shot.provider)
            cap = adapter.capabilities
            resolution = cap.initial_resolution
            price = adapter.price(resolution)
            snapshot = dict(event, shot=shot.id, provider=shot.provider, scope=adapter.scope, model=adapter.model,
                            kind="draft", mode=shot.mode, fingerprint="orphan", version=int(version[1:]),
                            attempt=int(attempt[1:]), seconds=shot.gen_seconds, ratio=shot.ratio, audio=shot.audio,
                            resolution=resolution, estimate=price.cost(shot.gen_seconds),
                            token_price=price.per_million_tokens, currency=self.config.currency,
                            end_pop_frames=cap.end_pop_frames, draft_lifetime_hours=cap.draft_lifetime_hours)
            if snapshot["attempt"] == 1:
                # An upgrade reuses its draft's version and starts at attempt one.
                upgrade = next(((quote, draft) for quote in reversed(self.quotes.values())
                                for draft in self.for_shot(shot.id)
                                if quote.machine == draft.machine == event["machine"]
                                and draft.version == snapshot["version"] and draft.id in quote.items), None)
                if upgrade:
                    quote, draft = upgrade
                    item = quote.items[draft.id]
                    snapshot.update(kind="final", from_draft=draft.id, quote_id=quote.id, model=draft.model,
                                    provider=draft.provider, scope=draft.scope, seconds=draft.seconds,
                                    mode=draft.mode, ratio=draft.ratio, audio=draft.audio,
                                    resolution=item["resolution"], token_price=item["token_price"],
                                    estimate=item["estimate"], draft_lifetime_hours=None)
        take = self._intent({**snapshot, "take_id": tid, "machine": event["machine"]}, orphan=True)
        self._bind_task(take, event["task_id"])
        self.takes[tid], self.intents[tid] = take, snapshot

    def _intent(self, event: dict, *, orphan: bool = False) -> Take:
        kind, mode = event["kind"], event["mode"]
        if kind not in ("draft", "final") or mode not in ("first", "first_last", "chain"):
            raise FilmflowError("invalid take kind or mode")
        draft, quote = event.get("from_draft"), event.get("quote_id")
        if kind == "final" and not orphan:
            if self.take(draft).machine != event["machine"] or self.quotes[quote].machine != event["machine"]:
                raise FilmflowError("invalid final ownership")
        if type(event["audio"]) is not bool:
            raise FilmflowError("audio must be a boolean")
        return Take(
            id=event["take_id"], shot=identifier(event["shot"], "shot ID"), machine=event["machine"],
            provider=identifier(event["provider"], "provider ID"), scope=string(event["scope"], "provider scope"),
            model=string(event["model"], "model"), kind=kind, mode=mode,
            fingerprint=string(event["fingerprint"], "input hash"), version=integer(event["version"], "version", 1),
            attempt=integer(event["attempt"], "take attempt", 1), seconds=number(event["seconds"], "duration", 0.001),
            ratio=string(event["ratio"], "ratio"), audio=event["audio"],
            resolution=string(event["resolution"], "resolution"), estimate=number(event["estimate"], "estimate"),
            token_price=number(event["token_price"], "token price"),
            end_pop_frames=integer(event["end_pop_frames"], "end pop frames"),
            draft_lifetime_hours=optional_number(event.get("draft_lifetime_hours"), "draft lifetime"),
            currency=string(event["currency"], "currency"),
            from_draft=draft, quote_id=quote, posted_at=event["at"], orphan=orphan,
            first_frame_hash=event.get("first_frame_hash"), content_hash=event.get("content_hash"))

    def record(self, kind: str, /, **data) -> None:
        event = {"type": kind, "at": now(), "machine": self.machine, **data}
        if kind in ("submitted", "assigned"):
            event["intent"] = self.intents[data["take_id"]]
        elif kind == "decision":
            latest = self.take(data["take_id"]).decision
            event.update(decision_id=uuid4().hex, supersedes=latest["decision_id"] if latest else None)
        self.apply(event)
        if kind == "decision":
            self._choose_decisions()
        append(self.own_log, event)

    def take(self, take_id: str) -> Take:
        try:
            return self.takes[take_id]
        except KeyError as exc:
            raise FilmflowError(f"Unknown take {take_id!r}") from exc

    def shot(self, shot_id: str) -> manifest.Shot:
        try:
            return self.shots[shot_id]
        except KeyError as exc:
            raise FilmflowError(f"Unknown shot {shot_id!r}") from exc

    def adapter(self, name: str) -> providers.Adapter:
        try:
            return self.adapters[name]
        except KeyError as exc:
            raise FilmflowError(f"Provider {name!r} from the event history is no longer configured") from exc

    def section(self, start: str | None, end: str | None) -> list[manifest.Shot]:
        ids = list(self.shots)
        first = ids.index(self.shot(start).id) if start else 0
        last = ids.index(self.shot(end).id) if end else len(ids) - 1
        if ids and first > last:
            raise FilmflowError("--from must precede --to in manifest order")
        return [self.shots[key] for key in ids[first:last + 1]]

    def for_shot(self, shot: str, kind: str = "draft") -> list[Take]:
        return [take for take in self.takes.values() if take.shot == shot and take.kind == kind]

    def selected(self, shot: str) -> Take | None:
        selected = (take for take in self.for_shot(shot)
                    if take.verdict == "select" and take.status == "succeeded" and not take.orphan)
        return max(selected, key=lambda take: take.decision_index, default=None)

    def orphan_for_shot(self, shot: str) -> Take | None:
        return next((take for take in self.takes.values() if take.shot == shot and take.orphan), None)

    def finals_for(self, draft: Take) -> list[Take]:
        return [take for take in self.for_shot(draft.shot, "final") if take.from_draft == draft.id]

    def in_flight(self, *, mine: bool = False) -> list[Take]:
        return [take for take in self.takes.values()
                if take.status in OPEN and (not mine or take.machine == self.machine)]

    def foreign_hold(self, shot: str) -> tuple[str, str] | None:
        active = next((take for take in self.for_shot(shot)
                       if take.machine != self.machine and take.status in OPEN), None)
        if active:
            return "take", f"{active.machine} has {active.id} in flight"
        live = [(at, machine) for machine, (at, expiry) in self.claims.get(shot, {}).items() if expiry > now()]
        if live:
            _, winner = min(live)
            if winner != self.machine:
                return "claim", f"{winner} holds an active claim"
        return None

    def conflicts(self) -> list[Path]:
        return sorted(set(self.config.runtime.rglob("*.sync-conflict-*"))
                      | set((self.root / "manifest.d").glob("*.sync-conflict-*"))
                      | {path for path in self.root.glob("*.sync-conflict-*")
                         if path.name.startswith(("manifest", "filmflow"))})

    def verify_writable(self, *, check_logs: bool = True) -> None:
        conflicts = self.conflicts()
        if conflicts:
            paths = ", ".join(str(path.relative_to(self.root)) for path in conflicts)
            raise FilmflowError(f"Sync conflicts must be resolved first: {paths}")
        if check_logs and self.problems:
            details = "; ".join(problem.describe() for problem in self.problems)
            raise FilmflowError(f"Event logs need repair before continuing: {details}")
        if any(take.currency != self.config.currency for take in self.takes.values()):
            raise FilmflowError("budget.currency differs from the event history")

    def repair(self) -> int:
        own = [problem for problem in self.problems if problem.path == self.own_log and problem.quarantinable]
        if not own:
            return 0
        bad = {problem.line for problem in own}
        quarantine = self.config.runtime / f"events.quarantine.{self.machine}.jsonl"
        for problem in own:
            append(quarantine, {"at": now(), "line": problem.line, "error": problem.message,
                                "raw": problem.raw.decode("utf-8", errors="replace")})
        temp = self.own_log.with_suffix(".repair")
        with temp.open("wb") as file:
            for index, raw in enumerate(self.own_log.read_bytes().splitlines(keepends=True), 1):
                if index not in bad:
                    file.write(raw)
            file.flush()
            os.fsync(file.fileno())
        temp.replace(self.own_log)
        self.reload()
        return len(own)
