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


def iso_timestamp(epoch: float | None) -> str | None:
    return datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if epoch is not None else None


def decide(state: State, take_id: str, verdict: str, interval: str | None, reason: str | None,
           *, quiet: bool = False) -> dict:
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
    clean_reason = reason or ""
    state.record("decision", take_id=take.id, verdict=verdict, range=selected_range, reason=clean_reason)
    if not quiet:
        print(f"{take.id}: {verdict}")
    return {
        "take_id": take.id,
        "shot": take.shot,
        "verdict": verdict,
        "range": selected_range,
        "reason": clean_reason,
    }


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


def quote_data(state: State, quote: Quote) -> dict:
    items = []
    for tid, item in quote.items.items():
        draft = state.take(tid)
        items.append({
            "shot": draft.shot,
            "take_id": tid,
            "resolution": item["resolution"],
            "seconds": draft.seconds,
            "estimate": item["estimate"],
            "draft_expiry": iso_timestamp(draft.expiry),
        })
    return {
        "quote_id": quote.id,
        "currency": quote.currency,
        "valid_until": iso_timestamp(quote.at + QUOTE_HOURS * 3600),
        "total_estimate": float(total(item["estimate"] for item in quote.items.values())),
        "items": items,
    }


def show_quote(state: State, quote: Quote) -> None:
    print(f"Quote {quote.id} · valid until {timestamp(quote.at + QUOTE_HOURS * 3600)}")
    for tid, item in quote.items.items():
        draft = state.take(tid)
        print(f"{draft.shot}  {tid}  {item['resolution']}  {draft.seconds:g}s  "
              f"{item['estimate']:.4f} {quote.currency}  draft expiry {timestamp(draft.expiry)}")
    print(f"Total: {total(item['estimate'] for item in quote.items.values()):.4f} {quote.currency}")


def cost_status(take: Take) -> str | None:
    if take.status in OPEN:
        return "reserved"
    if take.task_id:
        return "settled"
    return None


def _ledger_summary(state: State) -> dict:
    by_day = defaultdict(list)
    settled = defaultdict(list)
    reserved = []
    estimated = []
    for take in state.takes.values():
        status = cost_status(take)
        if status == "reserved":
            reserved.append(take.cost)
        elif status == "settled":
            settled[take.kind].append(take.cost)
            if take.tokens is None:
                estimated.append(take.cost)
            date = datetime.fromtimestamp(take.created_at or take.posted_at, timezone.utc).date()
            by_day[date].append(take.cost)
    paid = total(value for values in settled.values() for value in values)
    held = total(reserved)
    return {
        "currency": state.config.currency,
        "total": total([state.config.total]),
        "per_run_max": total([state.config.per_run_max]),
        "drafts": total(settled["draft"]),
        "finals": total(settled["final"]),
        "settled": paid,
        "estimated": total(estimated),
        "reserved": held,
        "remaining": total([state.config.total]) - paid - held,
        "by_day": {day: total(by_day[day]) for day in sorted(by_day)},
    }


def ledger_data(state: State) -> dict:
    summary = _ledger_summary(state)
    return {
        "currency": summary["currency"],
        "total": float(summary["total"]),
        "per_run_max": float(summary["per_run_max"]),
        "drafts": float(summary["drafts"]),
        "finals": float(summary["finals"]),
        "settled": float(summary["settled"]),
        "estimated": float(summary["estimated"]),
        "reserved": float(summary["reserved"]),
        "remaining": float(summary["remaining"]),
        "by_day": {str(day): float(amount) for day, amount in summary["by_day"].items()},
    }


def ledger(state: State) -> None:
    summary = _ledger_summary(state)
    currency = summary["currency"]
    for day, amount in summary["by_day"].items():
        print(f"{day}  {amount:.4f} {currency}")
    print(f"Drafts: {summary['drafts']:.4f} {currency}")
    print(f"Finals: {summary['finals']:.4f} {currency}")
    print(f"Settled: {summary['settled']:.4f} {currency}")
    if summary["estimated"]:
        print(f"Settled costs awaiting usage data: {summary['estimated']:.4f} {currency} estimated")
    print(f"Reserved: {summary['reserved']:.4f} {currency}")
    print(f"Remaining: {summary['remaining']:.4f} {currency}")


def _due_rows(state: State) -> list[tuple[float, Take, float, str]]:
    rows = []
    for shot in state.shots.values():
        selected = state.selected(shot.id)
        for take in state.for_shot(shot.id):
            if (take.status == "succeeded" and take.expiry is not None
                    and (take is selected or take.verdict is None)
                    and not any(final.status == "succeeded" for final in state.finals_for(take))):
                rows.append((take.expiry, take.id, take))
    now_ts = events.now()
    result = []
    for expiry, _, take in sorted(rows, key=lambda row: (row[0], row[1])):
        hours = (expiry - now_ts) / 3600
        level = "expired" if hours <= 0 else next((f"≤{band}h" for band in (24, 48, 72) if hours <= band), "scheduled")
        result.append((expiry, take, hours, level))
    return result


def due_data(state: State) -> dict:
    return {
        "takes": [
            {
                "take_id": take.id,
                "shot": take.shot,
                "verdict": take.verdict,
                "expiry": iso_timestamp(expiry),
                "hours_remaining": round(hours, 2),
                "level": level,
            }
            for expiry, take, hours, level in _due_rows(state)
        ]
    }


def due(state: State) -> None:
    rows = _due_rows(state)
    if not rows:
        print("No selected or reviewable drafts with an expiry")
    for expiry, take, _, level in rows:
        print(f"{take.id}  {timestamp(expiry)}  {level}")


def _status_rows(state: State):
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
        yield shot, stage, reason, takes, last, draft, total(take.cost for take in takes)


def status_data(state: State, full: bool) -> dict:
    shots = []
    for shot, stage, reason, takes, last, draft, cost in _status_rows(state):
        entry = {
            "id": shot.id,
            "status": stage,
            "reason": reason,
            "take_count": len(takes),
            "latest_take_id": last.id if last else None,
            "cost": float(cost),
            "currency": state.config.currency,
            "draft_expiry": iso_timestamp(draft.expiry) if draft else None,
        }
        if full:
            entry["takes"] = [
                {
                    "id": take.id,
                    "kind": take.kind,
                    "status": take.status,
                    "verdict": take.verdict,
                    "cost": take.cost,
                    "orphan": take.orphan,
                    "video": take.video,
                }
                for take in takes
            ]
        shots.append(entry)
    return {"machine": state.machine, "shots": shots}


def status(state: State, full: bool) -> None:
    print("Shot  Status  Takes  Latest  Cost  Draft expiry")
    for shot, stage, reason, takes, last, draft, cost in _status_rows(state):
        print(f"{shot.id}  {stage}  {len(takes)}  {last.id if last else '—'}  "
              f"{cost:.4f} {state.config.currency}  {timestamp(draft.expiry if draft else None)}")
        for take in takes:
            if take.orphan:
                print(f"  blocked: orphan take {take.id}, run resume --assign/--release")
        if full:
            if not any(take.orphan for take in takes):
                print(f"  {reason}")
            for take in takes:
                print(f"  {take.id}  {take.kind}  {take.status}  {take.verdict or '—'}")
    print(f"Machine: {state.machine}")
