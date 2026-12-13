"""Local evidence and feature vetoes, using synthetic audit data without Blender."""

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from PIL import Image

from hamr.movie.project import read_json, sha256
from hamr.production import design, inspect, records

Data = dict[str, Any]


def test_frozen_brief_and_external_pin(tmp_path: Path) -> None:
    root = tmp_path / "case"
    pin = records.create(root)["reference"]
    assert records.state(root, pin) == {"status": "unrendered", "publish": False}
    with pytest.raises(ValueError):
        records.locked(root, "a" * 64)
    path = root / "brief.json"
    brief = records.locked(root, pin)
    brief["limits"]["boss_iou"] = 0
    path.write_text(json.dumps(brief))
    with pytest.raises(ValueError):
        records.locked(root)
    # Refreshing the local checksum cannot relax a frozen gate or replace the original pin.
    (root / "brief.lock").write_text(json.dumps({"sha256": sha256(path)}))
    with pytest.raises(ValueError):
        records.locked(root, pin)
    with pytest.raises(ValueError):
        records.locked(root)


def test_swapped_reference_and_incomplete_iteration(tmp_path: Path) -> None:
    root = tmp_path / "case"
    pin = records.create(root)["reference"]
    (root / "r01").mkdir()
    with pytest.raises(ValueError, match="iteration"):
        records.history(root, pin)
    plates = root / "plates"
    (plates / "front.png").write_bytes((plates / "rear.png").read_bytes())
    with pytest.raises(ValueError, match="front"):
        records.locked(root, pin)


def test_empty_directory_and_empty_file_cannot_be_sealed(tmp_path: Path) -> None:
    folder = tmp_path / "proof"
    folder.mkdir()
    with pytest.raises(ValueError):
        records.seal(folder, "a" * 64)
    (folder / "motion.mp4").touch()
    (folder / "note").write_text("Only this note has content.")
    with pytest.raises(ValueError):
        records.seal(folder, "a" * 64)
    assert not folder.with_suffix(".pin").exists()


def test_receipt_requires_all_files_and_rechecks_contents(tmp_path: Path) -> None:
    folder = tmp_path / "proof"
    folder.mkdir()
    path = folder / "notes.txt"
    path.write_text("production take 1")
    prior = "a" * 64
    token = records.seal(folder, prior)
    assert records.check(folder, prior, {path.name}) == token
    with pytest.raises(ValueError):
        records.check(folder, prior, {path.name, "motion.mp4"})
    with pytest.raises(ValueError):
        records.check(folder, "b" * 64, {path.name})
    path.write_text("production take 2")
    with pytest.raises(ValueError):
        records.check(folder, prior, {path.name})


def _opinion(token: str) -> Data:
    return {
        "reviewer": "林光",
        "frames": [1, 30, 60],
        "evidence": token,
        "likeness": {"result": "accept", "observation": "The clasp is centered on the case."},
        "art": {"result": "accept", "observation": "The gold edge separates from the lacquer."},
        "motion": {"result": "accept", "observation": "The lid clears the rear edge smoothly."},
    }


def test_review_cannot_follow_reused_files_to_a_different_take(tmp_path: Path) -> None:
    tokens = []
    for name, parent in (("first", "a" * 64), ("second", "b" * 64)):
        folder = tmp_path / name
        folder.mkdir()
        (folder / "proof.txt").write_text("same bytes")
        tokens.append(records.seal(folder, parent))
    first, second = tokens
    assert first != second
    review = records.validate_review(_opinion(first), first, "Astra")
    assert review.reviewer == "林光"
    assert review.motion.result == "accept"
    with pytest.raises(ValueError, match="Stale"):
        records.validate_review(_opinion(first), second, "Astra")


@pytest.mark.parametrize(
    "change",
    [
        {"reviewer": "林"},
        {"reviewer": "  aStRA "},
        {"reviewer": "Astra Studio"},
        {"reviewer": "  "},
        {"frames": []},
        {"frames": [1, 29, 60]},
        {"frames": [1, 30, 30, 60]},
        {"frames": [1, 60, 30]},
        {"frames": [1, 30, 60, 61]},
        {"frames": [True, 30, 60]},
        {"likeness": {"result": "accept", "observation": "  "}},
        {"art": {"result": "pass", "observation": "Good edge definition."}},
        {"publish": True},
    ],
)
def test_invalid_reviews_fail_closed(change: Data) -> None:
    token = "a" * 64
    with pytest.raises(ValueError):
        records.validate_review(_opinion(token) | change, token, "Astra")


def test_regression_and_holdout_veto_override_lower_loss() -> None:
    brief = {"limits": design.LIMITS}

    def entry(loss: float, *failed: str) -> Data:
        return {"report": {"failed": list(failed), "fit_loss": loss}}

    first = entry(0.15, "front.boss")
    fixed = entry(0.05)
    traded = entry(0.01, "rear.lid")
    assert records.stop(brief, [first, first]) == "nonprogress"
    assert records.stop(brief, [first, traded]) == "nonprogress"
    assert records.stop(brief, [first, fixed]) is None
    assert records.stop(brief, [first, fixed, traded]) == "regression"
    rounds = int(design.LIMITS["max_rounds"])
    improving = [entry(1 / i, "front.boss") for i in range(1, rounds + 1)]
    assert records.stop(brief, improving[:-1]) is None
    assert records.stop(brief, improving) == "budget_exhausted"


def _camera(eye: list[float], aim: list[float], scale: float, lens: float) -> Data:
    back = np.subtract(eye, aim) / math.dist(eye, aim)
    azimuth = math.atan2(back[0], -back[1]) if any(back[:2]) else 0.0
    right = [math.cos(azimuth), math.sin(azimuth), 0]
    matrix = np.eye(4)
    matrix[:3] = np.column_stack((right, np.cross(back, right), back, eye))
    return {"matrix": matrix.tolist(), "scale": scale, "lens": lens}


def _audit(root: Path, folder: Path) -> Data:
    records.create(root)
    brief = records.locked(root)
    folder.mkdir()
    audit: Data = {"views": {}, "beauty": {}, "solids": {}, "poses": []}
    for name, cam in brief["views"].items():
        audit["views"][name] = _camera(cam["eye"], cam["aim"], cam["scale"], 50)
        Image.fromarray(design.plate(name)).save(folder / f"{name}-mask.png")
    size = brief["render"]["view"]
    for i, (name, (eye, aim, lens, _)) in enumerate(brief["beauty"].items()):
        audit["beauty"][name] = _camera(eye, aim, 0, lens)
        image = Image.new("RGB", (size, size), (40, 40, 40))
        image.paste((176, 176, 176), (0, 0, size // 2 + i, size))
        image.save(folder / f"{name}.png")
    for part, radius in (("Body", 1.0), ("Lid", 1.0), ("Boss", 0.135)):
        audit["solids"]["Casket." + part] = dict(
            width=2 * radius, vertices=32, faces=18, bad_edges=0, flipped=0, degenerate=0
        )
    audit["poses"] = [
        dict(frame=i + 1, pivot=[0, 1, 0.8], angle=96 * i / 59, drift=0, clearance=0)
        for i in range(60)
    ]
    records.save(folder / "audit.json", audit)
    return brief


def test_diagonal_clasp_shift_only_fails_centroid_gate(tmp_path: Path) -> None:
    root, folder = tmp_path / "case", tmp_path / "take"
    brief = _audit(root, folder)
    assert inspect.assess(root, folder, brief)["failed"] == []
    front = design.plate("front")
    boss = front == 3
    front[boss] = 1
    front[np.roll(boss, (1, 1), axis=(0, 1))] = 3
    Image.fromarray(front).save(folder / "front-mask.png")
    result = inspect.assess(root, folder, brief)
    assert result["fit_loss"] < 0.01
    assert result["measurements"]["front"]["boss_center_px"] == pytest.approx(math.sqrt(2))
    assert result["failed"] == ["front.center"]


def test_perfect_front_does_not_excuse_missing_rear_lid(tmp_path: Path) -> None:
    root, folder = tmp_path / "case", tmp_path / "take"
    brief = _audit(root, folder)
    rear = design.plate("rear")
    rear[rear == 2] = 1
    Image.fromarray(rear).save(folder / "rear-mask.png")
    result = inspect.assess(root, folder, brief)
    assert result["fit_loss"] == 0
    assert result["measurements"]["rear"]["iou"] == 1
    assert result["failed"] == ["rear.lid"]
    assert inspect.next_edit(result, brief["initial"], brief) is None


def test_sixty_samples_with_one_repeated_frame_do_not_prove_motion(tmp_path: Path) -> None:
    root, folder = tmp_path / "case", tmp_path / "take"
    brief = _audit(root, folder)
    path = folder / "audit.json"
    log = read_json(path)
    log["poses"][29] = log["poses"][28]
    path.write_text(json.dumps(log))
    with pytest.raises(ValueError, match="motion samples"):
        inspect.assess(root, folder, brief)
