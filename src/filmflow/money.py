from __future__ import annotations

import re
from collections import defaultdict
from datetime import datetime, timezone
from uuid import uuid4

from . import events, preflight
from .config import FilmflowError
from .events import OPEN, Quote, State, Take, total
from .providers.base import Request

QUOTE_HOURS = 24
MIN_DRAFT_HOURS = 1
RANGE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)")


def timestamp(epoch: float | None) -> str:
    return datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%d %H:%M UTC") if epoch is not None else "—"


def decide(state: State, take_id: str, verdict: str, interval: str | None, reason: str | None) -> None:
    take = state.take(take_id)
    if take.kind != "draft" or take.status != "succeeded" or take.orphan:
        raise FilmflowError("Only successful drafts can receive a decision")
    selected_range = None
    if interval is not None:
        match = RANGE_RE.fullmatch(interval)
        if verdict != "select" or match is None:
            raise FilmflowError("--range A-B is allowed only with select")
        selected_range = [float(value) for value in match.groups()]
        if not 0 <= selected_range[0] < selected_range[1] <= take.seconds:
            raise FilmflowError(f"Selection range must fit within 0–{take.seconds:g}s")
    state.record("decision", take_id=take.id, verdict=verdict, range=selected_range, reason=reason or "")
    print(f"{take.id}: {verdict}")


def upgrade_request(state: State, draft: Take) -> Request:
    adapter = state.adapter(draft.provider)
    cap = adapter.capabilities
    if cap.final_resolution is None:
        raise FilmflowError(f"{draft.provider} does not support upgrading drafts")
    if adapter.model != draft.model or adapter.scope != draft.scope:
        raise FilmflowError(f"Provider configuration changed for {draft.id}")
    if draft.expiry is not None and draft.expiry - events.now() < MIN_DRAFT_HOURS * 3600:
        raise FilmflowError(f"{draft.id} is expired or expires in less than one hour")
    return Request(draft.model, draft.mode, draft.seconds, draft.ratio, draft.audio, cap.final_resolution,
                   draft_task=draft.task_id)


def make_quote(state: State, ids: list[str], all_selected: bool) -> Quote:
    if bool(ids) == all_selected:
        raise FilmflowError("Specify shot IDs or --all-selected")
    for sid in ids:
        state.shot(sid)
    items = []
    for sid in state.shots:
        if ids and sid not in ids:
            continue
        draft = state.selected(sid)
        if not draft:
            if ids:
                print(f"{sid}: no selected draft")
            continue
        try:
            if state.orphan_for_shot(sid):
                raise FilmflowError("Orphan take, run resume --assign/--release")
            if draft.machine != state.machine:
                raise FilmflowError(f"{draft.id} must be quoted on {draft.machine}")
            if any(take.status in OPEN | {"succeeded"} for take in state.finals_for(draft)):
                raise FilmflowError(f"{draft.id} already has an upgrade in flight or ready")
            request = upgrade_request(state, draft)
            price = state.adapter(draft.provider).price(request.resolution)
            items.append({"take": draft.id, "resolution": request.resolution,
                          "estimate": price.cost(request.seconds), "token_price": price.per_million_tokens})
        except FilmflowError as exc:
            print(f"Skipping {sid}: {exc}")
    if not items:
        raise FilmflowError("No selected drafts are eligible for a quote")
    qid = f"Q-{state.machine}-{uuid4().hex[:16]}"
    state.record("quote", quote_id=qid, items=items, currency=state.config.currency)
    return state.quotes[qid]


def validate_quote(state: State, qid: str) -> Quote:
    quote = state.quotes.get(qid)
    if quote is None:
        raise FilmflowError(f"Unknown quote {qid!r}")
    if quote.machine != state.machine:
        raise FilmflowError(f"Quote belongs to {quote.machine}")
    if events.now() - quote.at >= QUOTE_HOURS * 3600:
        raise FilmflowError("Quote expired; request a new quote")
    if quote.currency != state.config.currency:
        raise FilmflowError("Quote currency differs from budget.currency")
    return quote


def quoted_request(state: State, quote: Quote, draft_id: str, ignore: str | None = None) -> tuple[Take, Request, float]:
    draft = state.take(draft_id)
    if state.orphan_for_shot(draft.shot):
        raise FilmflowError(f"{draft.shot}: orphan take, run resume --assign/--release")
    selected = state.selected(draft.shot)
    if draft.shot not in state.shots or selected is not draft:
        raise FilmflowError(f"{draft_id} is no longer the selected draft")
    if draft.machine != state.machine:
        raise FilmflowError(f"{draft.id} must be upgraded on {draft.machine}")
    for final in state.finals_for(draft):
        if final.id == ignore:
            continue
        if final.status in OPEN | {"succeeded"}:
            raise FilmflowError(f"{draft.id} already has an upgrade in flight or ready")
        if final.task_id and final.quote_id == quote.id:
            raise FilmflowError(f"Quote already paid for an upgrade of {draft.id}; request a new quote")
    request = upgrade_request(state, draft)
    price = state.adapter(draft.provider).price(request.resolution)
    estimate = price.cost(request.seconds)
    item = quote.items[draft_id]
    if (request.resolution != item["resolution"] or estimate != item["estimate"]
            or price.per_million_tokens != item["token_price"]):
        raise FilmflowError(f"Upgrade pricing or resolution changed for {draft.id}; request a new quote")
    return draft, request, estimate


def show_quote(state: State, quote: Quote) -> None:
    print(f"Quote {quote.id} · valid until {timestamp(quote.at + QUOTE_HOURS * 3600)}")
    for tid, item in quote.items.items():
        draft = state.take(tid)
        print(f"{draft.shot}  {tid}  {item['resolution']}  {draft.seconds:g}s  "
              f"{item['estimate']:.4f} {quote.currency}  draft expiry {timestamp(draft.expiry)}")
    print(f"Total: {total(item['estimate'] for item in quote.items.values()):.4f} {quote.currency}")


def ledger(state: State) -> None:
    by_day = defaultdict(list)
    settled = defaultdict(list)
    reserved = []
    estimated = []
    for take in state.takes.values():
        if take.status in OPEN:
            reserved.append(take.cost)
        elif take.task_id:
            settled[take.kind].append(take.cost)
            if take.tokens is None:
                estimated.append(take.cost)
            date = datetime.fromtimestamp(take.created_at or take.posted_at, timezone.utc).date()
            by_day[date].append(take.cost)
    currency = state.config.currency
    for day in sorted(by_day):
        print(f"{day}  {total(by_day[day]):.4f} {currency}")
    paid = total(value for values in settled.values() for value in values)
    held = total(reserved)
    print(f"Drafts: {total(settled['draft']):.4f} {currency}")
    print(f"Finals: {total(settled['final']):.4f} {currency}")
    print(f"Settled: {paid:.4f} {currency}")
    if total(estimated):
        print(f"Settled costs awaiting usage data: {total(estimated):.4f} {currency} estimated")
    print(f"Reserved: {held:.4f} {currency}")
    print(f"Remaining: {total([state.config.total]) - paid - held:.4f} {currency}")


def due(state: State) -> None:
    rows = []
    for shot in state.shots.values():
        selected = state.selected(shot.id)
        for take in state.for_shot(shot.id):
            if (take.status == "succeeded" and take.expiry is not None
                    and (take is selected or take.verdict is None)
                    and not any(final.status == "succeeded" for final in state.finals_for(take))):
                rows.append((take.expiry, take.id))
    if not rows:
        print("No selected or reviewable drafts with an expiry")
    for expiry, tid in sorted(rows):
        hours = (expiry - events.now()) / 3600
        level = "expired" if hours <= 0 else next((f"≤{band}h" for band in (24, 48, 72) if hours <= band), "scheduled")
        print(f"{tid}  {timestamp(expiry)}  {level}")


def status(state: State, full: bool) -> None:
    print("Shot  Status  Takes  Latest  Cost  Draft expiry")
    for shot in state.shots.values():
        stage, reason = preflight.stages(state, shot)
        if stage in ("todo", "redo"):
            blocked = preflight.redo_problem(state, shot)
            hold = state.foreign_hold(shot.id)
            if blocked:
                stage, reason = "blocked", blocked
            elif hold:
                stage, reason = "claimed", hold[1]
        takes = [take for take in state.takes.values() if take.shot == shot.id]
        last = takes[-1] if takes else None
        draft = state.selected(shot.id) or next((take for take in reversed(takes) if take.kind == "draft"), None)
        print(f"{shot.id}  {stage}  {len(takes)}  {last.id if last else '—'}  "
              f"{total(take.cost for take in takes):.4f} {state.config.currency}  {timestamp(draft.expiry if draft else None)}")
        for take in takes:
            if take.orphan:
                print(f"  blocked: orphan take {take.id}, run resume --assign/--release")
        if full:
            if not any(take.orphan for take in takes):
                print(f"  {reason}")
            for take in takes:
                print(f"  {take.id}  {take.kind}  {take.status}  {take.verdict or '—'}")
    print(f"Machine: {state.machine}")
