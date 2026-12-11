import io
import json
import re
from dataclasses import replace

import pytest
from PIL import Image

from filmflow import preflight
from filmflow.media import qa
from filmflow.media.probe import ENCODE_COLOR, ffmpeg, frame, probe
from filmflow.providers.fake import Fake


def generate(path, source, seconds, audio=False):
    args = ["-f", "lavfi", "-i", source]
    if audio:
        args += ["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000", "-c:a", "aac"]
    ffmpeg(*args, "-t", str(seconds), "-c:v", "libx264", "-threads", "1", "-pix_fmt", "yuv420p",
           *ENCODE_COLOR, str(path))


def test_qa_reports_file_duration_aspect_and_audio_warnings(project):
    project.shot(audio=True, gen_seconds=1.5)
    assert project.cli("run", "intro", "--live") == 0
    take = project.draft()
    video = project.root / take.video
    generate(video, "testsrc2=s=96x96:r=12", 0.5)
    state = project.state()
    report = qa.run(state, state.take(take.id))
    assert {"duration", "aspect", "audio_presence"} <= {row["check"] for row in report["warnings"]}
    assert report["metrics"]["media"]["duration"] == 0.5
    assert report["metrics"]["decode_ok"]
    video.write_bytes(b"broken")
    report = qa.run(state, state.take(take.id))
    assert report["warnings"][0]["check"] == "file"
    assert not report["metrics"]["decode_ok"]


def test_qa_contact_sheet_audio_fit_text_and_review(project, capsys):
    project.shot("sample", title="<Demo & title>", mode="first_last", last="frames/end.png",
                 gen_seconds=1.0, audio=True, checks=["static_camera", "text_regions"],
                 text_regions=[[0.1, 0.1, 0.8, 0.8]])
    assert project.cli("run", "sample", "--live") == 0
    take = project.draft("sample")
    report = json.loads((project.root / take.qa).read_text())
    assert report["metrics"]["decode_ok"]
    assert report["metrics"]["media"]["has_audio"]
    assert report["metrics"]["audio"]["tone_hz"] == pytest.approx(440.0)
    assert report["metrics"]["audio"]["tone_energy_fraction"] > 0.8
    assert report["metrics"]["first_last"]["first"] > 0.95
    assert report["metrics"]["first_last"]["last"] > 0.95
    assert len(report["metrics"]["text_regions"]) == 1
    assert len(report["metrics"]["drift"]) > 0
    assert all(warning["level"] == "warning" for warning in report["warnings"])
    with Image.open(project.root / report["sheet"]) as sheet:
        assert sheet.width >= 4 * 200 and sheet.height > 250
    capsys.readouterr()
    assert project.cli("sheet", take.id, "--times", "0,0.3", "--out", "contact.jpg") == 0
    with Image.open(project.root / "contact.jpg") as contact:
        assert contact.width == 480
    assert project.cli("review", "--batch", "1") == 0
    page = next((project.root / ".filmflow" / "review").glob("*/index.html"))
    html = page.read_text()
    assert f"filmflow decide {take.id} select" in html
    assert "&lt;Demo &amp; title&gt;" in html
    for resource in re.findall(r'src="([^"]+)"', html):
        assert not resource.startswith("/")
        assert (page.parent / resource).is_file()
    assert len(re.findall(r'src="([^"]+)"', html)) == 2
    assert project.cli("probe", str(project.root / take.video)) == 0
    assert '"color_space": "bt709"' in capsys.readouterr().out

    Image.new("RGB", (160, 90), "red").save(project.root / "frames" / "end.png")
    state = project.state()
    mismatch = qa.run(state, state.take(take.id))
    assert mismatch["metrics"]["first_last"]["last"] < 0.9
    assert any(row["check"] == "first_last" and row["message"].startswith("Last frame")
               for row in mismatch["warnings"])


def test_drift_detects_translation():
    from PIL import ImageChops, ImageDraw

    image = Image.new("RGB", qa.COMPARE_SIZE, "black")
    draw = ImageDraw.Draw(image)
    draw.rectangle((12, 20, 40, 42), fill="white")
    draw.ellipse((81, 39, 109, 50), fill="#909090")
    moved = ImageChops.offset(image, 8, 0)
    score = qa.drift(image, moved)
    assert score["shift_fraction"] > qa.DRIFT_FRACTION
    assert score["scale"] == pytest.approx(1, abs=0.03)


def test_chain_drops_adapter_tail_frames(fast, monkeypatch, capsys):
    fast.shot("first", mode="first_last", last="frames/end.png")
    fast.shot("next", mode="chain", after="first", first=None)
    monkeypatch.setattr(Fake, "capabilities", replace(Fake.capabilities, end_pop_frames=3))
    assert fast.cli("run", "first", "--live") == 0
    take = fast.draft("first")
    video = fast.root / take.video
    ffmpeg("-f", "lavfi", "-i", "color=blue:s=160x90:r=12:d=0.5",
           "-f", "lavfi", "-i", "color=red:s=160x90:r=12:d=0.25",
           "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0", "-c:v", "libx264", "-threads", "1", str(video))
    assert fast.cli("decide", take.id, "select") == 0
    state = fast.state()
    data, _, warning = preflight.chain_image(state, state.shot("next"))
    with Image.open(io.BytesIO(data.data)) as image:
        r, _, b = image.getpixel((0, 0))
    assert b > 200 and r < 30
    assert "3 trailing frames" in warning
    assert fast.cli("run", "next") == 0
    assert "extracted frame" in capsys.readouterr().out


def test_assemble_selected_range_and_still_with_colour_tags(fast, capsys):
    fast.shot("shot-z", audio=True, gen_seconds=1)
    fast.shot("shot-a", edit_seconds=0.5)
    Image.new("RGB", (160, 90), "yellow").save(fast.root / "frames" / "placeholder.png")
    fast.manifest["shots"][1]["first"] = "frames/placeholder.png"
    fast.save()
    assert fast.cli("run", "shot-z", "--live") == 0
    take = fast.draft("shot-z")
    assert fast.cli("decide", take.id, "select", "--range", "0.25-0.75") == 0
    assert fast.cli("assemble", "--out", "rough.mp4") == 0
    video = fast.root / "rough.mp4"
    report = probe(video, count_frames=True)
    assert report["duration"] == pytest.approx(1, abs=0.05)
    assert report["frames"] == 24
    assert report["fps"] == 24
    assert (report["width"], report["height"]) == (1920, 1080)
    assert report["has_audio"]
    assert report["color_range"] == "tv"
    assert {report["color_space"], report["color_primaries"], report["color_transfer"]} == {"bt709"}
    early = frame(video, seconds=0.15, width=160).getpixel((8, 8))
    late = frame(video, seconds=0.75, width=160).getpixel((8, 8))
    assert early[2] > early[0]
    assert late[0] > 200 and late[1] > 200 and late[2] < 60
    assert fast.cli("assemble", "--out", "rough.mp4") == 1
    assert "new .mp4" in capsys.readouterr().err


def test_assemble_chain_still_before_upstream_selection(project):
    project.shot("establish")
    project.shot("detail", mode="chain", after="establish", first=None)
    assert project.cli("assemble", "--from", "detail", "--out", str(project.root / "chain.mp4")) == 0
    assert probe(project.root / "chain.mp4", count_frames=True)["frames"] == 12
