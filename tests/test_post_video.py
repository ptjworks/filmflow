import csv
import json
import subprocess
from pathlib import Path
from shutil import which

import numpy as np
import pytest
import yaml
from PIL import Image, ImageFilter

from filmflow.cli import main
from filmflow.media.probe import ffmpeg, probe, video_input
from filmflow.post.video.io import Video
from filmflow.post.video.motion import lock_matrices

pytestmark = pytest.mark.skipif(not which("ffmpeg") or not which("ffprobe"), reason="needs FFmpeg")

WIDTH, HEIGHT, FRAMES = 96, 54, 24


def clip(directory, name, images, *, audio=False, rate="24"):
    path = directory / name
    frames = np.stack(images)
    h, w = frames.shape[1:3]
    sound = ["-f", "lavfi", "-i", "sine=duration=1", "-c:a", "aac"] if audio else []
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-filter_threads", "1",
                    "-f", "rawvideo", "-pixel_format", "rgb24", "-video_size", f"{w}x{h}", "-framerate", rate,
                    "-i", "pipe:0", *sound, "-c:v", "libx264rgb", "-threads", "1",
                    "-preset", "ultrafast", "-crf", "0", str(path)],
                   input=frames.tobytes(), check=True, capture_output=True)
    return path


def rgb(gray):
    return np.repeat(np.asarray(gray, dtype=np.uint8)[..., None], 3, axis=-1)


def flat(level):
    return np.full((HEIGHT, WIDTH, 3), level, np.uint8)


def texture(size=(WIDTH, HEIGHT)):
    rng = np.random.default_rng(10)
    tiles = rng.integers(24, 205, (18, 32), dtype=np.uint8)
    image = Image.fromarray(tiles).resize(size, Image.Resampling.BICUBIC)
    return rgb(image)


def blur(array, radius):
    return np.asarray(Image.fromarray(array).filter(ImageFilter.GaussianBlur(radius)))


def cli(group, action, source, out, *options):
    return main([group, action, str(source), "--out", str(out), *map(str, options)])


def report(out):
    data = json.loads(Path(f"{out}.json").read_text())
    assert data.keys() >= {"command", "inputs", "parameters", "measurements", "warnings"}
    return data["measurements"]


def read(path):
    with Video(path).frames() as frames:
        return np.stack(list(frames))


def timestamps(path):
    result = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_frames",
                             "-show_entries", "frame=pts_time", "-of", "json", str(path)],
                            check=True, capture_output=True)
    return [row["pts_time"] for row in json.loads(result.stdout)["frames"]]


def audio_hash(path):
    return ffmpeg(*video_input(path), "-map", "0:a:0", "-c", "copy", "-f", "hash", "pipe:1")


def mae(a, b):
    return np.abs(np.subtract(a, b, dtype=np.int16)).mean()


def test_colour_match(tmp_path):
    source, reference = tmp_path / "source.png", tmp_path / "reference.png"
    Image.fromarray(flat(70)).save(source)
    Image.fromarray(np.full((HEIGHT, WIDTH, 3), (150, 105, 85), np.uint8)).save(reference)
    out = tmp_path / "match.yaml"
    assert cli("colour", "match", source, out, "--reference", reference) == 0
    correction, = yaml.safe_load(out.read_text())["corrections"]
    measurements = report(out)
    expected = np.subtract(measurements["reference_lab"]["mean"], measurements["source_lab"]["mean"])
    assert expected.min() > 5
    assert [correction[key] for key in ("l_offset", "a_offset", "b_offset")] == pytest.approx(expected)
    assert (correction["start"], correction["stop"]) == (0, 1)


def test_colour_match_apply_video_segment(tmp_path):
    source = clip(tmp_path, "source.mp4", [flat(75)] * FRAMES)
    reference = clip(tmp_path, "reference.mp4", [flat(50), flat(145)] * (FRAMES // 2))
    out = tmp_path / "match.mp4"
    assert cli("colour", "match", source, out, "--reference", reference, "--reference-frame", 1,
               "--start", 5, "--stop", 10, "--sample-every", 2, "--apply") == 0
    assert report(out)["source_lab"]["sampled_frames"] == 3
    assert read(out)[:, HEIGHT // 2, WIDTH // 2, 0].astype(int) == pytest.approx(
        [75] * 5 + [145] * 5 + [75] * 14, abs=2)


def test_colour_apply_keeps_audio_and_grades_feathered_range(tmp_path):
    source = clip(tmp_path, "source.mp4", [flat(95)] * FRAMES, audio=True, rate="24000/1001")
    recipe = tmp_path / "recipe.yaml"
    recipe.write_text(yaml.safe_dump({"corrections": [
        {"start": 6, "stop": 18, "l_offset": 30, "strength": 0.5,
         "ellipse": [48, 27, 28, 20], "feather": 0.5},
    ]}))
    out = tmp_path / "graded.mp4"
    assert cli("colour", "apply", source, out, recipe) == 0
    assert report(out)["frames"] == FRAMES
    tags = probe(out)
    assert [tags[key] for key in ("color_space", "color_transfer", "color_primaries", "color_range")] == [
        "bt709", "bt709", "bt709", "tv"]
    assert timestamps(out) == timestamps(source)
    assert audio_hash(out) == audio_hash(source)
    frames = read(out)
    assert frames[5, 27, 48].mean() == pytest.approx(95, abs=2)
    assert frames[18, 27, 48].mean() == pytest.approx(95, abs=2)
    center, edge, outside = frames[9, 27, [48, 69, 85], 0]
    assert center > edge + 8 and edge > outside + 8
    assert outside == pytest.approx(95, abs=2)


def test_colour_lut_fits_and_applies_matching_frames(tmp_path):
    pytest.importorskip("scipy")
    y, x = np.indices((HEIGHT, WIDTH))
    image = np.stack((30 + x, 40 + 2 * y, 50 + (x + y) % 90), axis=-1).astype(np.uint8)
    graded = image + np.array([21, 4, 34], dtype=np.uint8)
    source = clip(tmp_path, "source.mp4", [image] * FRAMES)
    reference = clip(tmp_path, "reference.mp4", [flat(0), *([graded] * (FRAMES - 1))])
    cube = tmp_path / "match.cube"
    assert cli("colour", "lut", source, cube, "--reference", reference, "--reference-start", 1,
               "--stop", FRAMES - 1, "--size", 5, "--max-samples", 3) == 0
    assert cube.read_text().splitlines()[0] == "LUT_3D_SIZE 5"
    measurements = report(cube)
    assert measurements["sampled_frames"] == 3
    assert measurements["training_rgb_mae_after"] < 0.1 * measurements["training_rgb_mae_before"]
    out = tmp_path / "graded.mp4"
    assert cli("colour", "apply", source, out, cube) == 0
    assert mae(read(out)[0], graded) < 3


def test_frames_dupes(tmp_path):
    levels = list(range(30, 30 + 5 * FRAMES, 5))
    levels[5:7] = [levels[4] + 1, levels[4] + 1]
    source = clip(tmp_path, "source.mp4", [flat(level) for level in levels])
    out = tmp_path / "repeats.csv"
    assert cli("frames", "dupes", source, out, "--mean-limit", 1.1) == 0
    assert report(out)["frame_indices"] == [5, 6]
    with out.open(newline="") as stream:
        assert [int(row["frame"]) for row in csv.DictReader(stream)] == [5, 6]


@pytest.mark.parametrize("levels,duplicates", [([30, 30, 30, 90], 2), ([30] * 4, 3)])
def test_frames_dupes_warns_only_for_a_majority(tmp_path, capsys, levels, duplicates):
    source = clip(tmp_path, "source.mp4", [flat(level) for level in levels])
    out = tmp_path / "repeats.csv"
    assert cli("frames", "dupes", source, out) == 0
    data = json.loads(Path(f"{out}.json").read_text())
    assert data["measurements"]["duplicates"] == duplicates
    err = capsys.readouterr().err
    if duplicates > 2:
        warning, = data["warnings"]
        assert "static or very slow" in warning and "meant for moving shots" in warning
        assert err.splitlines() == [f"Warning: {warning}"]
    else:
        assert not data["warnings"] and not err


def test_frames_repair_interpolates_only_isolated_repeat(tmp_path):
    pytest.importorskip("cv2")
    image = blur(texture(), 1)
    expected = [np.roll(image, i, axis=1) for i in range(FRAMES)]
    pictures = expected.copy()
    pictures[6] = pictures[5]
    pictures[12:14] = [pictures[11]] * 2
    source = clip(tmp_path, "source.mp4", pictures)
    out = tmp_path / "repair.mp4"
    assert cli("frames", "repair", source, out, "--motion-min", 1) == 0
    assert report(out)["repaired_indices"] == [6]
    repaired = read(out)
    assert len(repaired) == FRAMES
    region = np.s_[8:-8, 8:-8]
    assert mae(repaired[6][region], expected[6][region]) < 0.65 * mae(pictures[6][region], expected[6][region])
    assert mae(repaired[12][region], pictures[12][region]) < 2


def phase_offset(cv, a, b):
    window = cv.createHanningWindow(a.shape[::-1], cv.CV_32F)
    shift, _ = cv.phaseCorrelate(a.astype(np.float32) * window, b.astype(np.float32) * window)
    return shift


def test_frames_stabilize_removes_random_jitter(tmp_path):
    cv = pytest.importorskip("cv2")
    size = (320, 180)
    image = texture(size)
    shifts = np.random.default_rng(42).integers(-3, 4, (48, 2))
    pictures = [cv.warpAffine(image, np.float32([[1, 0, x], [0, 1, y]]), size,
                              borderMode=cv.BORDER_REFLECT_101) for x, y in shifts]
    source = clip(tmp_path, "source.mp4", pictures)
    out = tmp_path / "stable.mp4"
    assert cli("frames", "stabilize", source, out) == 0

    original, stabilized = (read(path)[:, 16:-16, 16:-16, 0] for path in (source, out))
    reference = original[0]
    before, after = (np.linalg.norm([phase_offset(cv, reference, frame) for frame in frames], axis=1).mean()
                     for frames in (original, stabilized))
    print(f"Mean drift from decoded source frame 0: {before:.3f} px before, {after:.3f} px after")
    assert before > 2
    assert after < 0.5

    measurements = report(out)
    assert measurements["registered_frames"] == len(stabilized) == len(shifts)
    assert measurements["fallback_frames"] == 0


def test_frames_stabilize_warns_when_registration_fails(tmp_path):
    cv = pytest.importorskip("cv2")
    image = texture()
    reference = tmp_path / "reference.png"
    Image.fromarray(image).save(reference)
    shifted = cv.warpAffine(image, np.float32([[1, 0, 3], [0, 1, -2]]), (WIDTH, HEIGHT),
                            borderMode=cv.BORDER_REFLECT_101)
    pictures = [flat(110), *([shifted] * 8), flat(110), *([image] * 13), flat(110)]
    source = clip(tmp_path, "source.mp4", pictures)
    out = tmp_path / "stable.mp4"
    assert cli("frames", "stabilize", source, out, "--reference", reference, "--smooth", 3,
               "--box", 12, 8, 65, 35) == 0
    data = json.loads(Path(f"{out}.json").read_text())
    stats = data["measurements"]
    assert stats["frames"] == len(pictures)
    assert stats["fallback_frames"] == 3
    assert any(f"3 of {len(pictures)} frames" in warning and "neighbouring" in warning for warning in data["warnings"])
    assert stats["first_registration"] == 1 and stats["last_registration"] == len(pictures) - 2
    assert [stats["first_matrix"][0][2], stats["last_matrix"][0][2]] == pytest.approx([-3, 0], abs=0.25)


def test_stabilize_median_only_affects_missing_registrations():
    samples = [(i, np.array([[1, 0, x], [0, 1, 0]])) for i, x in ((1, 0), (2, 8), (3, 0), (5, 4))]
    assert lock_matrices(samples, 7, smooth=0)[:, 0, 2].tolist() == [0, 0, 8, 0, 2, 4, 4]
    assert lock_matrices(samples, 7, smooth=5)[:, 0, 2].tolist() == [0, 0, 8, 0, 3, 4, 4]


def test_frames_align_changes_canvas_and_fits_constant_similarity(tmp_path):
    cv = pytest.importorskip("cv2")
    image = texture()
    target_size = (87, 49)
    transform = np.float32([[0.94, 0, -1], [0, 0.94, -1]])
    target = cv.warpAffine(image, transform, target_size, flags=cv.INTER_CUBIC)
    source = clip(tmp_path, "source.mp4", [image] * FRAMES)
    reference = clip(tmp_path, "reference.mp4", [target] * FRAMES)
    out = tmp_path / "aligned.mp4"
    assert cli("frames", "align", source, out, "--reference", reference, "--sample-every", 4) == 0
    stats = report(out)
    assert stats["model_order"] == 0
    assert np.array(stats["first_matrix"]) == pytest.approx(transform, abs=0.75)
    frames = read(out)
    assert frames.shape == (FRAMES, target_size[1], target_size[0], 3)
    assert mae(frames[10, 5:-5, 5:-5], target[5:-5, 5:-5]) < 7


def test_frames_align_constant_zoom_matches_reference_edges(tmp_path):
    cv = pytest.importorskip("cv2")
    width, height = size = (320, 180)
    image = texture(size)
    center = (np.array(size) - 1) / 2
    zoom = cv.getRotationMatrix2D(tuple(center), 0, 1.013)
    zoomed = cv.warpAffine(image, zoom, size, flags=cv.INTER_CUBIC)
    source = clip(tmp_path, "source.mp4", [zoomed] * FRAMES)
    reference = clip(tmp_path, "reference.mp4", [image] * FRAMES)
    out = tmp_path / "aligned.mp4"
    assert cli("frames", "align", source, out, "--reference", reference, "--sample-every", 4) == 0
    stats = report(out)
    assert stats["model_order"] == 0

    corners = np.array([[0, 0, 1], [width - 1, 0, 1], [0, height - 1, 1], [width - 1, height - 1, 1]])
    expected = corners @ cv.invertAffineTransform(zoom).T
    for matrix in (stats["first_matrix"], stats["last_matrix"]):
        assert np.linalg.norm(corners @ np.array(matrix).T - expected, axis=1).max() < 0.5

    decoded = read(out)[FRAMES // 2, ..., 0]
    shifts = []
    for y in (6, height - 54):
        for x in (6, width - 54):
            corner = np.s_[y:y + 48, x:x + 48]
            shifts.append(phase_offset(cv, image[corner][..., 0], decoded[corner]))
    edge_drift = np.linalg.norm(shifts, axis=1).max()
    print(f"Maximum drift in decoded corner patches after alignment: {edge_drift:.3f} px")
    assert edge_drift < 0.5


def test_frames_seam_reduces_cut_residual_and_preserves_timing(tmp_path):
    pytest.importorskip("cv2")
    image = blur(texture(), 0.8)
    cut = FRAMES // 2
    pictures = [np.roll(image, i, axis=1) for i in range(FRAMES)]
    for i in range(cut, FRAMES):
        pictures[i] = np.roll(pictures[i], 4, axis=1) + 16
    source = clip(tmp_path, "source.mp4", pictures)
    out = tmp_path / "seam.mp4"
    assert cli("frames", "seam", source, out, "--cut", cut, "--span", 4) == 0
    stats = report(out)
    assert stats["residual_shift_p95_px"] > 2
    assert stats["outgoing_ramp_frames"] == stats["incoming_ramp_frames"] == 4
    assert timestamps(out) == timestamps(source)
    fixed = read(out)
    region = np.s_[8:-8, 12:-12]
    before = mae(np.roll(pictures[cut - 1], 1, axis=1)[region], pictures[cut][region])
    after = mae(np.roll(fixed[cut - 1], 1, axis=1)[region], fixed[cut][region])
    assert after < 0.35 * before
    assert mae(fixed[cut + 4], pictures[cut + 4]) < 3


def test_frames_detail_removes_pulse_but_preserves_lasting_change(tmp_path):
    pytest.importorskip("cv2")
    pytest.importorskip("scipy")
    image = texture()
    soft = blur(image, 1.3)
    pictures = [image] * 14 + [soft] * 10
    pictures[6] = soft
    source = clip(tmp_path, "source.mp4", pictures)
    out = tmp_path / "detail.mp4"
    assert cli("frames", "detail", source, out, "--max-gain", 2) == 0
    assert report(out)["adjusted_frames"] == 1
    fixed = read(out)
    assert mae(fixed[6], image) < 0.8 * mae(soft, image)
    assert mae(fixed[14], soft) < 3


def test_frames_textpatch_tracks_native_detail_at_different_size(tmp_path):
    pytest.importorskip("cv2")
    native_pictures, restored_pictures = [], []
    start, end, x, y = 3, 16, 8, 8
    stamp = np.array([[85, 85, 190, 85, 85], [190, 85, 190, 85, 190],
                      [190, 190, 190, 190, 190], [190, 85, 190, 85, 190]], dtype=np.uint8)
    for i in range(FRAMES):
        left = x + max(0, (i - start) // 2)
        original = np.full((HEIGHT // 2, WIDTH // 2), 85, np.uint8)
        original[y:y + 4, left:left + 5] = stamp
        native_pictures.append(rgb(original))
        restored_pictures.append(flat(140))
    native = clip(tmp_path, "native.mp4", native_pictures)
    source = clip(tmp_path, "source.mp4", restored_pictures)
    out = tmp_path / "patched.mp4"
    assert cli("frames", "textpatch", source, out, "--native", native, "--reference-start", start,
               "--start", start, "--stop", end, "--box", 2*x - 2, 2*y - 2, 14, 12, "--search-radius", 5) == 0
    assert report(out)["patched_frames"] == end - start
    frames = read(out)
    slide = 2 * ((end - 1 - start) // 2)
    assert frames[end - 1, 2*y:2*y + 8, 2*x + slide:2*x + slide + 10].std() > 16
    assert frames[end - 1, 30:, :].mean() == pytest.approx(140, abs=2)
    assert frames[end].mean() == pytest.approx(140, abs=2)


def test_frames_qa_flags_local_colour_spike_and_writes_bundle(tmp_path):
    pytest.importorskip("cv2")
    image = texture()
    pictures = [image] * FRAMES
    pictures[9] = image + 35
    source = clip(tmp_path, "source.mp4", pictures)
    reference = clip(tmp_path, "reference.mp4", [image] * FRAMES)
    out = tmp_path / "qa"
    assert cli("frames", "qa", source, out, "--reference", reference, "--strips", 2) == 0
    strips = report(out)["strips"]
    assert strips[0]["center_frame"] == 9
    with (out / "frames.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == FRAMES
    assert "colour_delta_e" in rows[9]["flags"]
    assert not rows[2]["flags"]
    flagged = {int(row["frame"]) for row in rows if row["flags"]}
    assert {strip["center_frame"] for strip in strips} <= flagged
    summary = (out / "summary.md").read_text().splitlines()
    assert {int(line.split("|")[1]) for line in summary if line.startswith("| ")
            and line.split("|")[1].strip().isdigit()} == flagged
    assert sorted(path.name for path in out.glob("strip-*.jpg")) == [strip["file"] for strip in strips]
    for artifact in strips:
        with Image.open(out / artifact["file"]) as strip:
            assert strip.format == "JPEG"


def test_frames_qa_writes_no_strips_for_unflagged_clip(tmp_path):
    pytest.importorskip("cv2")
    source = clip(tmp_path, "source.mp4", [flat(90)] * 4)
    out = tmp_path / "qa"
    assert cli("frames", "qa", source, out) == 0
    data = report(out)
    assert data["flagged_frames"] == 0 and data["strips"] == []
    assert not list(out.glob("strip-*.jpg"))
    summary = (out / "summary.md").read_text()
    assert "Flagged 0." in summary and "| Frame |" not in summary and "strip-" not in summary


def test_output_protection_and_failed_render(tmp_path, capsys):
    source = clip(tmp_path, "source.mp4", [flat(95)] * FRAMES)
    recipe = tmp_path / "recipe.yaml"
    recipe.write_text("corrections: [{start: 20, stop: 25, l_offset: 10}]")
    assert cli("colour", "apply", source, source, recipe, "--force") == 1
    assert "output must not replace an input" in capsys.readouterr().err
    out = tmp_path / "output.mp4"
    out.write_bytes(b"existing output")
    assert cli("colour", "apply", source, out, recipe) == 1
    assert "pass --force" in capsys.readouterr().err
    assert cli("colour", "apply", source, out, recipe, "--force") == 1
    assert "range extends past the end" in capsys.readouterr().err
    assert out.read_bytes() == b"existing output"
    assert not Path(f"{out}.json").exists()
