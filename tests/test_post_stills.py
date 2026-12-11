from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

from filmflow.cli import main
from filmflow.config import FilmflowError
from filmflow.post import common


def _textured_base(width: int = 96, height: int = 64) -> np.ndarray:
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    r = 60 + 40 * np.sin(xx / 4.0) + 20 * np.cos(yy / 5.0)
    g = 80 + 35 * np.cos(xx / 6.0) + 25 * np.sin(yy / 3.5)
    b = 95 + 30 * np.sin((xx + yy) / 5.0)
    return np.clip(np.stack([r, g, b], axis=-1), 0, 255).astype(np.uint8)


def _save(array: np.ndarray, path: Path) -> Path:
    Image.fromarray(array, mode="RGB").save(path)
    return path


def _load(path: Path) -> np.ndarray:
    with Image.open(path) as image:
        return np.asarray(image.convert("RGB"), dtype=np.uint8)


def test_still_patch_auto_preserves_unmodified_pixels(tmp_path, capsys):
    pytest.importorskip("scipy")
    base = _textured_base(96, 64)
    edited = base.copy()
    # Small global model drift below threshold everywhere.
    edited = np.clip(edited.astype(np.int16) + 3, 0, 255).astype(np.uint8)
    # Real edit in the center.
    edited[24:40, 40:56] = (230, 40, 35)

    orig_path = _save(base, tmp_path / "orig.png")
    edit_path = _save(edited, tmp_path / "edit.png")
    out_path = tmp_path / "patched.png"

    rc = main([
        "still",
        "patch",
        str(orig_path),
        str(edit_path),
        "--out",
        str(out_path),
        "--threshold",
        "14",
        "--diff-blur",
        "1",
        "--closing",
        "1",
        "--grow",
        "2",
        "--feather",
        "2",
        "--align",
        "none",
    ])
    assert rc == 0
    assert str(out_path) in capsys.readouterr().out
    assert out_path.is_file()

    report = json.loads(Path(f"{out_path}.json").read_text(encoding="utf-8"))
    assert report["command"] == "still patch"
    assert report["measurements"]["patched_pixels"] > 100
    assert report["measurements"]["bbox"] is not None

    result = _load(out_path)
    # Center of the edit is copied from edited.
    assert tuple(result[32, 48]) == (230, 40, 35)
    # Distant border pixels are bit-for-bit identical to original (no +3 drift).
    assert np.array_equal(result[:8, :], base[:8, :])
    assert np.array_equal(result[-8:, :], base[-8:, :])

    # Refuse overwrite unless --force; refuse replacing input.
    assert main(["still", "patch", str(orig_path), str(edit_path), "--out", str(out_path)]) == 1
    assert main(["still", "patch", str(orig_path), str(edit_path), "--out", str(orig_path), "--force"]) == 1
    assert main(["still", "patch", str(orig_path), str(edit_path), "--out", str(out_path), "--force", "--align", "none"]) == 0


def test_still_patch_repeatable_boxes_limit_edit(tmp_path):
    pytest.importorskip("scipy")
    base = _textured_base(96, 64)
    edited = base.copy()
    edited[12:24, 8:20] = (240, 220, 30)    # inside box 1
    edited[26:38, 42:54] = (30, 240, 220)   # outside boxes (must stay original)
    edited[40:52, 72:84] = (220, 30, 240)   # inside box 2

    orig_path = _save(base, tmp_path / "orig.png")
    edit_path = _save(edited, tmp_path / "edit.png")
    out_path = tmp_path / "boxed.png"

    rc = main([
        "still",
        "patch",
        str(orig_path),
        str(edit_path),
        "--out",
        str(out_path),
        "--box",
        "4",
        "8",
        "20",
        "20",
        "--box",
        "68",
        "36",
        "20",
        "20",
        "--grow",
        "1",
        "--feather",
        "1",
        "--closing",
        "1",
        "--align",
        "none",
    ])
    assert rc == 0
    result = _load(out_path)
    assert tuple(result[18, 14]) == (240, 220, 30)
    assert tuple(result[46, 78]) == (220, 30, 240)
    # Middle edit was outside both boxes, so original pixels are untouched.
    assert np.array_equal(result[26:38, 42:54], base[26:38, 42:54])


def test_still_patch_mask_and_shift_alignment(tmp_path):
    pytest.importorskip("scipy")
    ndi = pytest.importorskip("scipy.ndimage")

    base = _textured_base(96, 64)
    # Build edited image: paint a bright patch, then shift the whole edited image by (dx=3, dy=-2).
    unshifted = base.copy()
    unshifted[22:42, 38:58] = (40, 90, 245)
    shifted = ndi.shift(unshifted.astype(np.float32), (2, -3, 0), order=1, mode="nearest")
    shifted_u8 = np.clip(shifted + 0.5, 0, 255).astype(np.uint8)

    mask = Image.new("L", (96, 64), 0)
    ImageDraw.Draw(mask).rectangle((38, 22, 57, 41), fill=255)
    mask_path = tmp_path / "mask.png"
    mask.save(mask_path)

    orig_path = _save(base, tmp_path / "orig.png")
    edit_path = _save(shifted_u8, tmp_path / "edit.png")
    out_path = tmp_path / "masked.png"

    rc = main([
        "still",
        "patch",
        str(orig_path),
        str(edit_path),
        "--out",
        str(out_path),
        "--mask",
        str(mask_path),
        "--align",
        "shift",
        "--search",
        "6",
        "--ring",
        "16",
        "--feather",
        "2",
    ])
    assert rc == 0
    report = json.loads(Path(f"{out_path}.json").read_text(encoding="utf-8"))
    assert report["measurements"]["alignment"]["offset"] == [-3, 2]
    assert report["measurements"]["alignment"]["ref_diff_after"] < report["measurements"]["alignment"]["ref_diff_before"]

    result = _load(out_path)
    # Core inside the mask receives the aligned blue patch.
    assert result[32, 48, 2] > 230 and result[32, 48, 0] < 60
    # Corners far outside the mask stay identical to original.
    assert np.array_equal(result[:6, :6], base[:6, :6])


def test_still_patch_affine_and_resize_warning(tmp_path):
    pytest.importorskip("scipy")
    base = _textured_base(128, 96)
    edited = base.copy()
    edited[36:60, 52:76] = (240, 120, 30)
    # Save edited at a slightly different size to exercise automatic resize + warning.
    orig_path = _save(base, tmp_path / "orig.png")
    edit_path = tmp_path / "edit_small.png"
    Image.fromarray(edited, mode="RGB").resize((120, 90), Image.Resampling.LANCZOS).save(edit_path)
    out_path = tmp_path / "affine.png"

    rc = main([
        "still",
        "patch",
        str(orig_path),
        str(edit_path),
        "--out",
        str(out_path),
        "--box",
        "48",
        "32",
        "32",
        "32",
        "--align",
        "affine",
        "--search",
        "4",
        "--grow",
        "1",
        "--feather",
        "2",
    ])
    assert rc == 0
    report = json.loads(Path(f"{out_path}.json").read_text(encoding="utf-8"))
    assert any("Resized edited image" in w for w in report["warnings"])
    assert "affine" in report["measurements"]["alignment"]
    result = _load(out_path)
    assert result[48, 64, 0] > 200
    assert np.array_equal(result[:10, :], base[:10, :])


def test_still_patch_validation_errors(tmp_path):
    pytest.importorskip("scipy")
    orig_path = _save(_textured_base(64, 48), tmp_path / "orig.png")
    edit_path = _save(_textured_base(64, 48), tmp_path / "edit.png")
    bad_mask = tmp_path / "bad_mask.png"
    Image.new("L", (32, 24), 255).save(bad_mask)

    assert main(["still", "patch", str(orig_path), str(edit_path), "--out", str(tmp_path / "o1.png"), "--mask", str(bad_mask)]) == 1
    assert main(["still", "patch", str(orig_path), str(edit_path), "--out", str(tmp_path / "o2.png"), "--box", "50", "0", "30", "20"]) == 1
    assert main(["still", "patch", str(tmp_path / "missing.png"), str(edit_path), "--out", str(tmp_path / "o3.png")]) == 1


def test_still_fill_smooth_box_and_mask(tmp_path, capsys):
    pytest.importorskip("scipy")
    img = np.full((60, 80, 3), (40, 120, 130), dtype=np.uint8)
    img[26:34, 36:44] = (245, 20, 210)  # unwanted magenta mark
    src = _save(img, tmp_path / "mark.png")
    out = tmp_path / "clean.png"

    rc = main(["still", "fill", str(src), "--out", str(out), "--box", "36", "26", "8", "8", "--mode", "smooth"])
    assert rc == 0
    assert str(out) in capsys.readouterr().out
    report = json.loads(Path(f"{out}.json").read_text(encoding="utf-8"))
    assert report["command"] == "still fill"
    assert report["measurements"]["filled_pixels"] == 64

    result = _load(out)
    # Mark is replaced cleanly with surrounding teal color.
    assert np.max(np.abs(result[26:34, 36:44].astype(int) - np.array([40, 120, 130]))) <= 2
    # Outside the box is pixel-identical.
    assert np.array_equal(result[:20, :], img[:20, :])

    # Mask mode with box intersection.
    mask = Image.new("L", (80, 60), 0)
    ImageDraw.Draw(mask).rectangle((36, 26, 43, 33), fill=255)
    mask_path = tmp_path / "mask.png"
    mask.save(mask_path)
    out2 = tmp_path / "clean_mask.png"
    assert main(["still", "fill", str(src), "--out", str(out2), "--mask", str(mask_path)]) == 0
    assert np.max(np.abs(_load(out2)[26:34, 36:44].astype(int) - np.array([40, 120, 130]))) <= 2


def test_still_fill_rows_recovers_vertical_gradient(tmp_path):
    pytest.importorskip("scipy")
    h, w = 60, 80
    yy = np.arange(h, dtype=np.float32)[:, None]
    clean = np.zeros((h, w, 3), dtype=np.uint8)
    clean[..., 0] = np.clip(20 + 3 * yy, 0, 255).astype(np.uint8)
    clean[..., 1] = np.clip(50 + 2 * yy, 0, 255).astype(np.uint8)
    clean[..., 2] = 110

    striped = clean.copy()
    striped[26:31, :] = (240, 20, 20)  # horizontal stripe to remove
    src = _save(striped, tmp_path / "striped.png")
    out = tmp_path / "fixed.png"

    rc = main([
        "still",
        "fill",
        str(src),
        "--out",
        str(out),
        "--box",
        "0",
        "26",
        str(w),
        "5",
        "--mode",
        "rows",
    ])
    assert rc == 0
    result = _load(out)
    assert np.max(np.abs(result[26:31, :].astype(int) - clean[26:31, :].astype(int))) <= 1
    assert np.array_equal(result[:26, :], clean[:26, :])
    assert np.array_equal(result[31:, :], clean[31:, :])


def test_still_fill_validation_errors(tmp_path):
    pytest.importorskip("scipy")
    src = _save(np.full((40, 60, 3), 100, dtype=np.uint8), tmp_path / "img.png")
    assert main(["still", "fill", str(src), "--out", str(tmp_path / "o1.png")]) == 1
    assert main(["still", "fill", str(src), "--out", str(tmp_path / "o2.png"), "--box", "0", "0", "60", "40"]) == 1


def test_still_commands_report_missing_optional_scipy(tmp_path, monkeypatch, capsys):
    src = _save(np.full((32, 32, 3), 80, dtype=np.uint8), tmp_path / "a.png")
    dst = tmp_path / "b.png"

    def missing(module: str, extra: str = "post"):
        raise FilmflowError(f"This command needs {module}. Install it with: pip install 'filmflow[{extra}]'")

    monkeypatch.setattr(common, "need", missing)
    assert main(["still", "fill", str(src), "--out", str(dst), "--box", "4", "4", "8", "8"]) == 1
    assert "filmflow[post]" in capsys.readouterr().err
    # Module import itself never requires scipy at top level.
    assert "filmflow.post.stills" in sys.modules
