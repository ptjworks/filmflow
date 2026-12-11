from pathlib import Path

import pytest
import yaml
from PIL import Image, ImageDraw

from filmflow import config, events
from filmflow.cli import main
from filmflow.providers import ark_seedance, fake


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Tests must never contact Ark or inspect its credentials")

    monkeypatch.setattr(ark_seedance, "urlopen", forbidden)
    monkeypatch.setattr(ark_seedance.API_OPENER, "open", forbidden)
    monkeypatch.setattr(ark_seedance.ArkSeedance, "_call", forbidden)
    monkeypatch.setattr(ark_seedance.ArkSeedance, "download", forbidden)
    monkeypatch.setenv("FILMFLOW_MACHINE", "studio-a")


@pytest.fixture
def ark_options():
    return {
        "adapter": "ark_seedance",
        "model": "configured-model",
        "api_key_env": "TEST_VIDEO_KEY",
        "prices": {
            "480p": {"tokens_per_second": 10, "per_million_tokens": 100000},
            "1080p": {"tokens_per_second": 20, "per_million_tokens": 100000},
        },
    }


def frame(path: Path, color="#507898"):
    image = Image.new("RGB", (160, 90), color)
    draw = ImageDraw.Draw(image)
    draw.rectangle((30, 25, 130, 65), outline="#e5bc56", width=3)
    draw.text((45, 40), "TEST 12", fill="white")
    image.save(path)


class Project:
    def __init__(self, root):
        self.root = root
        self.settings = {"project": "demo", "budget": {"currency": "CNY", "total": 100, "per_run_max": 50},
                         "providers": {"fake": {"adapter": "fake"}}}
        self.manifest = {"version": 1, "defaults": {"provider": "fake"}, "shots": []}
        (root / "frames").mkdir()
        (root / "prompts").mkdir()
        frame(root / "frames" / "start.png")
        frame(root / "frames" / "end.png", "#364452")
        self.save()

    def shot(self, sid="intro", **overrides):
        row = {"id": sid, "mode": "first", "first": "frames/start.png", "prompt": f"prompts/{sid}.txt",
               "gen_seconds": 0.5, **overrides}
        (self.root / row["prompt"]).write_text("Move slowly.", encoding="utf-8")
        self.manifest["shots"].append(row)
        self.save()
        return row

    def save(self):
        for name, data in (("filmflow", self.settings), ("manifest", self.manifest)):
            (self.root / f"{name}.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")

    def cli(self, *args):
        return main(["--root", str(self.root), *args])

    def state(self):
        return events.State(config.load(self.root))

    def draft(self, sid="intro"):
        return self.state().for_shot(sid)[-1]


@pytest.fixture
def project(tmp_path):
    return Project(tmp_path)


@pytest.fixture
def fast(project, monkeypatch):
    monkeypatch.setattr("filmflow.media.qa.run", lambda state, take: None)
    frame_size = fake._frame_size
    monkeypatch.setattr(fake, "_frame_size", lambda resolution, ratio: frame_size("90p", ratio))
    return project
