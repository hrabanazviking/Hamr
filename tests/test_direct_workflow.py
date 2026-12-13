"""Exercise direct selection and evidence checks without launching a renderer or encoder."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest
from PIL import Image

from hamr.direct import backends, workflow
from hamr.direct.backends import Data, Engine, save
from hamr.direct.scene import Scene, example
from hamr.movie.project import read_json, sha256


def _frames(params: Path, out: Path, suffix: str) -> Data:
    job = read_json(params)
    out.mkdir()
    for i in range(job["start"], job["start"] + job["count"]):
        color = (40 + i, 120, 140 if suffix == "png" else 160)
        frame = Image.new("RGB", (job["width"], job["height"]), color)
        frame.save(out / f"frame-{i:06d}.{suffix}")
    return job


def _metal(params: Path, out: Path) -> Data:
    job = _frames(params, out, "ppm")
    return dict(
        device="Test Metal",
        frames=job["count"],
        sigma=job["sigma"],
        command_status="completed",
        mps=True,
        gpu_ms=1.0,
        mps_center=0.8,
        mps_neighbor=0.1,
    )


def _cycles(params: Path, out: Path) -> None:
    job = _frames(params, out, "png")
    frames = []
    for i, row in enumerate(job["uniforms"], job["start"]):
        eye, aim = row[:3], row[4:7]
        length = math.dist(eye, aim)
        frames.append(
            dict(
                frame=i,
                eye=eye,
                forward=[(aim[j] - eye[j]) / length for j in range(3)],
                hfov=row[3],
                time=row[7],
            )
        )
    save(out / "proof.json", dict(device="Cycles CPU", frames=frames))
    (out / "scene.blend").write_bytes(b"test scene")


def _check_export(out: Path, scene: Scene) -> Data:
    return {
        "preview": {"samples": 48000 * scene.frames // scene.fps},
        "files": {name: sha256(out / name) for name in ("preview.mp4", "master.mov")},
    }


def _export(paths: list[Path], out: Path, scene: Scene) -> Data:
    assert len(paths) == scene.frames and len({p.parent for p in paths}) == 1
    assert [p.stem for p in paths] == [f"frame-{i:06d}" for i in range(scene.frames)]
    for name in ("preview.mp4", "master.mov"):
        (out / name).write_bytes(paths[0].read_bytes())
    return _check_export(out, scene)


@pytest.fixture
def shot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    # Preserve real packet construction, camera checks, image decoding, hashing and locks.
    monkeypatch.setattr(backends, "native", _metal)
    monkeypatch.setattr(backends, "_cycles", _cycles)
    monkeypatch.setattr(workflow, "export", _export)
    monkeypatch.setattr(workflow, "verify_export", _check_export)
    source = tmp_path / "scene.json"
    scene = example().model_dump()
    scene.update(width=128, height=128, mock_width=64, mock_height=64)
    scene.update(frames=6, mock_start=2, mock_count=3)
    save(source, scene)
    return source


@pytest.fixture
def pair(shot: Path) -> Path:
    root = shot.parent / "pair"
    assert workflow.mock(shot, root)["status"] == "compared"
    return root


def _review(root: Path, winner: Engine | None = "metal", decision: str = "select") -> Path:
    data: Data = dict(
        comparison_sha256=sha256(root / "comparison.json"),
        reviewer="Fixture reviewer",
        rationale="Compare the completed frame sequences.",
        decision=decision,
        winner=winner,
    )
    for engine in ("metal", "cycles"):
        data[engine] = {
            key: {"verdict": "pass", "observation": f"Inspected {engine} {key}."}
            for key in ("quality", "reference", "motion")
        }
    path = root.parent / f"{decision}-{winner}.json"
    save(path, data)
    return path


def test_isolated_render_is_ineligible(shot: Path) -> None:
    root = shot.parent / "only"
    assert workflow.mock(shot, root, only="metal")["status"] == "isolated"
    assert not (root / "cycles").exists()
    assert not (root / "comparison.png").exists()
    with pytest.raises(ValueError, match="two successful"):
        workflow.decide(root, _review(root))


def test_failed_branch_records_error_and_blocks_survivor(
    shot: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unavailable(params: Path, out: Path) -> Data:
        raise RuntimeError("Metal device unavailable")

    monkeypatch.setattr(backends, "native", unavailable)
    root = shot.parent / "failed"
    with pytest.raises(ValueError, match="render failures"):
        workflow.mock(shot, root)
    report = read_json(root / "comparison.json")
    assert report["status"] == "failed"
    assert "unavailable" in report["errors"]["metal"]
    assert set(report["results"]) == {"cycles"}
    assert not (root / "review-template.json").exists()
    with pytest.raises(ValueError, match="two successful"):
        workflow.decide(root, _review(root, "cycles"))


@pytest.mark.parametrize("field", ["frame", "time", "hfov", "eye", "forward"])
def test_late_cycles_camera_drift_prevents_comparison(
    shot: Path, monkeypatch: pytest.MonkeyPatch, field: str
) -> None:
    def drift(params: Path, out: Path) -> None:
        _cycles(params, out)
        path = out / "proof.json"
        proof = read_json(path)
        last = proof["frames"][-1]
        if field in ("eye", "forward"):
            last[field][0] += 0.01
        else:
            last[field] += 1
        path.write_text(json.dumps(proof))

    monkeypatch.setattr(backends, "_cycles", drift)
    root = shot.parent / "drift"
    with pytest.raises(ValueError, match="drift at frame 4"):
        workflow.mock(shot, root)
    assert set(read_json(root / "comparison.json")["errors"]) == {"cycles"}


@pytest.mark.parametrize("fault", ["sigma", "frames", "missing_frame"])
def test_metal_must_match_frame_range_and_bloom(
    shot: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    def incomplete(params: Path, out: Path) -> Data:
        result = _metal(params, out)
        if fault == "missing_frame":
            (out / "frame-000003.ppm").rename(out / "misnamed.ppm")
        else:
            result[fault] += 1
        return result

    monkeypatch.setattr(backends, "native", incomplete)
    root = shot.parent / "incomplete"
    with pytest.raises(ValueError, match="render failures"):
        workflow.mock(shot, root)
    assert set(read_json(root / "comparison.json")["errors"]) == {"metal"}


@pytest.mark.parametrize("decision", ["hold", "abstain", "revise"])
def test_deferred_decision_cannot_finish_or_name_a_winner(pair: Path, decision: str) -> None:
    with pytest.raises(ValueError):
        workflow.decide(pair, _review(pair, "cycles", decision))
    result = workflow.decide(pair, _review(pair, None, decision))
    assert result["decision"] == decision and result["winner"] is None
    assert len(list(pair.glob(f"{decision}-*.json"))) == 1
    assert not (pair / "selection.json").exists()
    with pytest.raises((ValueError, FileNotFoundError)):
        workflow.finish(pair)
    assert not (pair / "final").exists()
    assert workflow.decide(pair, _review(pair))["winner"] == "metal"


def test_hold_cannot_contradict_an_existing_selection(pair: Path) -> None:
    selection = workflow.decide(pair, _review(pair))
    with pytest.raises(FileExistsError, match="locked"):
        workflow.decide(pair, _review(pair, None, "hold"))
    assert not list(pair.glob("hold-*.json"))
    assert read_json(pair / "selection.json") == selection


@pytest.mark.parametrize("engine,verdict", [("metal", "repair"), ("cycles", "unassessed")])
def test_selection_requires_passing_winner_and_inspected_alternative(
    pair: Path, engine: str, verdict: str
) -> None:
    path = _review(pair)
    review = read_json(path)
    review[engine]["motion"]["verdict"] = verdict
    path.write_text(json.dumps(review))
    with pytest.raises(ValueError):
        workflow.decide(pair, path)
    assert not (pair / "selection.json").exists()


@pytest.mark.parametrize(
    "name",
    [
        "comparison.json",
        "comparison.png",
        "scene.json",
        "packet.json",
        "metal/frame-000003.ppm",
        "cycles/proof.json",
        "cycles/scene.blend",
    ],
)
def test_stale_evidence_blocks_selection(pair: Path, name: str) -> None:
    src = _review(pair)
    with (pair / name).open("ab") as stream:
        stream.write(b"\n")
    with pytest.raises(ValueError):
        workflow.decide(pair, src)
    assert not (pair / "review.json").exists()


def test_relabelled_engines_fail_even_with_current_comparison_digest(pair: Path) -> None:
    path = pair / "comparison.json"
    data = read_json(path)
    results = data["results"]
    results["metal"], results["cycles"] = results["cycles"], results["metal"]
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="identity"):
        workflow.decide(pair, _review(pair))


def test_changed_winner_blocks_finish_before_render(pair: Path) -> None:
    workflow.decide(pair, _review(pair))
    path = pair / "selection.json"
    path.write_text(json.dumps(read_json(path) | {"winner": "cycles"}))
    with pytest.raises(ValueError, match="lock"):
        workflow.finish(pair)
    assert not (pair / "final").exists()


def test_frozen_final_frame_records_repair_without_export(
    pair: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def frozen(params: Path, out: Path) -> Data:
        result = _metal(params, out)
        frames = sorted(out.glob("frame-*.ppm"))
        frames[-1].write_bytes(frames[-2].read_bytes())
        return result

    workflow.decide(pair, _review(pair))
    monkeypatch.setattr(backends, "native", frozen)
    with pytest.raises(ValueError, match="duplicates"):
        workflow.finish(pair)
    out = pair / "final"
    assert read_json(out / "needs-repair.json")["metrics"]["frozen_frames"] == 1
    assert not (out / "preview.mp4").exists()
    assert not (out / "delivery.json").exists()


@pytest.mark.parametrize("field", ["device", "metrics"])
def test_verify_remeasures_final_even_if_receipt_is_rewritten(pair: Path, field: str) -> None:
    workflow.decide(pair, _review(pair))
    workflow.finish(pair)
    path = pair / "final" / "delivery.json"
    report = read_json(path)
    if field == "device":
        report["result"]["device"] = "Cycles CPU"
    else:
        report["result"]["metrics"]["mean_luma"] += 0.1
    path.write_text(json.dumps(report))
    with pytest.raises(ValueError, match="receipt"):
        workflow.verify(pair)
    receipt = pair / "receipt.json"
    receipt.write_text(json.dumps(read_json(receipt) | {"delivery_sha256": sha256(path)}))
    with pytest.raises(ValueError, match="device evidence|frame diagnostics"):
        workflow.verify(pair)


@pytest.mark.parametrize("winner", ["metal", "cycles"])
def test_only_selected_branch_finishes_and_reverification_detects_drift(
    pair: Path, winner: Engine
) -> None:
    other = "metal" if winner == "cycles" else "cycles"
    src = _review(pair, winner)
    data = read_json(src)
    data[other]["reference"]["verdict"] = "repair"
    src.write_text(json.dumps(data))
    assert workflow.decide(pair, src)["winner"] == winner
    assert workflow.finish(pair)["winner"] == winner
    final = pair / "final"
    assert not (final / other).exists()
    assert len(list((final / winner).glob("frame-*"))) == 6
    mock = read_json(pair / "packet.json")
    full = read_json(final / "packet.json")
    assert (full["start"], full["count"], full["width"]) == (0, 6, 128)
    assert [row[:8] for row in full["uniforms"][2:5]] == [row[:8] for row in mock["uniforms"]]
    result = workflow.verify(pair)
    assert result["verified"] and result["winner"] == winner
    assert result["samples"] == 12000
    with pytest.raises(FileExistsError):
        workflow.finish(pair)
    (final / "preview.mp4").write_bytes(b"changed")
    with pytest.raises(ValueError, match="delivery changed"):
        workflow.verify(pair)
