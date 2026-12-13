"""Freeze a paired mock, record a visual decision, render only its pinned winner."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Literal

from pydantic import model_validator

from hamr.movie.project import Record, Sha, Text, fingerprint, read_json, sha256

from .backends import BASE, DIFFERENCES, ENGINES, Data, Engine, paths, render, save
from .encode import export, verify_export
from .quality import comparison, inspect_frames
from .scene import Scene, packet


class Finding(Record):
    verdict: Literal["pass", "repair", "unassessed"]
    observation: Text


class Assessment(Record):
    quality: Finding
    reference: Finding
    motion: Finding

    def passed(self) -> bool:
        return all(f.verdict == "pass" for f in [self.quality, self.reference, self.motion])


class Review(Record):
    comparison_sha256: Sha
    reviewer: Text
    metal: Assessment
    cycles: Assessment
    rationale: Text
    decision: Literal["select", "hold", "abstain", "revise"]
    winner: Engine | None

    @model_validator(mode="after")
    def valid(self) -> Review:
        if self.decision == "select":
            if self.winner is None or not getattr(self, self.winner).passed():
                raise ValueError("selection requires a winner passing all visual checks")
            for assessment in [self.metal, self.cycles]:
                if any(
                    f.verdict == "unassessed"
                    for f in (assessment.quality, assessment.motion, assessment.reference)
                ):
                    raise ValueError("both sequences need visual inspection")
        elif self.winner is not None:
            raise ValueError("a deferred decision cannot name a winner")
        return self


def _source() -> Data:
    return {p.name: sha256(p) for p in BASE.iterdir() if p.suffix in {".py", ".mm", ".metal"}}


def _read_scene(path: Path) -> Scene:
    return Scene.model_validate(read_json(path))


def _template(digest: str) -> Data:
    assessment = {
        key: {"verdict": "unassessed", "observation": ""}
        for key in ("quality", "reference", "motion")
    }
    return dict(
        comparison_sha256=digest,
        reviewer="",
        metal=assessment,
        cycles=assessment,
        rationale="",
        decision="hold",
        winner=None,
    )


def mock(src: Path, out: Path, only: Engine | None = None) -> Data:
    scene = _read_scene(src)
    job = packet(scene, scene.mock_start, scene.mock_count, mock=True)
    out.mkdir(parents=True, exist_ok=False)
    save(out / "scene.json", scene.model_dump())
    save(out / "packet.json", job)
    results: Data = {}
    errors: Data = {}
    report = dict(
        version=1,
        scene_sha256=sha256(out / "scene.json"),
        packet_sha256=sha256(out / "packet.json"),
        reference=scene.reference,
        source=_source(),
        differences=DIFFERENCES,
        results=results,
        errors=errors,
    )
    for engine in ENGINES:
        if only and only != engine:
            continue
        try:
            results[engine] = render(out, engine, job)
        except (OSError, RuntimeError, ValueError, KeyError, subprocess.SubprocessError) as exc:
            errors[engine] = str(exc)
    if errors:
        report["status"] = "failed"
    elif only:
        report["status"] = "isolated"
    else:
        sheet = out / "comparison.png"
        comparison(paths(out, "metal", job), paths(out, "cycles", job), job["start"], sheet)
        report.update(status="compared", sheet_sha256=sha256(sheet))
    save(out / "comparison.json", report)
    if errors:
        raise ValueError(f"comparison unavailable, render failures recorded in {out}: {errors}")
    if not only:
        save(out / "review-template.json", _template(sha256(out / "comparison.json")))
    return {
        "status": report["status"],
        "out": str(out),
        "devices": {k: v["device"] for k, v in results.items()},
    }


def _files(root: Path, engine: Engine, job: Data, record: Data) -> None:
    expected = [*paths(root, engine, job), root / engine / "proof.json"]
    if engine == "cycles":
        expected.append(root / engine / "scene.blend")
    if record["engine"] != engine or record["packet_sha256"] != sha256(root / "packet.json"):
        raise ValueError("renderer identity or packet changed")
    if any(p.is_symlink() for p in expected) or record["files"] != {
        p.name: sha256(p) for p in expected
    }:
        raise ValueError(f"{engine} evidence changed")
    if record["device"] != read_json(root / engine / "proof.json")["device"]:
        raise ValueError("device evidence changed")
    if record["metrics"] != inspect_frames(paths(root, engine, job), job["width"], job["height"]):
        raise ValueError("measured frame diagnostics changed")


def _paired(root: Path, review: Review) -> Scene:
    data = read_json(root / "comparison.json")
    if sha256(root / "comparison.json") != review.comparison_sha256:
        raise ValueError("review is bound to different evidence")
    if data["status"] != "compared" or data["errors"] or set(data["results"]) != set(ENGINES):
        raise ValueError("two successful mock renders required")
    scene = _read_scene(root / "scene.json")
    job = packet(scene, scene.mock_start, scene.mock_count, mock=True)
    if (
        data["source"] != _source()
        or data["scene_sha256"] != sha256(root / "scene.json")
        or data["reference"] != scene.reference
    ):
        raise ValueError("stale code, scene or reference")
    if (
        data["packet_sha256"] != sha256(root / "packet.json")
        or job != read_json(root / "packet.json")
        or data["sheet_sha256"] != sha256(root / "comparison.png")
    ):
        raise ValueError("mismatched comparison packet or sheet")
    for engine in ENGINES:
        _files(root, engine, job, data["results"][engine])
    return scene


def _lock(review: Review) -> Data:
    return dict(
        winner=review.winner,
        decision=review.decision,
        comparison_sha256=review.comparison_sha256,
        review_sha256=fingerprint(review.model_dump()),
    )


def decide(root: Path, src: Path) -> Data:
    if (root / "selection.json").exists() or (root / "review.json").exists():
        raise FileExistsError("take already locked, create a new paired run to change the decision")
    review = Review.model_validate(read_json(src))
    _paired(root, review)
    if review.winner:
        save(root / "review.json", review.model_dump())
        save(root / "selection.json", _lock(review))
    else:
        # Preserve deferrals without blocking a later review of the same pair.
        save(
            root / f"{review.decision}-{fingerprint(review.model_dump())[:16]}.json",
            review.model_dump(),
        )
    return _lock(review)


def _selected(root: Path) -> tuple[Scene, Engine]:
    review = Review.model_validate(read_json(root / "review.json"))
    if not review.winner or read_json(root / "selection.json") != _lock(review):
        raise ValueError("missing or inconsistent renderer lock")
    return _paired(root, review), review.winner


def finish(root: Path) -> Data:
    scene, engine = _selected(root)
    out = root / "final"
    job = packet(scene, 0, scene.frames, mock=False)
    out.mkdir(exist_ok=False)
    save(out / "packet.json", job)
    result = render(out, engine, job)
    if result["metrics"]["unstable_frames"] or result["metrics"]["frozen_frames"]:
        save(out / "needs-repair.json", result)
        raise ValueError("final motion contains duplicates or unstable jumps")
    delivery = export(paths(out, engine, job), out, scene)
    if _selected(root) != (scene, engine):
        raise ValueError("selection changed during render")
    report = dict(
        winner=engine,
        selection_sha256=sha256(root / "selection.json"),
        result=result,
        delivery=delivery,
        release="candidate",
    )
    save(out / "delivery.json", report)
    save(root / "receipt.json", {"delivery_sha256": sha256(out / "delivery.json")})
    return {
        "winner": engine,
        "candidate": str(out / "preview.mp4"),
        "master": str(out / "master.mov"),
    }


def verify(root: Path) -> Data:
    scene, engine = _selected(root)
    out = root / "final"
    if read_json(root / "receipt.json")["delivery_sha256"] != sha256(out / "delivery.json"):
        raise ValueError("delivery receipt changed")
    report = read_json(out / "delivery.json")
    job = packet(scene, 0, scene.frames, mock=False)
    if (
        report["selection_sha256"] != sha256(root / "selection.json")
        or report["winner"] != engine
        or any((out / e).exists() for e in ENGINES if e != engine)
    ):
        raise ValueError("final does not match the winning renderer")
    if job != read_json(out / "packet.json"):
        raise ValueError("final camera packet changed")
    _files(out, engine, job, report["result"])
    delivery = verify_export(out, scene)
    if report["delivery"] != delivery:
        raise ValueError("delivery changed")
    return dict(
        verified=True,
        winner=engine,
        frames=scene.frames,
        fps=scene.fps,
        samples=delivery["preview"]["samples"],
        release="candidate",
    )
