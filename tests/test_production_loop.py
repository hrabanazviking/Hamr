"""Control failures and an opt-in CLI proof against a real local production run."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from hamr.movie.project import read_json, sha256
from hamr.production import design, records
from hamr.production.film import evaluate
from hamr.production.inspect import next_edit


def test_change_only_defective_controls() -> None:
    report = {
        "radii": {"body_radius": 1.0, "lid_radius": 0.9, "clasp_radius": 0.084},
        "failed": ["front.boss", "clasp_radius"],
    }
    edit = next_edit(report, design.INITIAL, {"dimensions": design.DIMENSIONS})
    assert edit is not None and edit["changes"] == {"clasp_radius": 0.135}
    assert edit["params"]["lid_radius"] == 0.9
    report["failed"] = ["right.lid"]
    assert next_edit(report, design.INITIAL, {"dimensions": design.DIMENSIONS}) is None


@pytest.mark.parametrize("field", ["role", "camera", "observations", "na", "weights"])
def test_rewriting_receipt_cannot_change_design(tmp_path: Path, field: str) -> None:
    root = tmp_path / "job"
    records.create(root)
    path = root / "brief.json"
    doc = read_json(path)
    if field == "role":
        doc["views"]["top"]["role"] = "fit"
    elif field == "camera":
        doc["views"]["right"]["eye"][0] = 7
    elif field == "observations":
        doc["observations"] = []
    elif field == "na":
        doc["scope"]["na"]["art"] = "looks fine"
    else:
        doc["weights"]["boss"] = 0
    path.write_text(json.dumps(doc))
    (root / "brief.lock").write_text(json.dumps({"sha256": sha256(path)}))
    with pytest.raises(ValueError, match="frozen"):
        records.locked(root)


def test_decode_checks_detect_stuck_clip_jumps_and_corruption() -> None:
    good = np.clip(np.arange(60) - 6, 0, 47).astype(np.uint8)[:, None, None, None]
    video = {"unique_frames": 48}
    errors = [0.2] * 60
    assert evaluate(good, errors, video, design.LIMITS)["passed"]
    assert not evaluate(good * 0, errors, video, design.LIMITS)["passed"]
    assert not evaluate(good, errors, {"unique_frames": 5}, design.LIMITS)["passed"]
    jump = good.copy()
    jump[28] = 200
    assert not evaluate(jump, errors, video, design.LIMITS)["passed"]
    jitter = good.copy()
    jitter[0] = 6
    assert not evaluate(jitter, errors, video, design.LIMITS)["passed"]
    errors[24] = 8
    assert not evaluate(good, errors, video, design.LIMITS)["passed"]
    with pytest.raises(ValueError):
        evaluate(good[:-1], errors, video, design.LIMITS)


@pytest.mark.skipif(not os.getenv("HAMR_PRODUCTION_JOB"), reason="requires a finished local proof")
def test_cli_nocturne_evidence(tmp_path: Path) -> None:
    root = Path(os.environ["HAMR_PRODUCTION_JOB"]).resolve()
    command = [sys.executable, "-B", "-m", "hamr.production"]
    result = json.loads(subprocess.check_output([*command, "verify", str(root)]))
    assert result["decoded_frames"] == 60 and not result["publish"]
    brief, entries = records.history(root)
    first, second, last = entries
    assert len(first["report"]["failed"]) == 8
    assert first["report"]["gates"]["front.outline"]
    assert first["report"]["measurements"]["front"]["boss_iou"] < 0.40
    assert second["report"]["failed"] == last["report"]["failed"] == []
    assert second["report"]["radii"] == last["report"]["radii"]
    assert last["request"]["inspected"] == second["pin"]
    assert first["request"]["source"] == last["request"]["source"]
    assert min(x["iou"] for x in last["report"]["measurements"].values()) > 0.99
    assert min(x["chamfer_px"] for x in last["report"]["measurements"].values()) >= 0
    assert all(
        sha256(root / "r02" / f"{v}-mask.png") == sha256(root / "r03" / f"{v}-mask.png")
        for v in brief["views"]
    )
    assert sha256(root / "r02/closed.png") != sha256(root / "r03/closed.png")
    dest = tmp_path / "pair"
    subprocess.check_call([*command, "compare", str(root), "r02", "r03", str(dest), "--blind"])
    mapping = read_json(dest / "producer-key.json")["mapping"]
    assert {v["pin"] for v in mapping.values()} == {second["pin"], last["pin"]}
    assert (dest / "pair-2.png").is_file()
    invalid = subprocess.run(
        [
            *command,
            "compare",
            str(root),
            "r02",
            "r03",
            str(root / "r03" / "scene.blend" / "nested"),
        ],
        text=True,
        capture_output=True,
    )
    assert invalid.returncode and "outside sealed" in invalid.stderr
