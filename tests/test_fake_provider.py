import io

import pytest
from PIL import Image, ImageDraw, ImageStat

from filmflow.media.probe import ffmpeg, frame, probe
from filmflow.providers.base import ImageInput, Request
from filmflow.providers.fake import Fake


def _keyframe(image, path="keyframe.png"):
    data = io.BytesIO()
    image.save(data, format="PNG")
    return ImageInput(path, data.getvalue(), "image/png")


def _request(mode, first=None, last=None, *, audio=False):
    return Request("fake", mode, 0.5, "16:9", audio, "90p", first=first, last=last)


def _render(tmp_path, request):
    state = tmp_path / "tasks.json"
    task_id = Fake({}, state, "fake").submit(request)
    video = tmp_path / "take.mp4"
    Fake({}, state, "fake").download(f"{task_id}:video", video)
    return video


def test_first_renders_submitted_bytes(tmp_path):
    path = tmp_path / "keyframe.png"
    first = _keyframe(Image.new("RGB", (64, 36), "red"), str(path))
    Image.new("RGB", (64, 36), "blue").save(path)
    video = _render(tmp_path, _request("first", first))
    assert ImageStat.Stat(frame(video, index=6)).mean == pytest.approx([255, 0, 0], abs=5)


def test_first_push_changes_consecutive_frames(tmp_path):
    image = Image.new("RGB", (160, 90), "red")
    ImageDraw.Draw(image).rectangle((10, 10, 150, 80), outline="white", width=3)
    video = _render(tmp_path, _request("first", _keyframe(image)))
    checksums = ffmpeg("-i", str(video), "-f", "framemd5", "-").decode().splitlines()
    hashes = [line.rsplit(",", 1)[-1] for line in checksums if not line.startswith("#")]
    assert len(hashes) == 12
    assert all(left != right for left, right in zip(hashes, hashes[1:]))


def test_first_last_cross_fades_with_audio(tmp_path):
    first = _keyframe(Image.new("RGB", (64, 36), "red"))
    last = _keyframe(Image.new("RGB", (64, 36), "blue"))
    video = _render(tmp_path, _request("first_last", first, last, audio=True))
    assert ImageStat.Stat(frame(video, index=0)).mean == pytest.approx([255, 0, 0], abs=5)
    assert ImageStat.Stat(frame(video, index=11)).mean == pytest.approx([0, 0, 255], abs=5)
    red, green, blue = ImageStat.Stat(frame(video, index=6)).mean
    assert red > 80 and blue > 80 and green < 5
    info = probe(video, count_frames=True)
    assert (info["width"], info["height"], info["fps"], info["frames"]) == (160, 90, 24, 12)
    assert info["has_audio"]
    assert info["duration"] == pytest.approx(0.5)
    assert info["color_range"] == "tv"
    assert {info["color_space"], info["color_primaries"], info["color_transfer"]} == {"bt709"}


@pytest.mark.parametrize("first", [None, ImageInput("broken.png", b"invalid image", "image/png")])
def test_missing_or_unreadable_keyframe_uses_solid_colour(tmp_path, first):
    video = _render(tmp_path, _request("first", first))
    assert ImageStat.Stat(frame(video, index=6)).mean == pytest.approx([80, 120, 152], abs=8)


@pytest.mark.parametrize("ratio,draft_size,final_size", [
    ("16:9", (854, 480), (1920, 1080)),
    ("9:16", (480, 854), (1080, 1920)),
])
def test_fake_draft_and_promotion_render_at_requested_size(tmp_path, ratio, draft_size, final_size):
    provider = Fake({}, tmp_path / "tasks.json", "fake")
    first = _keyframe(Image.new("RGB", (32, 18), "red"))
    draft = provider.submit(Request("fake", "first", 0.25, ratio, False, "480p", first=first))
    final = provider.submit(Request("fake", "first", 0.25, ratio, False, "1080p", draft_task=draft))
    for task_id, size in ((draft, draft_size), (final, final_size)):
        video = tmp_path / f"{task_id}.mp4"
        provider.download(f"{task_id}:video", video)
        info = probe(video)
        assert (info["width"], info["height"]) == size
        assert ImageStat.Stat(frame(video, index=0, width=32)).mean == pytest.approx([255, 0, 0], abs=5)
        image = tmp_path / f"{task_id}.png"
        provider.download(f"{task_id}:image", image)
        with Image.open(image) as last_frame:
            assert last_frame.size == size
