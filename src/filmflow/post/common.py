"""Conventions shared by every post-production command."""
from __future__ import annotations

import importlib
import json
import os
from pathlib import Path
from typing import Any

from ..config import FilmflowError


def need(module: str, extra: str = "post") -> Any:
    """Import an optional dependency or explain how to install it."""
    try:
        return importlib.import_module(module)
    except ImportError as exc:
        raise FilmflowError(f"This command needs {module}. Install it with: pip install 'filmflow[{extra}]'") from exc


def check_output(path: Path, inputs: list[Path], force: bool) -> None:
    resolved = path.resolve()
    exists = path.exists()
    for source in inputs:
        source = Path(source).expanduser()
        if source.resolve() == resolved or (exists and source.exists() and os.path.samefile(path, source)):
            raise FilmflowError(f"{path}: output must not replace an input")
    if not force and (exists or path.is_symlink()):
        raise FilmflowError(f"{path} exists; pass --force to replace it")


def report_path(path: Path) -> Path:
    return Path(f"{path}.json")


def output(path: Path, inputs: list[Path], suffixes: tuple[str, ...], force: bool = False,
           *, sidecar: bool = False) -> Path:
    """Validate the output and its optional report before creating the destination directory."""
    path = Path(path).expanduser()
    if path.suffix.lower() not in suffixes:
        raise FilmflowError(f"{path}: output must end in {', '.join(suffixes)}")
    check_output(path, inputs, force)
    if sidecar:
        check_output(report_path(path), [path, *inputs], force)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def report(path: Path, data: dict[str, Any]) -> Path:
    """Write the JSON report for an output file: ``<output>.json``."""
    target = report_path(path)
    target.write_text(json.dumps(data, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    return target


def publish(source: Path, target: Path, force: bool) -> None:
    if force:
        source.replace(target)
    else:
        try:
            os.link(source, target)
        except FileExistsError as exc:
            raise FilmflowError(f"{target} exists; pass --force to replace it") from exc
        source.unlink()
