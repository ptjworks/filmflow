from __future__ import annotations

import hashlib
import math
import os
import re
import socket
from dataclasses import dataclass
from pathlib import Path

import yaml

ID = re.compile(r"[A-Za-z0-9_-]+")
MACHINE = re.compile(r"[a-z0-9][a-z0-9-]{0,47}")
ENV_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
RUNTIME = ".filmflow"


class FilmflowError(Exception):
    """An actionable project or workflow error."""


class ProjectLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        seen = set()
        for key_node, _ in node.value:
            if key_node.tag == "tag:yaml.org,2002:merge":
                continue
            key = self.construct_object(key_node, deep=deep)
            if not isinstance(key, (str, int, float, bool, type(None))):
                raise FilmflowError(f"Mapping key must be a scalar at line {key_node.start_mark.line + 1}")
            if key in seen:
                raise FilmflowError(f"Duplicate key {key!r} at line {key_node.start_mark.line + 1}")
            seen.add(key)
        return super().construct_mapping(node, deep=deep)


def read_yaml(path: Path) -> dict:
    try:
        data = yaml.load(path.read_text(encoding="utf-8"), Loader=ProjectLoader)
    except (OSError, UnicodeError, yaml.YAMLError, FilmflowError) as exc:
        raise FilmflowError(f"Cannot read {path}: {exc}") from exc
    return mapping(data, str(path))


def mapping(value, label: str) -> dict:
    if not isinstance(value, dict):
        raise FilmflowError(f"{label} must be a mapping")
    return value


def fields(value, allowed: str, label: str) -> dict:
    data = mapping(value, label)
    for key in data:
        if key not in allowed.split():
            raise FilmflowError(f"{label}: unknown field {key!r}")
    return data


def number(value, label: str, minimum: float = 0) -> float:
    if type(value) not in (float, int) or abs(value) > 1e100 or not math.isfinite(value) or value < minimum:
        raise FilmflowError(f"{label} must be a finite number ≥ {minimum:g}")
    return float(value)


def integer(value, label: str, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise FilmflowError(f"{label} must be an integer ≥ {minimum}")
    return value


def string(value, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise FilmflowError(f"{label} must be a nonempty string")
    return value


def relative_path(root: Path, value, label: str) -> str:
    text = string(value, label)
    path = Path(text)
    if (path.is_absolute() or ".." in path.parts or "\\" in text or "\0" in text
            or not (root / path).resolve().is_relative_to(root) or path == Path(".")):
        raise FilmflowError(f"{label} must be a project-relative path inside the project")
    return path.as_posix()


def find_root(explicit: str | None) -> Path:
    if explicit is not None:
        root = Path(explicit).expanduser().resolve()
        if (root / "filmflow.yaml").is_file():
            return root
        raise FilmflowError(f"No filmflow.yaml in {root}")
    for root in (Path.cwd(), *Path.cwd().parents):
        if (root / "filmflow.yaml").is_file():
            return root
    raise FilmflowError("No filmflow.yaml found. Run filmflow init or pass --root.")


def machine_id() -> str:
    value = os.environ.get("FILMFLOW_MACHINE")
    if value is None:
        return hashlib.sha256(socket.gethostname().encode()).hexdigest()[:12]
    if not MACHINE.fullmatch(value):
        raise FilmflowError("FILMFLOW_MACHINE must be 1–48 lowercase letters, digits or hyphens, starting with a letter or digit")
    return value


@dataclass(frozen=True)
class Config:
    root: Path
    project: str
    currency: str
    total: float
    per_run_max: float
    providers: dict
    redo_limit: int
    filter_resubmits: int
    banned_terms: dict

    @property
    def runtime(self) -> Path:
        return self.root / RUNTIME


def load(root: Path) -> Config:
    data = fields(read_yaml(root / "filmflow.yaml"), "project budget providers rules", "filmflow.yaml")
    budget = fields(data.get("budget"), "currency total per_run_max", "budget")
    providers = mapping(data.get("providers"), "providers")
    if not providers:
        raise FilmflowError("providers must define at least one provider")
    for key in providers:
        if not isinstance(key, str) or not ID.fullmatch(key):
            raise FilmflowError("Provider IDs must contain only letters, digits, underscores or hyphens")
    rules = fields(data.get("rules", {}), "redo_limit filter_resubmits banned_terms", "rules")
    banned = mapping(rules.get("banned_terms", {}), "rules.banned_terms")
    for term, replacement in banned.items():
        string(term, "Banned term")
        if replacement is not None and not isinstance(replacement, str):
            raise FilmflowError(f"Replacement for {term!r} must be a string or null")
    return Config(root, string(data.get("project"), "project"),
                  string(budget.get("currency"), "budget.currency"),
                  number(budget.get("total"), "budget.total"),
                  number(budget.get("per_run_max"), "budget.per_run_max"),
                  providers, integer(rules.get("redo_limit", 2), "rules.redo_limit"),
                  integer(rules.get("filter_resubmits", 5), "rules.filter_resubmits"), banned)
