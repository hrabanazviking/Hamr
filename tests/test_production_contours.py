"""Analytic mask pairs for pixel-space production QA."""

import math
from pathlib import Path

import numpy as np
import pytest
from numpy.typing import NDArray
from PIL import Image

from hamr.production.contours import compare, overlay


def _save(path: Path, ids: NDArray[np.uint8]) -> Path:
    Image.fromarray(ids).save(path)
    return path


def test_same_silhouette_can_hide_moved_boss(tmp_path: Path) -> None:
    ids = np.ones((320, 320), dtype=np.uint8)
    ids[:80] = 2
    ids[96:99, 42:45] = 3
    ref = _save(tmp_path / "ref.png", ids)
    ids[96:99, 42:45] = 1
    ids[99:102, 46:49] = 3
    got = _save(tmp_path / "got.png", ids)
    exact = {"iou": 1.0, "chamfer_px": 0.0, "centroid_px": 0.0}
    assert compare(ref, got) == exact
    assert compare(ref, got, label=2) == exact
    boss = compare(ref, got, label=3)
    assert boss["centroid_px"] == pytest.approx(5.0)
    assert boss["iou"] == 0
    assert 0 < boss["chamfer_px"] < 5


def test_symmetric_means_weight_each_direction_equally(tmp_path: Path) -> None:
    ids = np.zeros((4, 5), dtype=np.uint8)
    ids[0, 0] = 255
    ref = _save(tmp_path / "ref.png", ids)
    ids[3, 4] = 255
    got = _save(tmp_path / "got.png", ids)
    # Distances are [0] one way, [0, 5] in reverse.
    expected = {"iou": 0.5, "chamfer_px": 1.25, "centroid_px": 2.5}
    assert compare(ref, got) == compare(got, ref) == expected


def test_landmarks_on_opposite_ends_of_wide_canvas(tmp_path: Path) -> None:
    ids = np.zeros((1, 16), dtype=np.uint8)
    ids[0, 0] = 3
    ref = _save(tmp_path / "ref.png", ids)
    got = _save(tmp_path / "got.png", ids[:, ::-1])
    assert compare(ref, got, label=3) == {"iou": 0.0, "chamfer_px": 15.0, "centroid_px": 15.0}


def test_canvas_boundary_and_interior_hole(tmp_path: Path) -> None:
    ids = np.ones((7, 7), dtype=np.uint8)
    ref = _save(tmp_path / "ref.png", ids)
    ids[3, 3] = 0
    got = _save(tmp_path / "got.png", ids)
    # The missing center adds eight edge pixels two pixels from the 24 shared edges.
    expected = {"iou": 48 / 49, "chamfer_px": 0.25, "centroid_px": 0.0}
    assert compare(ref, got) == pytest.approx(expected)


def test_absent_region_fails_finitely_only_for_measured_mask(tmp_path: Path) -> None:
    ids = np.zeros((6, 8), dtype=np.uint8)
    empty = _save(tmp_path / "empty.png", ids)
    ids[2, 2] = 1
    body = _save(tmp_path / "body.png", ids)
    ids[3, 4] = 3
    ref = _save(tmp_path / "ref.png", ids)
    missing = {"iou": 0.0, "chamfer_px": 10.0, "centroid_px": 10.0}
    assert compare(ref, empty) == compare(ref, body, label=3) == missing
    assert all(math.isfinite(value) for value in compare(ref, body, label=3).values())
    with pytest.raises(ValueError, match="reference"):
        compare(empty, body)
    with pytest.raises(ValueError, match="reference"):
        compare(body, ref, label=3)


def test_refuse_misaligned_or_multichannel_masks(tmp_path: Path) -> None:
    ref = _save(tmp_path / "ref.png", np.ones((2, 3), dtype=np.uint8))
    wrong = _save(tmp_path / "wrong.png", np.ones((3, 2), dtype=np.uint8))
    rgb = _save(tmp_path / "rgb.png", np.ones((2, 3, 3), dtype=np.uint8))
    with pytest.raises(ValueError, match="dimensions"):
        compare(ref, wrong)
    with pytest.raises(ValueError, match="grayscale"):
        compare(ref, rgb)
    for label in (-1, 256, True):
        with pytest.raises(ValueError, match="label"):
            compare(ref, ref, label=label)


def test_overlay_distinguishes_semantic_and_geometric_errors(tmp_path: Path) -> None:
    ids = np.zeros((12, 20), dtype=np.uint8)
    ids[1:11, 1:15] = 1
    ids[5, 8] = 3
    ref = _save(tmp_path / "ref.png", ids)
    ids[:, :5] = 0
    ids[1:11, 15:19] = 1
    ids[5, 11] = 2
    got = _save(tmp_path / "got.png", ids)
    dest = tmp_path / "qa" / "overlay.png"
    overlay(ref, got, dest)
    with Image.open(dest) as image:
        assert image.size == (20, 12)
        assert image.mode == "RGB"
        # Background, missing, excess, agreement, boss, mismatch, two outlines, shared edge.
        samples = [(0, 0), (3, 5), (16, 5), (7, 5), (8, 5), (11, 5), (1, 5), (18, 5), (8, 1)]
        assert len({image.getpixel(point) for point in samples}) == len(samples)
    with pytest.raises(FileExistsError):
        overlay(ref, got, dest)
