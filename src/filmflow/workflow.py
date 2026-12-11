from __future__ import annotations

import json
import math
import time
from collections import deque
from dataclasses import dataclass
from uuid import uuid4

from PIL import Image

from . import events, money, preflight
from .config import FilmflowError
from .events import CLAIM_SECONDS, OPEN, UNKNOWN, State, Take
from .media import qa
from .media.probe import frame_bytes, probe, usable_frame_index
from .providers.base import ProviderError, Request, Task, image_mime

RATE_RETRIES = 5
MAX_RATE_WAIT = 120
SUBMISSION_WINDOW = 120


@dataclass(frozen=True)
class Job:
    shot: str
    provider: str
    request: Request
    estimate: float
    draft: str | None = None
    quote: str | None = None

    @property
    def fingerprint(self) -> str:
        return self.request.fingerprint(self.provider)


def display(job: Job, currency: str) -> None:
    print(f"{job.shot} · {job.provider} · estimated {job.estimate:.4f} {currency}")
    print(json.dumps(job.request.describe(), ensure_ascii=False, indent=2))


def _shot_entry(state: State, shot, job: Job | None = None, blocked: str | None = None) -> dict:
    if job is not None:
        model = job.request.model
        mode = job.request.mode
        seconds = job.request.seconds
        ratio = job.request.ratio
        audio = job.request.audio
        resolution = job.request.resolution
        estimate = job.estimate
        first = job.request.first.path if job.request.first else shot.first
        last = job.request.last.path if job.request.last else shot.last
    else:
        model = None
        resolution = None
        estimate = None
        try:
            adapter = state.adapter(shot.provider)
            model = adapter.model
            resolution = adapter.capabilities.initial_resolution
            estimate = adapter.price(resolution).cost(shot.gen_seconds)
        except FilmflowError:
            pass
        mode = shot.mode
        seconds = shot.gen_seconds
        ratio = shot.ratio
        audio = shot.audio
        first = shot.first
        last = shot.last
    return {
        "id": shot.id,
        "provider": shot.provider,
        "model": model,
        "mode": mode,
        "seconds": seconds,
        "ratio": ratio,
        "audio": audio,
        "resolution": resolution,
        "estimate": estimate,
        "first": first,
        "last": last,
        "prompt_path": shot.prompt,
        "blocked": blocked,
    }


def _take_entry(take: Take) -> dict:
    cost_status = money.cost_status(take)
    entry = {
        "take_id": take.id,
        "shot": take.shot,
        "kind": take.kind,
        "status": take.status,
        "charge": take.cost if cost_status == "settled" else 0.0,
        "reserved": take.cost if cost_status == "reserved" else 0.0,
        "video": take.video,
    }
    if take.from_draft is not None:
        entry["from_draft"] = take.from_draft
    return entry


def _take_totals(takes: list[dict]) -> dict:
    return {
        "total_charge": float(events.total(take["charge"] for take in takes)),
        "total_reserved": float(events.total(take["reserved"] for take in takes)),
        "takes": takes,
    }


def _draft_plan(state: State, args, *, show: bool) -> tuple[list[Job], list[dict], list[str]]:
    if args.ids and (args.start or args.end or args.next is not None):
        raise FilmflowError("Choose explicit shot IDs or --next/--from/--to")
    section = state.section(args.start, args.end)
    skipped: list[tuple] = []
    if args.ids:
        for sid in args.ids:
            state.shot(sid)
        shots = [shot for shot in section if shot.id in args.ids]
        if args.command == "run":
            expected = preflight.pending(state, section, len(shots), args.force, False)
            if shots != expected and not (args.why or "").strip():
                raise FilmflowError("Skipping production order requires --why TEXT")
    elif args.command == "preflight" and args.next is None:
        shots = [shot for shot in section if preflight.stages(state, shot)[0] in ("todo", "redo", "blocked")]
    else:
        if args.skip_blocked and args.command == "run" and not (args.why or "").strip():
            raise FilmflowError("--skip-blocked requires --why TEXT")
        shots = preflight.pending(state, section, args.next or 1, args.force, args.skip_blocked,
                                  report=print, blocked=None if show else skipped)
    if not shots and (args.command == "run" or args.next is not None):
        if not show and skipped and not getattr(args, "live", False):
            entries = [_shot_entry(state, shot, blocked=reason) for shot, reason in skipped]
            return [], entries, [f"No shots are ready for {args.command}"]
        raise FilmflowError(f"No shots are ready for {args.command}")
    jobs: list[Job] = []
    entries_by_id: dict[str, dict] = {}
    errors: list[str] = []
    for shot in shots:
        try:
            stage, reason = preflight.stages(state, shot)
            if stage not in ("todo", "redo"):
                raise FilmflowError(reason)
            hold = state.foreign_hold(shot.id)
            if hold and (hold[0] == "take" or not (args.force and args.ids)):
                raise FilmflowError(hold[1])
            card = preflight.prepare(state, shot)
            problem = None if args.force else preflight.redo_problem(state, shot, card.hash)
            if problem:
                raise FilmflowError(problem)
            for warning in card.warnings:
                print(f"Warning: {shot.id}: {warning}")
            job = Job(shot.id, shot.provider, card.request, card.estimate)
            jobs.append(job)
            if show:
                display(job, state.config.currency)
            else:
                entries_by_id[shot.id] = _shot_entry(state, shot, job=job)
        except FilmflowError as exc:
            errors.append(f"{shot.id}: {exc}")
            if not show:
                entries_by_id[shot.id] = _shot_entry(state, shot, blocked=str(exc))
    if show:
        return jobs, [], errors
    for shot, reason in skipped:
        entries_by_id.setdefault(shot.id, _shot_entry(state, shot, blocked=reason))
    entries = [entries_by_id[shot.id] for shot in section if shot.id in entries_by_id]
    return jobs, entries, errors


def drafts(state: State, args) -> list[Job]:
    jobs, _, errors = _draft_plan(state, args, show=True)
    if errors:
        raise FilmflowError("\n".join(errors))
    preflight.check_spend(state, (job.estimate for job in jobs), args.max_spend)
    return jobs


def preflight_json(state: State, args) -> tuple[int, dict]:
    jobs, entries, errors = _draft_plan(state, args, show=False)
    payload: dict = {
        "dry_run": True,
        "currency": state.config.currency,
        "total_estimate": float(events.total(job.estimate for job in jobs)),
        "shots": entries,
    }
    if errors:
        payload["error"] = "\n".join(errors)
        return 1, payload
    preflight.check_spend(state, (job.estimate for job in jobs), args.max_spend)
    return 0, payload


def _execute_run(state: State, args, jobs: list[Job]) -> tuple[int, list[str]]:
    if (args.why or "").strip():
        state.record("note", shots=[job.shot for job in jobs], why=args.why.strip())
    for job in jobs:
        state.record("claim", shot=job.shot, until=events.now() + CLAIM_SECONDS)
    run_ids: list[str] = []
    try:
        code = drive(state, jobs, args.max_spend, args.force, bool(args.force and args.ids), run_ids=run_ids)
    finally:
        for job in jobs:
            state.record("unclaim", shot=job.shot)
    return code, run_ids


def run(state: State, args) -> int:
    jobs = drafts(state, args)
    if not args.live:
        print("Dry run: no requests sent. Use --live to submit.")
        return 0
    code, _ = _execute_run(state, args, jobs)
    return code


def run_json(state: State, args) -> tuple[int, dict]:
    if not args.live:
        return preflight_json(state, args)
    jobs, _, errors = _draft_plan(state, args, show=False)
    if errors:
        raise FilmflowError("\n".join(errors))
    preflight.check_spend(state, (job.estimate for job in jobs), args.max_spend)
    code, run_ids = _execute_run(state, args, jobs)
    takes = [_take_entry(state.take(tid)) for tid in run_ids]
    return code, {
        "dry_run": False,
        "currency": state.config.currency,
        **_take_totals(takes),
    }


def _promote_jobs(state: State, args, *, show: bool) -> tuple[events.Quote, list[Job]]:
    quote = money.validate_quote(state, args.quote)
    if show:
        money.show_quote(state, quote)
    jobs = []
    for tid in quote.items:
        used = any(take.quote_id == quote.id and take.from_draft == tid and
                   (take.status in OPEN or take.task_id) for take in state.takes.values())
        if used:
            print(f"Skipping {tid}: quote item was already submitted or needs reconciliation")
            continue
        draft, request, estimate = money.quoted_request(state, quote, tid)
        job = Job(draft.shot, draft.provider, request, estimate, tid, quote.id)
        jobs.append(job)
        if show:
            display(job, state.config.currency)
    preflight.check_spend(state, (job.estimate for job in jobs), args.max_spend)
    return quote, jobs


def promote(state: State, args) -> int:
    _, jobs = _promote_jobs(state, args, show=True)
    if not (args.live and args.yes):
        print("Dry run: no requests sent. Approve the quote with --live --yes to submit.")
        return 0
    return drive(state, jobs, args.max_spend)


def promote_json(state: State, args) -> tuple[int, dict]:
    quote, jobs = _promote_jobs(state, args, show=False)
    if not (args.live and args.yes):
        shots = [
            {
                "id": job.shot,
                "from_draft": job.draft,
                "provider": job.provider,
                "model": job.request.model,
                "mode": job.request.mode,
                "seconds": job.request.seconds,
                "ratio": job.request.ratio,
                "audio": job.request.audio,
                "resolution": job.request.resolution,
                "estimate": job.estimate,
                "blocked": None,
            }
            for job in jobs
        ]
        return 0, {
            "dry_run": True,
            "quote_id": quote.id,
            "currency": state.config.currency,
            "total_estimate": float(events.total(job.estimate for job in jobs)),
            "shots": shots,
        }
    run_ids: list[str] = []
    code = drive(state, jobs, args.max_spend, run_ids=run_ids)
    takes = [_take_entry(state.take(tid)) for tid in run_ids]
    return code, {
        "dry_run": False,
        "quote_id": quote.id,
        "currency": state.config.currency,
        **_take_totals(takes),
    }


def _guard(state: State, job: Job, take_id: str | None, run_ids: list[str], cap: float | None,
           force: bool, force_claim: bool) -> None:
    state.reload()
    state.verify_writable()
    if job.draft:
        quote = money.validate_quote(state, job.quote)
        _, request, estimate = money.quoted_request(state, quote, job.draft, ignore=take_id)
    else:
        shot = state.shot(job.shot)
        hold = state.foreign_hold(shot.id)
        if hold and (hold[0] == "take" or not force_claim):
            raise FilmflowError(hold[1])
        stage, reason = preflight.stages(state, shot, ignore=take_id)
        if stage not in ("todo", "redo"):
            raise FilmflowError(reason)
        card = preflight.prepare(state, shot)
        if card.hash != job.fingerprint:
            raise FilmflowError("Generation inputs changed while the shot was queued")
        problem = None if force else preflight.redo_problem(state, shot, card.hash)
        if problem:
            raise FilmflowError(problem)
        request, estimate = card.request, card.estimate
    if request.fingerprint(job.provider) != job.fingerprint or estimate != job.estimate:
        raise FilmflowError("Provider request or price changed while the shot was queued")
    preflight.check_spend(state, [estimate], cap,
                          (state.take(tid).cost for tid in run_ids if tid != take_id), ignore=take_id)


def _intent(state: State, job: Job) -> str:
    request = job.request
    adapter = state.adapter(job.provider)
    older = state.for_shot(job.shot)
    source = state.take(job.draft) if job.draft else None
    same = [take for take in older if take.fingerprint == job.fingerprint]
    version = source.version if source else (same[0].version if same else max((t.version for t in older), default=0) + 1)
    attempt = 1 + max((take.attempt for take in same), default=0)
    tid = f"T-{job.shot[:48]}_v{version:02d}_t{attempt:02d}_{state.machine}_{uuid4().hex[:12]}"
    state.record("intent", take_id=tid, shot=job.shot, kind="final" if source else "draft",
                 model=request.model, provider=job.provider, scope=adapter.scope, mode=request.mode,
                 fingerprint=job.fingerprint, version=version, attempt=attempt,
                 first_frame_hash=request.first_frame_hash, content_hash=request.content_hash,
                 seconds=request.seconds, ratio=request.ratio, audio=request.audio, resolution=request.resolution,
                 estimate=job.estimate, token_price=adapter.price(request.resolution).per_million_tokens,
                 end_pop_frames=adapter.capabilities.end_pop_frames,
                 draft_lifetime_hours=None if source else adapter.capabilities.draft_lifetime_hours,
                 currency=state.config.currency, from_draft=job.draft, quote_id=job.quote)
    return tid


def submit(state: State, job: Job, run_ids: list[str], cap: float | None, force: bool, force_claim: bool) -> bool:
    take_id = None
    filters, rates = state.config.filter_resubmits, RATE_RETRIES
    while True:
        with events.locked(state.config):
            try:
                _guard(state, job, take_id, run_ids, cap, force, force_claim)
            except FilmflowError as exc:
                print(f"Skipping {job.shot}: {exc}")
                return False
            adapter = state.adapter(job.provider)
            if take_id is None:
                take_id = _intent(state, job)
                run_ids.append(take_id)
            else:
                state.record("posting", take_id=take_id)
            try:
                task_id = adapter.submit(job.request)
            except ProviderError as exc:
                failure = exc
                category = exc.category
                event = category if category in ("rate", "uncertain") else "rejected"
                state.record(event, take_id=take_id, category=category, error=str(exc))
            else:
                state.record("submitted", take_id=take_id, task_id=task_id)
                print(f"{take_id}: submitted as {task_id}")
                return True
        if category == "uncertain":
            print(f"{take_id}: response lost; checking the task list")
            return reconcile(state, state.take(take_id))
        if category == "filter_image" and filters and job.draft is None:
            filters -= 1
            print(f"{take_id}: image rejected; retrying the same request ({filters} retries remain after this one)")
            time.sleep(min(2, adapter.poll_interval))
        elif category == "rate" and rates:
            rates -= 1
            wait = min(MAX_RATE_WAIT, failure.retry_after if failure.retry_after is not None else 20)
            print(f"{take_id}: rate limited; retrying in {wait:g}s")
            time.sleep(wait)
        elif category == "auth_or_balance":
            raise FilmflowError(f"{failure}. Run stopped; use resume for accepted tasks.") from None
        else:
            print(f"{take_id}: stopped ({category}): {failure}")
            return False


def _reconcile_hold(state: State, take: Take) -> str | None:
    if any(log != state.own_log for log in state.logs):
        return "another machine has event history"
    if any(other.id != take.id and other.scope == take.scope and other.status in UNKNOWN
           for other in state.in_flight()):
        return "multiple submissions lack a confirmed response"
    return None


def _request_match(take: Take, task: Task) -> tuple[bool, bool]:
    fields = ((take.model, task.model), (take.seconds, task.seconds),
              (take.resolution, task.resolution.lower() if task.resolution is not None else None),
              (take.ratio, task.ratio), (take.audio, task.audio), (take.mode, task.mode))
    hashes = [(expected, actual) for expected, actual in
              ((take.first_frame_hash, task.first_frame_hash), (take.content_hash, task.content_hash))
              if expected is not None and actual is not None]
    if any(actual is not None and expected != actual for expected, actual in (*fields, *hashes)):
        return False, False
    return True, bool(hashes) and all(actual is not None for _, actual in fields)


def reconcile(state: State, take: Take) -> bool:
    state.reload()
    state.verify_writable()
    take = state.take(take.id)
    reason = _reconcile_hold(state, take)
    if reason is None:
        try:
            adapter = state.adapter(take.provider)
            if adapter.scope != take.scope or adapter.model != take.model:
                raise FilmflowError("provider configuration changed")
            since = math.floor(take.posted_at)
            until = math.ceil(take.response_lost_at or (take.posted_at + SUBMISSION_WINDOW))
            listed = adapter.list_recent(since)
            state.reload()
            state.verify_writable()
            reason = _reconcile_hold(state, take)
            if reason is None:
                possible = []
                for task in listed:
                    if since <= task.created_at <= until and (take.scope, task.id) not in state.tasks:
                        matches, complete = _request_match(take, task)
                        if matches:
                            possible.append((task, complete))
                if len(possible) == 1:
                    task, complete = possible[0]
                    if complete:
                        state.record("assigned", take_id=take.id, task_id=task.id, how="listing")
                        print(f"{take.id}: reconciled to {task.id}")
                        return True
                    reason = "the possible match is missing request metadata"
                else:
                    reason = f"{len(possible)} matching unclaimed tasks"
        except FilmflowError as exc:
            reason = str(exc)
    print(f"{take.id}: uncertain ({reason}). Verify with the provider, then use "
          f"resume --assign {take.id} TASK or resume --release {take.id}.")
    return False


def _needs_video(state: State, take: Take) -> bool:
    return take.video is None or not (state.root / take.video).is_file()


def _needs_frame(state: State, take: Take) -> bool:
    return take.last_frame is None or not (state.root / take.last_frame).is_file()


def fetch(state: State, take: Take, task) -> bool:
    folder = state.config.runtime / ("takes" if take.kind == "draft" else "finals")
    folder.mkdir(parents=True, exist_ok=True)
    video = folder / f"{take.id}.mp4"
    adapter = state.adapter(take.provider)
    if _needs_video(state, take):
        if not task.video:
            raise FilmflowError(f"{take.id}: provider did not return a video URL")
        part = video.with_suffix(".part")
        try:
            adapter.download(task.video, part)
            probe(part)
            part.replace(video)
        finally:
            part.unlink(missing_ok=True)
        state.record("downloaded", take_id=take.id, video=video.relative_to(state.root).as_posix(),
                     last_frame=take.last_frame, last_frame_source=take.last_frame_source)
    if not _needs_frame(state, take):
        return True
    video = state.root / take.video
    frame = folder / f"{take.id}_last.part"
    source = "provider"
    try:
        mime = None
        if task.last_frame:
            try:
                adapter.download(task.last_frame, frame)
                with Image.open(frame) as image:
                    image.verify()
                mime = image_mime(frame.read_bytes()[:16])
            except (OSError, FilmflowError, Image.DecompressionBombError, SyntaxError, ValueError) as exc:
                print(f"Warning: {take.id}: provider last frame is unavailable or damaged ({exc})")
        if mime is None:
            source = "extracted"
            print(f"Warning: {take.id}: extracting a last frame locally")
            frame.write_bytes(frame_bytes(video, index=usable_frame_index(video)))
            mime = "image/png"
        extension = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}[mime]
        image = frame.with_suffix(f".{extension}")
        frame.replace(image)
        state.record("downloaded", take_id=take.id, video=take.video,
                     last_frame=image.relative_to(state.root).as_posix(), last_frame_source=source)
    finally:
        frame.unlink(missing_ok=True)
    return True


def inspect_task(state: State, take: Take) -> bool:
    adapter = state.adapter(take.provider)
    if adapter.scope != take.scope:
        raise FilmflowError(f"{take.id}: provider configuration changed")
    task = adapter.poll(take.task_id)
    if task.id != take.task_id:
        raise FilmflowError(f"{take.id}: provider returned a different task ID")
    if take.status in ("queued", "running"):
        state.record("status", take_id=take.id, status=task.status, created_at=task.created_at,
                     expires_at=task.expires_at, tokens=task.tokens)
        if task.status not in ("queued", "running"):
            print(f"{take.id}: {task.status}")
            if take.tokens is not None and events.total([take.cost]) * 10 > events.total([take.estimate]) * 11:
                print(f"Warning: {take.id}: actual cost {take.cost:.4f} {take.currency} exceeds estimate "
                      f"{take.estimate:.4f} {take.currency} by more than 10%")
    if take.status == "succeeded":
        ready = True
        try:
            fetch(state, take, task)
        except (FilmflowError, OSError) as exc:
            print(f"Warning: {take.id}: download incomplete ({exc}); retry with resume")
            ready = False
        if take.qa is None and take.video and take.shot in state.shots:
            try:
                qa.run(state, take)
            except (FilmflowError, OSError, ValueError) as exc:
                print(f"Warning: {take.id}: QA could not finish ({exc})")
        return ready
    return take.status in OPEN


def drive(state: State, jobs: list[Job], cap: float | None, force: bool = False, force_claim: bool = False,
          *, run_ids: list[str] | None = None) -> int:
    state.reload()
    state.verify_writable()
    for take in state.in_flight(mine=True):
        if take.status in UNKNOWN:
            reconcile(state, take)
    pending = deque(jobs)
    if run_ids is None:
        run_ids = []
    stalled: set[str] = set()
    problem = False
    while True:
        while pending:
            adapter = state.adapter(pending[0].provider)
            slots = sum(take.scope == adapter.scope for take in state.in_flight(mine=True))
            if slots >= adapter.capabilities.max_in_flight:
                break
            problem |= not submit(state, pending.popleft(), run_ids, cap, force, force_claim)
        pollable = [take for take in state.in_flight(mine=True)
                    if take.task_id and not take.orphan and take.id not in stalled]
        if not pollable:
            break
        time.sleep(max(state.adapter(take.provider).poll_interval for take in pollable))
        for take in pollable:
            try:
                problem |= not inspect_task(state, take)
            except (FilmflowError, OSError) as exc:
                if isinstance(exc, ProviderError) and exc.category == "rate":
                    time.sleep(min(MAX_RATE_WAIT, exc.retry_after if exc.retry_after is not None else 20))
                stalled.add(take.id)
                print(f"{take.id}: polling paused ({exc}); retry with resume")
            if pending and take.status not in OPEN:
                try:
                    preflight.check_spend(state, (), cap, (state.take(tid).cost for tid in run_ids))
                except FilmflowError as exc:
                    print(f"Stopping submissions: {exc}")
                    pending.clear()
                    problem = True
    if pending:
        print(f"{len(pending)} requests held by the in-flight limit. Resolve open tasks with resume.")
    return int(bool(problem or pending or state.in_flight(mine=True)))


def resume_json(state: State, args) -> tuple[int, dict]:
    repaired = 0
    if args.repair:
        repaired = state.repair()
        print(f"Quarantined {repaired} corrupt event lines from {state.machine}")
    state.verify_writable()
    manual = ([args.assign[0]] if args.assign else []) + args.release
    if len(set(manual)) != len(manual):
        raise FilmflowError("Each take may be assigned or released once")
    for tid in manual:
        take = state.take(tid)
        if take.machine != state.machine or (take.status not in UNKNOWN and not take.orphan):
            raise FilmflowError(f"{tid} is not an uncertain or orphan take owned by this machine")
    touched: list[str] = []

    def track(tid: str) -> None:
        if tid not in touched:
            touched.append(tid)

    if args.assign:
        tid, task_id = args.assign
        state.record("assigned", take_id=tid, task_id=task_id, how="manual")
        track(tid)
    for tid in args.release:
        state.record("released", take_id=tid)
        track(tid)
    ready = True
    for take in list(state.takes.values()):
        if take.machine != state.machine or take.status != "succeeded" or take.orphan:
            continue
        if _needs_video(state, take) or _needs_frame(state, take):
            track(take.id)
            try:
                ready &= inspect_task(state, take)
            except (FilmflowError, OSError) as exc:
                print(f"{take.id}: recovery paused ({exc})")
                ready = False
    for take in state.in_flight(mine=True):
        track(take.id)
    code = drive(state, [], None) or int(not ready)
    takes = [state.take(tid) for tid in touched if tid in state.takes]
    return code, {
        "repaired": repaired,
        **_take_totals([{**_take_entry(take), "orphan": take.orphan} for take in takes]),
        "in_flight": len(state.in_flight(mine=True)),
    }


def resume(state: State, args) -> int:
    code, _ = resume_json(state, args)
    return code
