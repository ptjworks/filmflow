from ..config import Config, FilmflowError, mapping
from .ark_seedance import ArkSeedance
from .base import Adapter
from .fake import Fake


def load(config: Config, machine: str) -> dict[str, Adapter]:
    result = {}
    for name, row in config.providers.items():
        options = mapping(row, f"providers.{name}")
        adapter = options.get("adapter")
        if adapter == "fake":
            result[name] = Fake(options, config.runtime / "fake" / name / f"{machine}.json", name)
        elif adapter == "ark_seedance":
            result[name] = ArkSeedance(options, config.currency, name=name)
        else:
            raise FilmflowError(f"providers.{name}.adapter must be fake or ark_seedance")
    return result
