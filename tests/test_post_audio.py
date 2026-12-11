import json
import shutil
import subprocess
import wave
from pathlib import Path

import numpy as np
import pytest

from filmflow.cli import main
from filmflow.media.probe import BT709_FRAMES, ENCODE_COLOR, ffmpeg, probe, video_input

RATE = 16000
pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"),
                                reason="ffmpeg and ffprobe are required")


def tick(seconds):
    return round(seconds * RATE)


def write_audio(path, samples):
    pcm = np.rint(np.asarray(samples) * 32768).astype("<i2")
    with wave.open(str(path), "wb") as out:
        out.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        out.writeframes(pcm.tobytes())
    return pcm.astype(np.float32) / 32768


def read_audio(path):
    raw = ffmpeg(*video_input(path), "-map", "0:a:0", "-ar", str(RATE), "-ac", "1",
                 "-c:a", "pcm_f32le", "-f", "f32le", "-")
    return np.frombuffer(raw, dtype="<f4")


def tone(frequency, length, amplitude=0.2):
    return amplitude * np.sin(2 * np.pi * frequency * np.arange(tick(length)) / RATE)


def voice_samples():
    signal = np.zeros(tick(1.0))
    signal[tick(0.14):tick(0.28)] = tone(180, 0.14)
    signal[tick(0.57):tick(0.74)] = tone(230, 0.17)
    return signal


def run(action, *args):
    return main(["audio", action, "--rate", str(RATE), *(str(arg) for arg in args)])


def sidecar(path):
    return json.loads(Path(f"{path}.json").read_text())


def picture(path, audio=None, duration=1.5):
    source = ("-f", "lavfi", "-i", f"color=blue:s=96x54:r=24:d={duration}")
    sound = (*video_input(audio), "-map", "1:a:0", "-c:a", "pcm_f32le") if audio else ()
    ffmpeg(*source, *sound, "-map", "0:v:0", "-vf", BT709_FRAMES, *ENCODE_COLOR,
           "-threads", "1", "-c:v", "libx264", str(path))


def test_align_copies_exact_samples_and_reports_onset_and_release(tmp_path):
    voice = tmp_path / "voice.wav"
    original = write_audio(voice, voice_samples())
    take = tmp_path / "take.wav"
    write_audio(take, np.zeros(tick(1.25)))
    aligned = tmp_path / "aligned.wav"
    args = ("--voice", voice, "--take", take, "--phrase", 0.10, 0.35, "--phrase", 0.52, 0.85,
            "--voice-cue", 0.14, 0.28, "--voice-cue", 0.57, 0.74,
            "--take-cue", 0.35, 0.48, "--take-cue", 0.8, 0.93, "--out", aligned)
    assert run("align", *args) == 0
    rows = sidecar(aligned)["measurements"]["placements"]
    expected = np.zeros(tick(1.25), dtype=np.float32)
    for first, last, at in [(0.10, 0.35, 0.31), (0.52, 0.85, 0.75)]:
        expected[tick(at):tick(at) + tick(last) - tick(first)] = original[tick(first):tick(last)]
    np.testing.assert_array_equal(read_audio(aligned), expected)
    assert [row["onset_error_ms"] for row in rows] == [0.0, 0.0]
    assert [row["release_error_ms"] for row in rows] == [10.0, 40.0]
    assert run("align", *args) == 1
    assert run("align", *args, "--force") == 0


def test_align_rejects_discarded_speech_and_keeps_minimum_gap(tmp_path, capsys):
    voice, take, out = (tmp_path / name for name in ("voice.wav", "take.wav", "aligned.wav"))
    signal = voice_samples()
    signal[tick(0.4):tick(0.45)] = tone(195, 0.05)
    write_audio(voice, signal)
    write_audio(take, np.zeros(tick(1.25)))
    args = ("--voice", voice, "--take", take, "--phrase", 0.10, 0.35, "--phrase", 0.52, 0.85,
            "--take-cue", 0.2, 0.3, "--take-cue", 0.31, 0.5, "--out", out, "--min-gap", 0.10)
    assert run("align", *args) == 1
    assert "contains audible samples" in capsys.readouterr().err
    assert not out.exists()
    write_audio(voice, voice_samples())
    assert run("align", *args) == 0
    left, right = sidecar(out)["measurements"]["placements"]
    gap = right["at_sample"] - left["at_sample"] - (left["source_end_sample"] - left["source_start_sample"])
    assert gap == tick(0.10)
    assert max(abs(row["onset_error_ms"]) for row in (left, right)) > 80


def test_lipsync_measures_and_selects_mouth_openings(tmp_path):
    take, voice, out = (tmp_path / name for name in ("take.mov", "voice.wav", "aligned.wav"))
    frames = np.full((36, 54, 96), 174, dtype=np.uint8)
    frames[:, 33:34, 36:59] = 50
    for first in (7, 16, 25):
        frames[first:first + 4, 31:38, 36:59] = 22
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "gray", "-s", "96x54",
         "-r", "24", "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-threads", "1", str(take)],
        input=frames.tobytes(), check=True, capture_output=True,
    )
    original = write_audio(voice, voice_samples())
    assert run("lipsync", "--voice", voice, "--take", take, "--face-box", 24, 10, 48, 40,
               "--phrase", 0.10, 0.35, "--phrase", 0.52, 0.85,
               "--voice-cue", 0.14, 0.28, "--voice-cue", 0.57, 0.74,
               "--near", 0.30, "--near", 1.05, "--out", out) == 0
    measured = sidecar(out)["measurements"]
    rows = measured["placements"]
    assert [item["seconds"] for item in measured["mouth_openings"]] == pytest.approx([7 / 24, 16 / 24, 25 / 24])
    assert measured["selected_openings"] == [0, 2]
    assert [row["onset_seconds"] for row in rows] == pytest.approx([7 / 24, 25 / 24], abs=1 / RATE)
    placed = read_audio(out)
    for row in rows:
        a, b, dest = (row[key] for key in ("source_start_sample", "source_end_sample", "at_sample"))
        np.testing.assert_array_equal(placed[dest:dest + b - a], original[a:b])


def test_pitch_follows_curve_and_edits_only_requested_span(tmp_path):
    voice, out = tmp_path / "voice.wav", tmp_path / "pitched.wav"
    original = write_audio(voice, np.r_[tone(200, 0.1), tone(200, 0.6), tone(200, 0.1)])
    assert run("pitch", "--voice", voice, "--span", 0.1, 0.7, "--point", 0.1, 1.0,
               "--point", 0.25, 1.0, "--point", 0.45, 1.5, "--point", 0.7, 1.5,
               "--length", 1.25, "--out", out) == 0
    samples = read_audio(out)
    assert len(samples) == tick(0.95)
    np.testing.assert_array_equal(samples[:tick(0.1)], original[:tick(0.1)])
    np.testing.assert_array_equal(samples[-tick(0.1):], original[-tick(0.1):])
    for first, end, expected_hz in [(0.135, 0.235, 200), (0.62, 0.77, 300)]:
        piece = samples[tick(first):tick(end)]
        peak = np.argmax(np.abs(np.fft.rfft(piece * np.hanning(len(piece))))) * RATE / len(piece)
        assert peak == pytest.approx(expected_hz, abs=9)


def test_pitch_can_lower_and_lengthen_a_span_up_to_its_edges(tmp_path):
    voice, out = tmp_path / "voice.wav", tmp_path / "pitched.wav"
    write_audio(voice, tone(85, 0.0838125))
    assert run("pitch", "--voice", voice, "--span", 0, 0.0838125, "--point", 0, 0.5,
               "--length", 3, "--blend", 0, "--out", out) == 0
    samples = read_audio(out)
    assert len(samples) == 3 * tick(0.0838125)
    period = round(RATE / 42.5)
    full_cycle = np.corrcoef(samples[period:], samples[:-period])[0, 1]
    half = period // 2
    half_cycle = np.corrcoef(samples[half:], samples[:-half])[0, 1]
    assert full_cycle > 0.95
    assert half_cycle < 0.6
    assert np.max(np.abs(samples[-period:])) > 0.06


def test_measure_resamples_and_reads_pitch_and_inner_pause(tmp_path):
    speech, compressed, out = (tmp_path / name for name in ("speech.wav", "speech.flac", "measure.json"))
    write_audio(speech, np.r_[np.zeros(tick(0.08)), tone(220, 0.24), np.zeros(tick(0.18)),
                              tone(220, 0.24), np.zeros(tick(0.08))])
    ffmpeg(*video_input(speech), "-ar", "8000", "-c:a", "flac", str(compressed))
    assert run("measure", "--voice", compressed, "--out", out) == 0
    measured = json.loads(out.read_text())
    assert measured["duration_seconds"] == pytest.approx(0.82)
    assert measured["longest_inner_pause_seconds"] == pytest.approx(0.18)
    assert measured["pitch_hz"]["median"] == pytest.approx(220, abs=2)
    assert measured["rms_dbfs"] == pytest.approx(-19.3, abs=0.4)
    assert measured == sidecar(out)["measurements"]


def test_dialogue_verification_checks_placements_samples_and_protected_spans(tmp_path):
    voice, aligned, render = (tmp_path / name for name in ("voice.wav", "aligned.wav", "render.mov"))
    write_audio(voice, voice_samples())
    assert run("align", "--voice", voice, "--take", voice, "--phrase", 0.10, 0.35, "--phrase", 0.52, 0.85,
               "--take-cue", 0.2, 0.35, "--take-cue", 0.66, 0.8, "--out", aligned) == 0
    picture(render, aligned, duration=1)
    args = ("--render", render, "--voice", voice, "--placements", Path(f"{aligned}.json"), "--tolerance", 0)
    good = tmp_path / "good.json"
    assert run("verify", *args, "--protected", 0.17, 0.24, "--out", good) == 0
    result = json.loads(good.read_text())
    assert result["passed"] and all(row["max_abs_error"] == 0 for row in result["slices"])
    split = tmp_path / "split.json"
    assert run("verify", *args, "--protected", 0.27, 0.6, "--out", split) == 1
    broken = json.loads(split.read_text())
    assert all(row["passed"] for row in broken["slices"])
    assert not broken["protected_spans"][0]["passed"]
    shifted = tmp_path / "shifted.json"
    assert run("verify", "--render", render, "--voice", voice, "--slice", 0.10, 0.35, 0.17,
               "--tolerance", 0, "--out", shifted) == 1
    assert json.loads(shifted.read_text())["slices"][0]["mismatched_samples"] > 0


def test_mix_ducks_score_places_effect_normalizes_and_copies_picture(tmp_path):
    cut, voice, score, fx, cues, out, mux = (
        tmp_path / name for name in ("cut.mov", "voice.wav", "score.wav", "effect.wav", "cues.yaml", "mix.wav", "mux.mov")
    )
    picture(cut)
    write_audio(voice, np.r_[tone(200, 0.5, 0.1), np.zeros(tick(1.0))])
    write_audio(score, tone(440, 1.7, 0.15))
    write_audio(fx, tone(800, 0.2, 0.04))
    cues.write_text(
        "score:\n"
        "  - {file: score.wav, at: 0, end: 1.5, src: 0.1, gain_db: 0, fade_in: 0.02, fade_out: 0.03}\n"
        "sfx:\n"
        "  - {file: effect.wav, at: 1.1, end: 1.3}\n"
    )
    assert run("mix", "--cues", cues, "--cut", cut, "--dialogue", voice, "--out", out, "--mux", mux) == 0
    measured = sidecar(out)["measurements"]
    assert measured["duration_seconds"] == 1.5
    assert measured["output_lufs"] == pytest.approx(-16, abs=1)
    assert measured["mux"]["picture_copied"]
    combined = read_audio(out)
    assert len(combined) == tick(1.5)

    def amplitude(frequency, at, end):
        values = combined[tick(at):tick(end)]
        sine = np.exp(-2j * np.pi * frequency * np.arange(len(values)) / RATE)
        return abs(values @ sine) * 2 / len(values)

    assert amplitude(440, 0.2, 0.3) / amplitude(440, 0.8, 0.9) == pytest.approx(10 ** (-12 / 20), abs=0.05)
    assert amplitude(800, 1.12, 1.22) > 0.01
    assert amplitude(800, 0.8, 0.9) < 0.001
    assert probe(mux)["color_space"] == probe(cut)["color_space"] == "bt709"

    def video_hash(path):
        return ffmpeg(*video_input(path), "-map", "0:V:0", "-c", "copy", "-f", "hash", "-")

    assert video_hash(cut) == video_hash(mux)


def test_output_sidecar_cannot_replace_an_input_even_with_force(tmp_path):
    output = tmp_path / "measurement.json"
    voice = Path(f"{output}.json")
    write_audio(voice, tone(200, 0.1))
    original = voice.read_bytes()
    assert run("measure", "--voice", voice, "--out", output, "--force") == 1
    assert voice.read_bytes() == original
    assert not output.exists()


def test_invalid_sidecar_leaves_existing_output_intact(tmp_path, capsys):
    voice, output = tmp_path / "speech.wav", tmp_path / "measurement.json"
    write_audio(voice, tone(200, 0.1))
    output.write_text("existing output")
    Path(f"{output}.json").mkdir()
    assert run("measure", "--voice", voice, "--out", output, "--force") == 1
    assert "choose a regular output path" in capsys.readouterr().err
    assert output.read_text() == "existing output"
