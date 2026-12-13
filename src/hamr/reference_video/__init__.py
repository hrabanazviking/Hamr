"""Build a local review package without altering a reference or a movie project."""

from __future__ import annotations

import hashlib
import json
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from . import media, review
from .timeline import estimate


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def analyze(
    path: Path, output: Path, *, threshold: float = 0.30, cuts: list[Fraction] | None = None
) -> dict[str, Any]:
    """Analyze one clip. Supply cut seconds to override estimation, or [] for one shot."""
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"Choose a new output directory: {output}")
    source = media.local_input(path)
    digest = _sha256(path)
    measured, timeline = media.probe(source)
    index = measured["video"]["index"]
    segmentation: dict[str, Any]
    if cuts is None:
        scores = media.scene_scores(source, index, timeline)
        boundaries = estimate(scores, threshold)
        segmentation = {
            "mode": "estimated",
            "method": "ffmpeg.lavfi.scene_score.rgb24.160x90",
            "threshold": threshold,
            "candidates": [{"frame": i, "score": scores[i]} for i in boundaries],
        }
    else:
        boundaries = timeline.manual(cuts)
        segmentation = {
            "mode": "manual" if cuts else "single",
            "requested_seconds": [str(value) for value in cuts],
        }

    tracks = measured["audio_streams"]
    measured["audio"] = media.audio_levels(source, tracks[0]["index"]) if tracks else None
    shots = timeline.shots(boundaries)
    report = {
        "schema": "hamr.reference_video.v1",
        "source": {"name": path.name, "sha256": digest},
        "measured": measured,
        "segmentation": segmentation,
        "shots": shots,
    }
    samples = {s["frame"]: s["path"] for shot in shots for s in shot["samples"].values()}
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as stage:
        folder = Path(stage) / "review"
        folder.mkdir()
        media.extract(source, index, folder, samples)
        if _sha256(path) != digest:
            raise ValueError("Source changed during analysis")
        report["storyboards"] = review.storyboard(folder, report)
        (folder / "review.md").write_text(review.brief(report), encoding="utf-8")
        payload = json.dumps(report, indent=2, allow_nan=False)
        (folder / "analysis.json").write_text(payload + "\n", encoding="utf-8")
        folder.rename(output)
    return report
