from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from filmflow.cli import main
from filmflow.media.probe import ffmpeg, frame, probe
from filmflow.post.preview import _util

CHECKOUT = Path(__file__).resolve().parents[1]


def _pattern_image(path: Path, bg: tuple[int, int, int], accent: tuple[int, int, int], size=(192, 108)) -> None:
    img = Image.new("RGB", size, bg)
    draw = ImageDraw.Draw(img)
    w, h = size
    draw.rectangle((w // 6, h // 6, w - w // 6, h - h // 6), outline=accent, width=4)
    draw.ellipse((w // 3, h // 4, w * 2 // 3, h * 3 // 4), fill=accent)
    img.save(path)


def test_animatic_basic_bt709_and_missing_keyframe(project, tmp_path, capsys):
    _pattern_image(project.root / "frames" / "blue.png", (20, 60, 210), (220, 210, 40))
    project.shot("SH010", first="frames/blue.png", gen_seconds=1.0, edit_seconds=0.5)
    project.shot("SH020", first="frames/missing.png", gen_seconds=1.0, edit_seconds=0.5)

    out = tmp_path / "anim.mp4"
    rc = main(["animatic", "--root", str(project.root), "--out", str(out), "--height", "54"])
    assert rc == 0
    captured = capsys.readouterr()
    assert str(out) in captured.out
    assert "missing keyframe" in captured.err
    assert out.is_file()

    report = json.loads(Path(f"{out}.json").read_text(encoding="utf-8"))
    assert report["command"] == "animatic"
    assert report["measurements"]["shot_count"] == 2
    assert report["measurements"]["frames"] == 24
    assert report["measurements"]["missing_keyframes"] == 1
    assert any("SH020" in w for w in report["warnings"])

    info = probe(out, count_frames=True)
    assert info["fps"] == 24.0
    assert info["frames"] == 24
    assert info["duration"] == pytest.approx(1.0, abs=0.05)
    assert (info["width"], info["height"]) == (96, 54)
    assert not info["has_audio"]
    assert info["color_range"] == "tv"
    assert {info["color_space"], info["color_primaries"], info["color_transfer"]} == {"bt709"}

    # Shot 1 corner is blue; Shot 2 missing keyframe card corner is neutral grey (~128).
    shot1_px = frame(out, index=4).getpixel((4, 4))
    shot2_px = frame(out, index=18).getpixel((4, 4))
    assert shot1_px[2] > 170 and shot1_px[0] < 60
    assert all(abs(c - 128) <= 8 for c in shot2_px)

    # Existing output requires --force.
    assert main(["animatic", "--root", str(project.root), "--out", str(out), "--height", "54"]) == 1
    assert main(["animatic", "--root", str(project.root), "--out", str(out), "--height", "54", "--force"]) == 0


def test_animatic_push_move_labels_and_audio(project, tmp_path):
    _pattern_image(project.root / "frames" / "p1.png", (30, 50, 80), (240, 180, 40))
    project.shot("SH010", first="frames/p1.png", gen_seconds=1.0, edit_seconds=0.5)
    project.shot("SH020", first="frames/end.png", gen_seconds=1.0, edit_seconds=0.5)

    tone = tmp_path / "temp_vo.wav"
    ffmpeg("-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=1.0", str(tone))

    clean_out = tmp_path / "push_clean.mp4"
    labeled_out = tmp_path / "push_labeled.mp4"

    assert main([
        "animatic",
        "--root",
        str(project.root),
        "--out",
        str(clean_out),
        "--height",
        "54",
        "--move",
        "push",
        "--push-scale",
        "0.82",
        "--audio",
        str(tone),
    ]) == 0
    assert main([
        "animatic",
        "--root",
        str(project.root),
        "--out",
        str(labeled_out),
        "--height",
        "54",
        "--move",
        "push",
        "--push-scale",
        "0.82",
        "--labels",
    ]) == 0

    info = probe(clean_out, count_frames=True)
    assert info["has_audio"]
    assert info["frames"] == 24
    assert info["fps"] == 24.0
    assert info["color_range"] == "tv"
    assert {info["color_space"], info["color_primaries"], info["color_transfer"]} == {"bt709"}

    # Push-in visibly changes the frame between start and end of shot 1.
    f0 = np.asarray(frame(clean_out, index=0), dtype=np.float32)
    f11 = np.asarray(frame(clean_out, index=11), dtype=np.float32)
    assert float(np.abs(f0 - f11).mean()) > 4.0

    # Labels modify the top-left corner relative to the clean render.
    c0 = np.asarray(frame(clean_out, index=6), dtype=np.float32)[:20, :45]
    l0 = np.asarray(frame(labeled_out, index=6), dtype=np.float32)[:20, :45]
    assert float(np.abs(c0 - l0).mean()) > 4.0


def test_animatic_chain_shot_uses_upstream_keyframe(project, tmp_path):
    project.shot("SH010", mode="first_last", last="frames/end.png", gen_seconds=0.5, edit_seconds=0.25)
    project.shot("SH020", mode="chain", after="SH010", first=None, gen_seconds=0.5, edit_seconds=0.25)

    out = tmp_path / "chain_anim.mp4"
    assert main(["--root", str(project.root), "animatic", "--out", str(out), "--height", "54"]) == 0
    report = json.loads(Path(f"{out}.json").read_text(encoding="utf-8"))
    assert report["measurements"]["frames"] == 12
    assert any("chain shot" in w for w in report["warnings"])


def test_boards_first_last_filter_and_determinism(project, tmp_path, capsys):
    project.shot("SH010", title="Opening mist", note="Hold steady.", gen_seconds=5.0, edit_seconds=4.0)
    (project.root / "prompts" / "SH010.txt").write_text(
        "Slow push-in across a quiet courtyard at dawn.\nSecond line of prompt detail.",
        encoding="utf-8",
    )
    project.shot("SH020", title="Transition", mode="first_last", last="frames/end.png",
                 note="Match the horizon.", gen_seconds=6.0, edit_seconds=5.5)
    project.shot("SH030", title="Missing still", first="frames/absent.png", gen_seconds=4.0, edit_seconds=3.0)

    dir1 = tmp_path / "boards_a"
    dir2 = tmp_path / "boards_b"
    dir3 = tmp_path / "boards_one"

    assert main(["boards", "--root", str(project.root), "--out", str(dir1), "--width", "640", "--height", "360"]) == 0
    assert str(dir1) in capsys.readouterr().out
    assert main(["boards", "--root", str(project.root), "--out", str(dir2), "--width", "640", "--height", "360"]) == 0

    report = json.loads(Path(f"{dir1}.json").read_text(encoding="utf-8"))
    assert report["command"] == "boards"
    assert report["measurements"]["board_count"] == 3
    assert any("SH030" in w for w in report["warnings"])

    for sid in ("SH010", "SH020", "SH030"):
        p1, p2 = dir1 / f"{sid}.png", dir2 / f"{sid}.png"
        assert p1.is_file()
        with Image.open(p1) as img:
            assert img.size == (640, 360)
        # Deterministic output: identical PNG bytes and pixels.
        assert p1.read_bytes() == p2.read_bytes()

    # Shot ID filtering.
    assert main(["boards", "--root", str(project.root), "--out", str(dir3), "--width", "640", "--height", "360", "SH020"]) == 0
    assert sorted(p.name for p in dir3.glob("*.png")) == ["SH020.png"]

    # Overwrite protection and unknown ID error.
    assert main(["boards", "--root", str(project.root), "--out", str(dir1), "--width", "640", "--height", "360"]) == 1
    assert main(["boards", "--root", str(project.root), "--out", str(dir1), "--width", "640", "--height", "360", "--force"]) == 0
    assert main(["boards", "--root", str(project.root), "--out", str(tmp_path / "bad"), "NO_SUCH_SHOT"]) == 1


def test_boards_warn_once_about_missing_prompt_glyphs(project, tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(_util, "SYSTEM_FONTS", ())
    shot = project.shot("SH010")
    (project.root / shot["prompt"]).write_text("Hold — 雨 — 雨.\n雪", encoding="utf-8")
    out = tmp_path / "boards"

    assert project.cli("boards", "--out", str(out), "--prompt-lines", "1") == 0
    assert (out / "SH010.png").is_file()
    report = json.loads(Path(f"{out}.json").read_text(encoding="utf-8"))
    assert len(report["warnings"]) == 1
    warning = report["warnings"][0]
    assert warning.count("—") == warning.count("雨") == 1
    assert "雪" not in warning
    assert "--font FILE" in warning
    assert capsys.readouterr().err.splitlines() == [f"Warning: {warning}"]


@pytest.mark.parametrize("command", ["boards", "animatic"])
def test_preview_picks_first_font_that_covers_the_text(project, tmp_path, monkeypatch, capsys, command):
    project.shot("SH010")
    # Use a copy of Pillow's bundled font as the system font so the test is portable.
    font_bytes = ImageFont.load_default(size=16).font_bytes
    limited = tmp_path / "limited.ttf"
    covering = tmp_path / "covering.ttf"
    for path in (limited, covering):
        path.write_bytes(font_bytes)
    monkeypatch.setattr(_util, "SYSTEM_FONTS", (tmp_path / "absent.ttf", limited, covering))
    load_font = _util.load_font

    def font_without_s(path, size):
        font = load_font(path, size)
        if path in (None, limited):
            getmask = font.getmask
            font.getmask = lambda text: getmask("\U0010ffff" if text == "S" else text)
        return font

    monkeypatch.setattr(_util, "load_font", font_without_s)
    out = tmp_path / ("boards" if command == "boards" else "animatic.mp4")
    options = ("--width", "640", "--height", "360") if command == "boards" else ("--labels", "--height", "54")
    assert project.cli(command, "--out", str(out), *options) == 0
    report = json.loads(Path(f"{out}.json").read_text(encoding="utf-8"))
    assert report["parameters"]["font"] == str(covering)
    assert report["warnings"] == []
    assert capsys.readouterr().err == ""


def test_preview_demo_30s_end_to_end(tmp_path):
    demo = tmp_path / "demo-30s"
    shutil.copytree(
        CHECKOUT / "examples" / "demo-30s",
        demo,
        ignore=shutil.ignore_patterns("keyframes", ".filmflow", "__pycache__"),
    )
    subprocess.run([sys.executable, "tools/make_placeholders.py"], cwd=demo, check=True, timeout=30)

    boards_dir = tmp_path / "demo_boards"
    assert main(["boards", "--root", str(demo), "--out", str(boards_dir), "--width", "640", "--height", "360"]) == 0
    assert sorted(p.name for p in boards_dir.glob("*.png")) == ["SH010.png", "SH020.png", "SH030.png"]

    anim_out = tmp_path / "demo_animatic.mp4"
    assert main(["animatic", "--root", str(demo), "--out", str(anim_out), "--height", "54"]) == 0
    info = probe(anim_out, count_frames=True)
    assert info["fps"] == 24.0
    assert info["duration"] == pytest.approx(28.5, abs=0.1)
    assert info["frames"] == round(28.5 * 24)
    assert info["color_range"] == "tv"
    assert {info["color_space"], info["color_primaries"], info["color_transfer"]} == {"bt709"}
