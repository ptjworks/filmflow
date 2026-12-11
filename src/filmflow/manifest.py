from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .config import Config, FilmflowError, ID, fields, number, read_yaml, relative_path, string

RATIO = re.compile(r"([1-9]\d{0,3}):([1-9]\d{0,3})")
CHECKS = {"static_camera", "faces", "text_regions"}
DEFAULT_FIELDS = "provider ratio audio"
SHOT_FIELDS = DEFAULT_FIELDS + " id title mode first last after prompt gen_seconds edit_seconds checks text_regions note"


@dataclass(frozen=True)
class Shot:
    id: str
    title: str
    provider: str
    ratio: str
    audio: bool
    mode: str
    first: str | None
    last: str | None
    after: str | None
    prompt: str
    gen_seconds: float
    edit_seconds: float
    checks: tuple[str, ...]
    text_regions: tuple[tuple[float, float, float, float], ...]
    note: str


def ratio_value(text: str) -> float:
    width, height = map(int, text.split(":"))
    return width / height


def regions(value, label: str) -> tuple:
    if not isinstance(value, list):
        raise FilmflowError(f"{label} must be a list of [x, y, width, height] boxes")
    result = []
    for box in value:
        if not isinstance(box, list) or len(box) != 4:
            raise FilmflowError(f"{label} requires [x, y, width, height] boxes")
        x, y, width, height = (number(item, label) for item in box)
        if not width or not height or x + width > 1 or y + height > 1:
            raise FilmflowError(f"{label} boxes must have positive area and fit in the normalized frame")
        result.append((x, y, width, height))
    return tuple(result)


def defaults(config: Config, data: dict, label: str) -> dict:
    if "provider" in data and (not isinstance(data["provider"], str) or data["provider"] not in config.providers):
        raise FilmflowError(f"{label}.provider must name a configured provider")
    if "ratio" in data and (not isinstance(data["ratio"], str) or not RATIO.fullmatch(data["ratio"])):
        raise FilmflowError(f'{label}.ratio must be a positive ratio string such as "16:9"')
    if "audio" in data and type(data["audio"]) is not bool:
        raise FilmflowError(f"{label}.audio must be a boolean")
    return data


def parse_shot(config: Config, data: dict, label: str, seen: dict[str, Shot]) -> Shot:
    sid = string(data.get("id"), f"{label}.id")
    label = f"{label} ({sid})"
    if not ID.fullmatch(sid) or sid in seen:
        raise FilmflowError(f"{label}.id must be unique and contain only letters, digits, underscores or hyphens")
    defaults(config, data, label)
    provider = data.get("provider")
    if provider is None:
        raise FilmflowError(f"{label}.provider is required when multiple providers are configured and no default is set")
    mode = data.get("mode")
    if mode not in ("first", "first_last", "chain"):
        raise FilmflowError(f"{label}.mode must be first, first_last or chain")
    first, last, after = (data.get(key) for key in ("first", "last", "after"))
    if mode == "chain" and (not isinstance(after, str) or after not in seen or first is not None):
        raise FilmflowError(f"{label}: chain requires after pointing to an earlier shot and first must be null")
    if mode != "chain" and (first is None or after is not None):
        raise FilmflowError(f"{label}: {mode} requires first and after must be null")
    if (mode == "first_last") != (last is not None):
        raise FilmflowError(f"{label}.last is required only in first_last mode")
    paths = {name: relative_path(config.root, value, f"{label}.{name}") if value is not None else None
             for name, value in (("first", first), ("last", last))}
    prompt = relative_path(config.root, data.get("prompt"), f"{label}.prompt")
    duration = number(data.get("gen_seconds"), f"{label}.gen_seconds", 0.001)
    edit = number(data.get("edit_seconds", duration), f"{label}.edit_seconds", 0.001)
    checks = data.get("checks", [])
    if not isinstance(checks, list) or any(not isinstance(item, str) or item not in CHECKS for item in checks):
        raise FilmflowError(f"{label}.checks must be a list of static_camera, faces or text_regions")
    title, note = data.get("title", sid), data.get("note", "")
    if not isinstance(title, str) or not isinstance(note, str):
        raise FilmflowError(f"{label}.title and note must be strings")
    return Shot(sid, title, provider, data["ratio"], data["audio"], mode, paths["first"], paths["last"],
                after, prompt, duration, edit, tuple(checks), regions(data.get("text_regions", []), f"{label}.text_regions"), note)


def paths(root: Path) -> list[Path]:
    shards = sorted(path for path in (root / "manifest.d").glob("*.yaml") if ".sync-conflict-" not in path.name)
    return [root / "manifest.yaml", *shards]


def load(config: Config) -> dict[str, Shot]:
    result: dict[str, Shot] = {}
    common = {"ratio": "16:9", "audio": False}
    if len(config.providers) == 1:
        common["provider"] = next(iter(config.providers))
    for index, path in enumerate(paths(config.root)):
        data = fields(read_yaml(path), "version defaults shots", path.name)
        version = data.get("version")
        if type(version) is not int or version != 1:
            raise FilmflowError(f"{path.name}.version must be 1")
        overrides = defaults(config, fields(data.get("defaults", {}), DEFAULT_FIELDS, f"{path.name}.defaults"),
                             f"{path.name}.defaults")
        if index == 0:
            common.update(overrides)
        rows = data.get("shots")
        if not isinstance(rows, list):
            raise FilmflowError(f"{path.name}.shots must be a list")
        for line, row in enumerate(rows, 1):
            label = f"{path.name} shot {line}"
            shot = parse_shot(config, {**common, **overrides, **fields(row, SHOT_FIELDS, label)}, label, result)
            result[shot.id] = shot
    return result
