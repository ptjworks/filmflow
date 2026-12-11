import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from PIL import Image

CHECKOUT = Path(__file__).resolve().parents[1]


def test_example_demo(tmp_path, monkeypatch):
    demo = tmp_path / "demo-30s"
    shutil.copytree(CHECKOUT / "examples" / "demo-30s", demo,
                    ignore=shutil.ignore_patterns("keyframes", ".filmflow", "__pycache__"))
    settings = yaml.safe_load((demo / "filmflow.yaml").read_text(encoding="utf-8"))
    assert settings["providers"] == {"fake": {"adapter": "fake"}}
    manifest = yaml.safe_load((demo / "manifest.yaml").read_text(encoding="utf-8"))
    shots = {shot["id"]: shot for shot in manifest["shots"]}
    assert list(shots) == ["SH010", "SH020", "SH030"]
    assert [shot["gen_seconds"] for shot in shots.values()] == [11, 10, 12]
    assert [shot["edit_seconds"] for shot in shots.values()] == [10.0, 8.5, 10.0]

    def execute(*argv):
        result = subprocess.run([sys.executable, *argv], cwd=demo, capture_output=True,
                                text=True, timeout=90)
        assert result.returncode == 0, f"{argv}\n{result.stdout}\n{result.stderr}"
        return result.stdout

    monkeypatch.setenv("PYTHONPATH", str(CHECKOUT / "src"))
    monkeypatch.setenv("PYTHONDONTWRITEBYTECODE", "1")

    def cli(*args):
        return execute("-m", "filmflow", *args)

    execute("tools/make_placeholders.py")
    for shot in shots.values():
        with Image.open(demo / shot["first"]) as image:
            assert (image.size, image.format) == ((1920, 1080), "PNG")

    preflight = cli("preflight")
    for sid in shots:
        assert f"{sid} · fake · estimated 0.0000 CNY" in preflight
    dry_run = cli("run", "--next", "3")
    assert "Dry run: no requests sent." in dry_run
    assert dry_run.count("estimated 0.0000 CNY") == 3
    assert not (demo / ".filmflow").exists()

    submitted = cli("run", "--next", "3", "--live")
    assert submitted.count("submitted as") == 3
    assert submitted.count(": succeeded") == 3
    status = cli("status")
    take_ids = {}
    for line in status.splitlines():
        fields = line.split()
        if fields and fields[0] in shots:
            sid, stage, count, take_id, *_ = fields
            assert (stage, count) == ("review", "1")
            take_ids[sid] = take_id
    assert list(take_ids) == list(shots)

    qa_path = Path(cli("qa", take_ids["SH010"]).strip().split(" · ")[0])
    report = json.loads(qa_path.read_text(encoding="utf-8"))
    assert report["metrics"]["decode_ok"]
    assert report["metrics"]["media"]["duration"] == pytest.approx(11.0)
    review_path = Path(cli("review").strip())
    review = review_path.read_text(encoding="utf-8")
    for take_id in take_ids.values():
        assert f"filmflow decide {take_id} select" in review
        cli("decide", take_id, "select")

    cut = Path(cli("assemble", "--out", "rough-cut.mp4").strip())
    assert cut.is_file()
    media = json.loads(cli("probe", str(cut)))
    expected_duration = sum(shot["edit_seconds"] for shot in shots.values())
    assert media["duration"] == pytest.approx(expected_duration, abs=0.5)
    assert media["fps"] == 24
    assert (media["width"], media["height"]) == (1920, 1080)
    assert media["color_range"] == "tv"
    assert {media["color_space"], media["color_primaries"], media["color_transfer"]} == {"bt709"}
