"""Exercise the paired-frame checks with real PPM and PNG encodings."""

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from PIL import Image, ImageDraw

from hamr.direct.quality import comparison, inspect_frames


def _gray(path: Path, level: int, size: tuple[int, int] = (40, 20)) -> Path:
    Image.new("RGB", size, (level,) * 3).save(path)
    return path


def test_hold_and_exposure_jump_are_located_without_rejecting_clip(tmp_path: Path) -> None:
    levels = [40, 42, 42, 43, 202, 204]
    paths = [_gray(tmp_path / f"{i}.ppm", level) for i, level in enumerate(levels)]
    report = inspect_frames(paths, 40, 20)
    assert json.loads(json.dumps(report, allow_nan=False)) == report
    assert report["frames"] == 6
    assert report["mean_luma"] == pytest.approx(sum(levels) / (6 * 255))
    assert report["min_luma"] == pytest.approx(40 / 255)
    assert report["max_luma"] == pytest.approx(204 / 255)
    assert report["mean_adjacent_delta"] == pytest.approx(164 / (5 * 255))
    assert report["max_luma_jump"] == pytest.approx(159 / 255)
    assert report["max_adjacent_delta"] == pytest.approx(159 / 255)
    assert report["frozen_frames"] == report["unstable_frames"] == 1
    assert report["frozen_offsets"] == [2]
    assert report["unstable_offsets"] == [4]


def test_equal_mean_but_abrupt_spatial_change(tmp_path: Path) -> None:
    a, b = tmp_path / "left.png", tmp_path / "right.png"
    values = np.zeros((32, 64, 3), dtype=np.uint8)
    values[:, 32:] = 255
    Image.fromarray(values).save(a)
    Image.fromarray(values[:, ::-1]).save(b)
    report = inspect_frames([a, b], 64, 32)
    assert report["max_luma_jump"] == 0
    assert report["near_black_fraction"] == report["near_white_fraction"] == 0.5
    assert report["frozen_frames"] == 0
    assert report["max_adjacent_delta"] == 1
    assert report["unstable_offsets"] == [1]


def test_single_frame_has_no_transitions(tmp_path: Path) -> None:
    frame = _gray(tmp_path / "one.png", 110)
    report = inspect_frames([frame], 40, 20)
    json.dumps(report, allow_nan=False)
    assert report["frames"] == 1
    assert report["mean_adjacent_delta"] == report["max_luma_jump"] == 0
    assert report["frozen_frames"] == report["unstable_frames"] == 0


@pytest.mark.parametrize("level", [0, 4, 251, 255])
def test_reject_nearly_blank_even_with_a_few_bright_or_dark_pixels(
    tmp_path: Path, level: int
) -> None:
    path = tmp_path / "blank.png"
    values = np.full((20, 40, 3), level, dtype=np.uint8)
    values[0, :4] = 128  # Exactly 99.5% of the field is near a limit.
    Image.fromarray(values).save(path)
    with pytest.raises(ValueError, match="blank.png"):
        inspect_frames([_gray(tmp_path / "valid.ppm", 64), path], 40, 20)
    values[0, 4] = 128
    Image.fromarray(values).save(path)
    assert inspect_frames([path], 40, 20)["frames"] == 1


def test_invalid_input_and_late_decode_error(tmp_path: Path) -> None:
    good = _gray(tmp_path / "good.png", 110)
    bad = tmp_path / "truncated.ppm"
    bad.write_bytes(b"P6\n40 20\n255\n\xff\x40")
    for paths, w, h in (
        ([], 40, 20),
        ([good], 20, 40),
        ([good], 0, 20),
        ([good, bad], 40, 20),
        ([tmp_path / "missing.png"], 40, 20),
    ):
        with pytest.raises(ValueError):
            inspect_frames(paths, w, h)


def test_comparison_preserves_pixels_backend_order_and_absolute_labels(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    labels = []
    original = ImageDraw.ImageDraw.text

    def capture(self: ImageDraw.ImageDraw, xy: Any, text: str, **kwargs: Any) -> None:
        labels.append(text)
        original(self, xy, text, **kwargs)

    monkeypatch.setattr(ImageDraw.ImageDraw, "text", capture)
    metal = [_gray(tmp_path / f"{i}.ppm", 60 + i) for i in range(4)]
    cycles = [_gray(tmp_path / f"{i}.png", 90 + i) for i in range(4)]
    out = tmp_path / "review" / "comparison.png"
    comparison(metal, cycles, 98, out)
    with Image.open(out) as sheet:
        pixels = np.asarray(sheet)
    last_row = -1
    for i in (0, 2, 3):
        x = []
        for base in (60, 90):
            rows, cols = np.nonzero(np.all(pixels == base + i, axis=2))
            assert len(rows) == 40 * 20
            assert np.ptp(rows) == 19 and np.ptp(cols) == 39
            x.append(int(cols[0]))
            top = int(rows[0])
            if base == 60:
                assert top > last_row
                last_row = top
            else:
                assert top == last_row
        assert x[0] < x[1]
        assert f"FRAME {98 + i:06d}" in labels
    assert "Metal" in labels and "Blender Cycles" in labels
    assert "FRAME 000099" not in labels
    with pytest.raises(FileExistsError):
        comparison(metal, cycles, 98, out)


def test_invalid_pairs_do_not_write_a_partial_sheet(tmp_path: Path) -> None:
    a = _gray(tmp_path / "a.ppm", 100)
    b = _gray(tmp_path / "b.png", 80)
    small = _gray(tmp_path / "small.png", 100, (20, 10))
    out = tmp_path / "sheet.png"
    for left, right, start in (([], [], 0), ([a], [], 0), ([a], [b], -1), ([a, a], [b, small], 0)):
        with pytest.raises(ValueError):
            comparison(left, right, start, out)
        assert not out.exists()
    comparison([a], [b], 0, out)
    with Image.open(out) as sheet:
        sheet.verify()
