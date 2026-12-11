import json
from pathlib import Path

from .config import FilmflowError
from .templates import MANIFEST, SETTINGS


def init(directory: str | None) -> Path:
    root = Path(directory or ".").expanduser().resolve()
    settings = root / "filmflow.yaml"
    manifest = root / "manifest.yaml"
    for path in (settings, manifest):
        if path.exists() or path.is_symlink():
            raise FilmflowError(f"Refusing to overwrite {path}")
    ignore = root / ".gitignore"
    existing = ignore.read_text(encoding="utf-8") if ignore.exists() else ""
    if ignore.is_symlink():
        raise FilmflowError("Refusing to update a symlinked .gitignore")
    (root / "keyframes").mkdir(parents=True, exist_ok=True)
    (root / "prompts" / "video").mkdir(parents=True, exist_ok=True)
    if ".filmflow/" not in existing.splitlines():
        with ignore.open("a", encoding="utf-8") as output:
            output.write(("\n" if existing and not existing.endswith("\n") else "") + ".filmflow/\n")
    with settings.open("x", encoding="utf-8") as output:
        output.write(SETTINGS.format(project=json.dumps(root.name or "film", ensure_ascii=False)))
    with manifest.open("x", encoding="utf-8") as output:
        output.write(MANIFEST)
    return root
