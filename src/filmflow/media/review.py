from __future__ import annotations

import html
import json
import os
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4

from .. import money, preflight
from ..events import State, Take, total


def _text(value) -> str:
    return html.escape(str(value), quote=True)


def _href(path: Path, directory: Path) -> str:
    return _text(quote(Path(os.path.relpath(path, directory)).as_posix()))


def _asset(state: State, directory: Path, path: str | None) -> str | None:
    return _href(state.root / path, directory) if path and (state.root / path).is_file() else None


def _card(state: State, directory: Path, take: Take) -> str:
    video = _asset(state, directory, take.video)
    player = f'<video controls preload="metadata" src="{video}"></video>' if video else "<p>Video unavailable</p>"
    commands = "".join(f'<li><code>filmflow decide {take.id} {verdict}</code></li>'
                       for verdict in ("select", "redo", "post", "reject"))
    warnings = "<p>QA report unavailable</p>"
    sheet = ""
    if take.qa and (state.root / take.qa).is_file():
        data = json.loads((state.root / take.qa).read_text(encoding="utf-8"))
        items = "".join(f"<li>{_text(flag['message'])}</li>" for flag in data["warnings"])
        warnings = f'<ul class="warn">{items}</ul>' if items else "<p>QA completed with no warnings</p>"
        target = _asset(state, directory, data["sheet"])
        if target:
            sheet = f'<a href="{target}"><img src="{target}" alt="Contact sheet with time labels"></a>'
    expiry = money.timestamp(take.expiry)
    return (f"<article><h3>{_text(take.id)}</h3><p>Draft expiry {expiry}</p>"
            f"{player}{sheet}{warnings}<ul>{commands}</ul></article>")


def build(state: State, ids: list[str], batch: int) -> Path:
    return Path(build_data(state, ids, batch)["path"])


def build_data(state: State, ids: list[str], batch: int) -> dict:
    for sid in ids:
        state.shot(sid)
    shots = [shot for shot in state.shots.values()
             if (shot.id in ids if ids else preflight.stages(state, shot)[0] == "review")][:batch]
    output = state.config.runtime / "review" / f"{state.machine}-{uuid4().hex[:12]}"
    output.mkdir(parents=True, exist_ok=False)
    sections, takes, estimates, expiries = [], [], [], []
    for shot in shots:
        candidates = [take for take in state.for_shot(shot.id) if take.status == "succeeded"
                      and (take.verdict is None or shot.id in ids)]
        if not candidates:
            continue
        takes.extend(candidates)
        for take in candidates:
            adapter = state.adapters.get(take.provider)
            resolution = adapter.capabilities.final_resolution if adapter else None
            if resolution:
                estimates.append(adapter.price(resolution).cost(take.seconds))
            if take.expiry is not None:
                expiries.append(take.expiry)
        try:
            prompt = (state.root / shot.prompt).read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            prompt = "Prompt unavailable"
        cards = "".join(_card(state, output, take) for take in candidates)
        sections.append(f"<section><h2>{_text(shot.id)} · {_text(shot.title)}</h2>"
                        f"<p>{_text(shot.note)}</p><details><summary>Current manifest prompt</summary>"
                        f"<pre>{_text(prompt)}</pre></details><div class='cards'>{cards}</div></section>")
    empty = "<p>No drafts in this batch</p>" if not takes else ""
    expiry = money.timestamp(min(expiries)) if expiries else "—"
    price = f"{total(estimates):.4f} {_text(state.config.currency)}" if estimates else "—"
    page = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Filmflow review</title><style>
body{font:16px system-ui,sans-serif;max-width:76rem;margin:2rem auto;padding:0 1rem;color:#192330}
.cards{display:grid;gap:1rem;grid-template-columns:repeat(auto-fit,minmax(min(100%,22rem),1fr))}
article{background:#f1f4f7;padding:1rem;border-radius:.5rem;overflow-wrap:anywhere}
video,img{display:block;width:100%;height:auto;margin:.5rem 0} pre{white-space:pre-wrap}
.warn{color:#844910} code{user-select:all} section{margin:2rem 0}
</style></head><body>
"""
    index = output / "index.html"
    index.write_text(page + f"<h1>{_text(state.config.project)} · review</h1><p>{len(takes)} drafts · "
                     f"{len(sections)} shots · estimated upgrades {price} · earliest expiry {expiry}</p>"
                     + empty + "\n".join(sections) + "</body></html>\n", encoding="utf-8")
    return {"path": str(index), "shot_count": len(sections), "take_count": len(takes)}
