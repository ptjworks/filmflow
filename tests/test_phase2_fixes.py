import json
from contextlib import nullcontext
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from conftest import Project
from filmflow.cli import main
from filmflow.config import FilmflowError
from filmflow.media.probe import BT709_FRAMES, ENCODE_COLOR, ffmpeg, probe, video_input
from filmflow.post import common
from filmflow.post.audio import alignment, verification
from filmflow.post.audio.alignment import Span
from filmflow.post.preview import boards
from filmflow.post.stills import _util
from filmflow.post.video import colour, io as video_io
from filmflow.providers.base import Price, ProviderError
from filmflow.providers.fake import Fake
from test_json_output import run_json
from test_post_audio import RATE, read_audio, run, sidecar, tick, tone, write_audio
from test_post_video import HEIGHT, WIDTH, cli, clip, flat, phase_offset, read, report, texture, timestamps


@pytest.fixture
def tiny_project(tmp_path, monkeypatch):
    monkeypatch.setattr("conftest.frame", lambda path, color="#507898": Image.new("RGB", (32, 18), color).save(path))
    return Project(tmp_path)


@pytest.mark.parametrize("alias", ["hardlink", "case"])
def test_output_rejects_aliased_input(tmp_path, alias):
    source = tmp_path / "flat.mp4"
    source.write_bytes(b"input")
    target = tmp_path / ("other.mp4" if alias == "hardlink" else "FLAT.MP4")
    if alias == "hardlink":
        target.hardlink_to(source)
    elif not target.exists():
        pytest.skip("requires a case-insensitive filesystem")
    with pytest.raises(FilmflowError, match="output must not replace an input"):
        common.output(target, [source], (".mp4",), force=True)
    assert source.read_bytes() == b"input"


@pytest.mark.parametrize("command", ["patch", "fill", "animatic", "boards"])
def test_existing_sidecar_refuses_before_writing(tiny_project, tmp_path, capsys, monkeypatch, command):
    tiny_project.shot()
    source = tmp_path / "frames" / "start.png"
    if command in ("patch", "fill"):
        pytest.importorskip("scipy")
        target = tmp_path / "still.png"
        args = ["still", command, str(source)]
        if command == "patch":
            args.append(str(tmp_path / "frames" / "end.png"))
        args += ["--box", "6", "4", "8", "8"]
    elif command == "animatic":
        target = tmp_path / "preview.mp4"
        args = ["animatic", "--height", "54"]
    else:
        target = tmp_path / "boards"
        args = ["boards"]
        monkeypatch.setattr(boards, "_render_board", lambda *a, **k: Image.new("RGB", (32, 18)))
    existing = Path(f"{target}.json")
    existing.write_text("keep this report")
    assert tiny_project.cli(*args, "--out", str(target)) == 1
    assert "pass --force" in capsys.readouterr().err
    assert not target.exists()
    assert existing.read_text() == "keep this report"


def test_boards_refuses_nonempty_directory(tiny_project, tmp_path, capsys, monkeypatch):
    tiny_project.shot()
    target = tmp_path / "boards"
    target.mkdir()
    (target / "keep.txt").write_text("keep")
    monkeypatch.setattr(boards, "_render_board", lambda *a, **k: Image.new("RGB", (32, 18)))
    assert tiny_project.cli("boards", "--out", str(target)) == 1
    assert "pass --force" in capsys.readouterr().err
    assert sorted(path.name for path in target.iterdir()) == ["keep.txt"]
    assert not Path(f"{target}.json").exists()
    assert tiny_project.cli("boards", "--out", str(target), "--force") == 0
    assert (target / "intro.png").exists()
    assert (target / "keep.txt").read_text() == "keep"


@pytest.mark.parametrize("command", ["animatic", "boards"])
def test_preview_force_cannot_replace_manifest_input(tiny_project, tmp_path, capsys, monkeypatch, command):
    tiny_project.shot()
    manifest = tmp_path / "manifest.yaml"
    original = manifest.read_bytes()
    if command == "animatic":
        target = tmp_path / "preview.mp4"
        args = ["animatic", "--height", "54"]
    else:
        target = tmp_path / "boards"
        args = ["boards"]
        monkeypatch.setattr(boards, "_render_board", lambda *a, **k: Image.new("RGB", (32, 18)))
    Path(f"{target}.json").hardlink_to(manifest)
    assert tiny_project.cli(*args, "--out", str(target), "--force") == 1
    assert "output must not replace an input" in capsys.readouterr().err
    assert manifest.read_bytes() == original
    assert not target.exists()


def test_lost_submission_json_matches_ledger_reservation(tiny_project, capsys, monkeypatch):
    tiny_project.shot()
    tiny_project.settings["providers"]["fake"]["script"] = ["lost"]
    tiny_project.save()
    monkeypatch.setattr(Fake, "price", lambda self, resolution: Price(10, 1_000_000))

    def unavailable(*args):
        raise ProviderError("uncertain", "reconciliation unavailable")

    monkeypatch.setattr(Fake, "list_recent", unavailable)
    run_code, live, _, _ = run_json(tiny_project, capsys, "run", "intro", "--live", "--json")
    resume_code, resumed, _, _ = run_json(tiny_project, capsys, "resume", "--json")
    _, ledger, _, _ = run_json(tiny_project, capsys, "ledger", "--json")
    assert run_code == resume_code == 1
    for result in (live, resumed):
        assert result["total_charge"] == ledger["settled"] == 0
        assert result["total_reserved"] == ledger["reserved"] == 5
        assert result["takes"][0]["charge"] == 0
        assert result["takes"][0]["reserved"] == 5


def h264(path, *options):
    ffmpeg("-f", "lavfi", "-i", "color=s=96x54:r=8:d=1", *options, "-c:v", "libx264",
           "-threads", "1", "-bf", "0", "-video_track_timescale", "8000", str(path))
    return path


def test_picture_writer_refuses_held_final_frame(tmp_path, capsys):
    cut = h264(tmp_path / "flat.mp4")
    held = tmp_path / "held.mp4"
    ffmpeg(*video_input(cut), "-c", "copy", "-bsf:v", "setts=duration=DURATION+2000*not(N-7)",
           "-video_track_timescale", "8000", str(held))
    target = tmp_path / "fixed.mp4"
    assert cli("frames", "repair", held, target) == 1
    assert "constant frame timing" in capsys.readouterr().err
    assert not target.exists()


@pytest.mark.parametrize("origin", [0, 0.25])
def test_mix_uses_container_origin_for_delayed_picture(tmp_path, origin):
    cut, voice, cues, out, mux = [tmp_path / name for name in ("cut.mov", "vo.wav", "cues.yaml", "mix.wav", "mux.mov")]
    write_audio(voice, tone(210, 1))
    cues.write_text("{}")
    ffmpeg("-copyts", "-itsoffset", str(origin + 0.5), "-f", "lavfi", "-i", "color=s=96x54:r=24:d=0.5",
           "-itsoffset", str(origin), *video_input(voice), "-map", "0:v", "-map", "1:a",
           "-vf", BT709_FRAMES, *ENCODE_COLOR, "-c:v", "libx264", "-threads", "1", "-c:a", "copy", str(cut))
    assert float(timestamps(cut)[0]) == origin + 0.5
    assert run("mix", "--cut", cut, "--cues", cues, "--out", out, "--mux", mux) == 0
    assert len(read_audio(out)) == sidecar(out)["measurements"]["dialogue_samples"] == RATE
    assert np.max(np.abs(read_audio(out)[tick(0.8):])) > 0.05
    assert float(timestamps(mux)[0]) == 0.5
    assert float(timestamps(mux)[-1]) + 1 / 24 == pytest.approx(1)


@pytest.mark.parametrize(("primaries", "transfer"), [("bt2020", "bt709"), ("bt709", "bt2020-10")])
def test_picture_reader_refuses_bt2020_sdr(tmp_path, capsys, primaries, transfer):
    cut = h264(tmp_path / "wide.mp4", "-vf",
               f"setparams=color_primaries={primaries}:color_trc={transfer}:colorspace=bt2020nc")
    assert probe(cut)["color_primaries"] == primaries
    assert probe(cut)["color_transfer"] == transfer
    assert cli("frames", "dupes", cut, tmp_path / "dupes.csv") == 1
    assert "BT.709" in capsys.readouterr().err


@pytest.mark.parametrize("force", [False, True])
def test_picture_writer_installs_from_destination_without_clobber(tmp_path, force, monkeypatch):
    cut = h264(tmp_path / "flat.mp4")
    target = tmp_path / "output" / "new.mp4"
    target.parent.mkdir()
    staged = []
    pipe = video_io.pipe

    def record_pipe(command, **kwargs):
        if "stdin" in kwargs:
            staged.append(Path(command[-1]))
        return pipe(command, **kwargs)

    def pictures():
        target.write_bytes(b"concurrent output")
        yield from [flat(96)] * 8

    monkeypatch.setattr(video_io, "pipe", record_pipe)
    video = video_io.Video(cut)
    if force:
        # Exercise the CLI path so the force flag must reach the writer.
        monkeypatch.setattr(video_io.Video, "frames", lambda *args: nullcontext(pictures()))
        assert cli("frames", "repair", cut, target, "--force") == 0
        assert target.read_bytes() != b"concurrent output"
    else:
        with pytest.raises(FilmflowError, match="pass --force"):
            video_io.write_video(video, target, pictures())
        assert target.read_bytes() == b"concurrent output"
    assert staged[0].parent.parent == target.parent
    assert not staged[0].exists()


def test_picture_writer_ignores_discarded_trim_preroll(tmp_path):
    source = h264(tmp_path / "flat.mp4")
    cut, target = tmp_path / "trim.mp4", tmp_path / "fixed.mp4"
    ffmpeg("-ss", "0.5", "-i", str(source), "-c", "copy", str(cut))
    assert len(timestamps(cut)) == 4
    assert cli("frames", "repair", cut, target) == 0
    assert report(target)["frames"] == 4
    assert timestamps(target) == timestamps(cut)


def test_audio_mux_requires_bt709_picture(tmp_path, capsys):
    cut = h264(tmp_path / "untagged.mp4")
    cues, out, mux = [tmp_path / name for name in ("cues.yaml", "mix.wav", "mux.mov")]
    cues.write_text("{}")
    assert run("mix", "--cut", cut, "--cues", cues, "--out", out, "--mux", mux) == 1
    assert "re-encode with a colour command first" in capsys.readouterr().err.lower()
    assert not out.exists() and not mux.exists()


@pytest.mark.parametrize("count", [9, 24])
def test_frames_align_sampled_pan_reaches_last_frame(tmp_path, count):
    cv = pytest.importorskip("cv2")
    image = texture()
    reference = clip(tmp_path, "reference.mp4", [image] * count)
    shifted = [cv.warpAffine(image, np.float32([[1, 0, shift], [0, 1, 0]]), (WIDTH, HEIGHT),
                             borderMode=cv.BORDER_REFLECT_101) for shift in range(count)]
    source = clip(tmp_path, "source.mp4", shifted)
    target = tmp_path / "aligned.mp4"
    assert cli("frames", "align", source, target, "--reference", reference, "--sample-every", 4) == 0
    stats = report(target)
    assert stats["model_order"] == 1
    assert stats["last_registration"] == count - 1
    assert stats["last_matrix"][0][2] == pytest.approx(1 - count, abs=0.3)


def test_frames_align_uses_reference_sample_aspect_ratio(tmp_path):
    pytest.importorskip("cv2")
    source = clip(tmp_path, "source.mp4", [texture()] * 3)
    reference = tmp_path / "reference.mp4"
    ffmpeg(*video_input(source), "-vf", "setsar=4/3", "-c:v", "libx264rgb", "-crf", "0", "-threads", "1",
           str(reference))
    target = tmp_path / "aligned.mp4"
    assert cli("frames", "align", source, target, "--reference", reference) == 0
    assert probe(target)["aspect"] == probe(reference)["aspect"]


def test_frames_stabilize_smoothing_keeps_reliable_jitter_correction(tmp_path):
    cv = pytest.importorskip("cv2")
    image = texture()
    source = clip(tmp_path, "source.mp4", [np.roll(image, shift, axis=1) for shift in [0, 0, 4, 0, 0]])
    target = tmp_path / "stabilized.mp4"
    assert cli("frames", "stabilize", source, target, "--smooth", 3) == 0
    frames = read(target)[:, 8:-8, 8:-8, 0]
    assert np.linalg.norm(phase_offset(cv, frames[0], frames[2])) < 0.1


@pytest.mark.parametrize(("limit", "expected"), [(1, [60]), (2, [20, 140])])
def test_colour_lut_spreads_samples_through_selected_range(tmp_path, monkeypatch, limit, expected):
    pytest.importorskip("scipy")
    source = clip(tmp_path, "source.mp4", [flat(i * 10) for i in range(16)])
    target = tmp_path / "fit.cube"
    sampled = []
    training_pixels = colour.training_pixels

    def record(a, *args, **kwargs):
        sampled.append(int(a[0, 0, 0]))
        return training_pixels(a, *args, **kwargs)

    monkeypatch.setattr(colour, "training_pixels", record)
    assert cli("colour", "lut", source, target, "--reference", source, "--start", 2, "--stop", 15,
               "--sample-every", 4, "--max-samples", limit, "--size", 5) == 0
    assert sampled == expected


def test_colour_lut_caps_training_and_chunks_error(tmp_path, monkeypatch):
    pytest.importorskip("scipy")
    source = clip(tmp_path, "source.mp4", [texture()] * 36)
    target = tmp_path / "fit.cube"
    sizes = []
    interpolate = colour.Cube.interpolate

    def record(cube, pixels):
        sizes.append(len(pixels))
        return interpolate(cube, pixels)

    monkeypatch.setattr(colour.Cube, "interpolate", record)
    assert cli("colour", "lut", source, target, "--reference", source, "--sample-every", 1, "--max-samples", 36,
               "--sample-width", 96, "--gradient-percentile", 100, "--size", 5) == 0
    stats = report(target)
    assert stats["paired_pixels"] == sum(sizes) <= 65_536
    assert len(sizes) > 1 and max(sizes) <= 16_384
    assert stats["training_rgb_mae_after"] < 1e-5


@pytest.mark.parametrize("command", ["patch", "fill"])
def test_still_preserves_alpha_and_applies_exif_before_coordinates(tmp_path, command):
    pytest.importorskip("scipy")
    source, edited, target = [tmp_path / name for name in ("source.png", "edited.png", "out.png")]
    pixels = np.full((36, 24, 4), 80, dtype=np.uint8)
    pixels[..., 3] = np.arange(24) * 10
    exif = Image.Exif()
    exif[274] = 6
    Image.fromarray(pixels).save(source, exif=exif)
    Image.new("RGB", (36, 24), (140, 140, 140)).save(edited)
    args = ["still", command, str(source)]
    if command == "patch":
        args += [str(edited), "--align", "none"]
    assert main([*args, "--box", "27", "6", "5", "5", "--out", str(target)]) == 0
    with Image.open(target) as result:
        assert result.mode == "RGBA"
        assert result.size == (36, 24)
        np.testing.assert_array_equal(np.asarray(result)[..., 3], np.rot90(pixels[..., 3], -1))


def test_still_orients_masks_before_size_check(tmp_path):
    mask = tmp_path / "mask.png"
    pixels = np.array([[255, 0], [0, 0], [0, 0]], dtype=np.uint8)
    exif = Image.Exif()
    exif[274] = 6
    Image.fromarray(pixels).save(mask, exif=exif)
    np.testing.assert_array_equal(_util.load_mask(mask, (3, 2)), np.rot90(pixels, -1) / 255)


def test_still_rejects_sixteen_bit_rgb_png(tmp_path, capsys):
    pytest.importorskip("scipy")
    source, target = tmp_path / "16bit.png", tmp_path / "out.png"
    ffmpeg("-f", "lavfi", "-i", "color=s=32x24", "-frames:v", "1", "-threads", "1",
           "-pix_fmt", "rgb48be", str(source))
    assert main(["still", "fill", str(source), "--box", "6", "6", "8", "8", "--out", str(target)]) == 1
    assert "8 bits per channel" in capsys.readouterr().err


def test_still_optional_dependency_uses_ndimage_name(monkeypatch):
    def missing(module):
        raise FilmflowError(module)

    monkeypatch.setattr(common, "need", missing)
    with pytest.raises(FilmflowError, match=r"^scipy\.ndimage$"):
        _util.ndimage()


def lipsync_args(take, voice, target):
    return ("--voice", voice, "--take", take, "--face-box", 10, 10, 30, 20, "--mouth-box", 0, 0, 1, 1,
            "--phrase", 0.1, 0.4, "--voice-cue", 0.15, 0.30, "--out", target)


def test_lipsync_refuses_rotation_metadata(tmp_path, capsys):
    cut = h264(tmp_path / "flat.mp4")
    rotated, voice, target = [tmp_path / name for name in ("rotated.mov", "voice.wav", "voice-fit.wav")]
    ffmpeg("-display_rotation", "90", *video_input(cut), "-c", "copy", str(rotated))
    write_audio(voice, tone(180, 0.5))
    assert run("lipsync", *lipsync_args(rotated, voice, target)) == 1
    assert "Video output requires input with rotation baked into its pixels" in capsys.readouterr().err


def test_animatic_refuses_shot_that_rounds_to_zero_frames(tiny_project, tmp_path, capsys):
    tiny_project.shot("normal", edit_seconds=1)
    tiny_project.shot("too-short", edit_seconds=0.1)
    target = tmp_path / "animatic.mov"
    assert tiny_project.cli("animatic", "--fps", "1", "--height", "54", "--out", str(target)) == 1
    message = capsys.readouterr().err
    assert "too-short" in message and "zero frames" in message
    assert not target.exists()


@pytest.mark.parametrize(("args", "message"), [
    (["run", "--next", "wrong", "--json"], "argument --next"),
    (["promote", "--json"], "required: --quote"),
    (["status", "--bogus", "--json"], "unrecognized arguments: --bogus"),
])
def test_json_argument_errors_write_stdout(args, message, capsys):
    with pytest.raises(SystemExit) as error:
        main(args)
    assert error.value.code == 2
    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert set(payload) == {"error"}
    assert message in payload["error"]
    assert not captured.err


@pytest.mark.parametrize("args", [["promote"], ["probe", "--json"], ["status", "--", "--json"]])
def test_text_argument_errors_keep_usage_on_stderr(args, capsys):
    with pytest.raises(SystemExit) as error:
        main(args)
    assert error.value.code == 2
    captured = capsys.readouterr()
    assert not captured.out
    assert "usage: filmflow" in captured.err


def test_verify_compares_in_blocks_with_exact_statistics():
    class BoundedSamples(np.ndarray):
        def __getitem__(self, key):
            part = super().__getitem__(key)
            assert not isinstance(key, slice) or part.size <= 65_536
            return part

    source = np.zeros(96_000, dtype=np.float32).view(BoundedSamples)
    rendered = np.zeros(95_999, dtype=np.float32).view(BoundedSamples)
    rendered[2], rendered[-1] = 0.25, -0.5
    measured = verification.compare(source, rendered, Span(0, len(source)), 0, 0.3)
    assert measured["max_abs_error"] == 0.5
    assert measured["rms_error"] == pytest.approx(np.sqrt((0.25**2 + 0.5**2) / len(rendered)))
    assert measured["mismatched_samples"] == measured["missing_samples"] == 1
    assert not measured["passed"]


def test_lipsync_streams_mouth_crops(tmp_path, monkeypatch):
    voice, target = [tmp_path / name for name in ("voice.wav", "aligned.wav")]
    frames = [flat(170) for _ in range(12)]
    for frame in frames[5:8]:
        frame[15:20, 15:30] = 20
    take = clip(tmp_path, "mouth.mp4", frames)
    write_audio(voice, np.r_[np.zeros(tick(0.15)), tone(180, 0.15), np.zeros(tick(0.2))])

    def no_capture(*args, **kwargs):
        pytest.fail("Mouth crops must be streamed one frame at a time")

    monkeypatch.setattr(alignment, "ffmpeg", no_capture, raising=False)
    assert run("lipsync", *lipsync_args(take, voice, target)) == 0
    assert sidecar(target)["measurements"]["mouth_openings"][0]["seconds"] == pytest.approx(5 / 24)
