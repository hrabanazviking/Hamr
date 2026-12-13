"""Immutable local evidence receipts and review binding. No publication endpoint."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field, StringConstraints

from hamr.movie.project import Record, Sha, fingerprint, read_json, sha256

from . import design
from .inspect import assess, progress

Data = dict[str, Any]
Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=12, max_length=3000)]


class Judgment(Record):
    result: Literal["accept", "revise"]
    observation: Note


class Opinion(Record):
    reviewer: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=96)]
    evidence: Sha
    frames: list[int] = Field(min_length=3, max_length=60)
    likeness: Judgment
    art: Judgment
    motion: Judgment


def validate_review(payload: Data, token: str, producer: str) -> Opinion:
    review = Opinion.model_validate(payload)
    if review.evidence != token:
        raise ValueError("Stale visual assessment")
    if review.reviewer.casefold() == producer.casefold() or "astra" in review.reviewer.casefold():
        raise ValueError("Producer may record notes but cannot approve")
    if (
        sorted(set(review.frames)) != review.frames
        or not {1, 30, 60}.issubset(review.frames)
        or not 1 <= min(review.frames) <= max(review.frames) <= 60
    ):
        raise ValueError("Review must cover closed, travel and open frames")
    return review


def save(path: Path, payload: Data) -> None:
    with path.open("x", encoding="utf-8") as file:
        json.dump(payload, file, indent=2, ensure_ascii=False, allow_nan=False)
        file.write("\n")


def create(root: Path) -> Data:
    root.mkdir(parents=True, exist_ok=False)
    (root / "plates").mkdir()
    brief = design.draw(root / "plates")
    save(root / "brief.json", brief)
    digest = sha256(root / "brief.json")
    save(root / "brief.lock", dict(sha256=digest))
    return {"reference": digest, "project": str(root)}


def locked(root: Path, expected: str | None = None) -> Data:
    pin = read_json(root / "brief.lock")["sha256"]
    if (expected is not None and expected != pin) or sha256(root / "brief.json") != pin:
        raise ValueError("Frozen brief, thresholds or reference pin changed")
    brief = read_json(root / "brief.json")
    expected_views = {
        name: dict(
            eye=eye, aim=aim, role=role, scale=design.SCALE, sha256=brief["views"][name]["sha256"]
        )
        for name, (eye, aim, role) in design.VIEWS.items()
    }
    if fingerprint(design.contract(expected_views)) != fingerprint(brief):
        raise ValueError("Missing frozen gate, camera or scope")
    for name, cam in brief["views"].items():
        path = root / "plates" / f"{name}.png"
        if path.is_symlink() or not path.is_file() or sha256(path) != cam["sha256"]:
            raise ValueError(f"Missing or changed reference {name}")
    return brief


def inventory(folder: Path) -> dict[str, str]:
    paths = list(folder.iterdir())
    if (
        not paths
        or folder.is_symlink()
        or any(p.is_symlink() or not p.is_file() or not p.stat().st_size for p in paths)
    ):
        raise ValueError("Evidence must contain only local regular files")
    return {p.name: sha256(p) for p in paths}


def seal(folder: Path, prior: str) -> str:
    payload = {"previous": prior, "files": inventory(folder)}
    save(folder.with_suffix(".pin"), payload)
    return fingerprint(payload)


def check(folder: Path, prior: str, required: set[str]) -> str:
    stamp = read_json(folder.with_suffix(".pin"))
    actual = inventory(folder)
    if not required.issubset(actual) or stamp != {"previous": prior, "files": actual}:
        raise ValueError(f"Missing or changed evidence at {folder.name}")
    return fingerprint(stamp)


def history(root: Path, expected: str | None = None) -> tuple[Data, list[Data]]:
    brief = locked(root, expected)
    prior = sha256(root / "brief.json")
    versions = sorted(p.name for p in root.iterdir() if re.fullmatch("r[0-9]{2}", p.name))
    pins = sorted(p.stem for p in root.glob("r[0-9][0-9].pin"))
    if versions != pins or versions != [f"r{i:02}" for i in range(1, len(versions) + 1)]:
        raise ValueError("Incomplete iteration or broken receipt chain")
    entries: list[Data] = []
    for label in versions:
        directory = root / label
        required = {
            "request.json",
            "report.json",
            "scene.blend",
            "views.png",
            "overlays.png",
            "audit.json",
        }
        required.update(f"{n}-{k}.png" for n in brief["views"] for k in ("pass", "mask", "overlay"))
        request = read_json(directory / "request.json")
        if request["parent"] != prior or (
            entries and request["source"] != entries[0]["request"]["source"]
        ):
            raise ValueError("Iteration refers to a different renderer or parent")
        prior = check(directory, prior, required)
        report = read_json(directory / "report.json")
        if fingerprint(assess(root, directory, brief)) != fingerprint(report):
            raise ValueError("Gate results differ from measured evidence")
        entries.append(dict(id=label, pin=prior, request=request, report=report))
    return brief, entries


def stop(brief: Data, entries: list[Data]) -> str | None:
    if not entries:
        return None
    report = entries[-1]["report"]
    if len(entries) >= 2:
        prev = entries[-2]["report"]
        if prev["failed"] and not progress(prev, report):
            return "nonprogress"
        if not prev["failed"] and report["failed"]:
            return "regression"
    if report["failed"] and len(entries) >= brief["limits"]["max_rounds"]:
        return "budget_exhausted"
    return None


def state(root: Path, expected: str | None = None) -> Data:
    brief, entries = history(root, expected)
    if not entries:
        if any(root.glob("r??-film*")) or any(root.glob("r??-review.json")):
            raise ValueError("Missing parent for final evidence")
        return {"status": "unrendered", "publish": False}
    head = entries[-1]
    latest = head["id"]
    failed = head["report"]["failed"]
    halt = stop(brief, entries)
    result: Data = dict(
        iteration=latest,
        technical="fail" if failed else "pass",
        vetoes=failed,
        diagnostic_loss=head["report"]["fit_loss"],
        status=halt or ("repair" if failed else "awaiting_motion_proof"),
        evidence=head["pin"],
        publish=False,
        likeness="pending",
        art="pending",
        motion="pending",
    )
    film = root / (latest + "-film")
    review_path = root / (latest + "-review.json")
    if film.exists() or film.with_suffix(".pin").exists() or review_path.exists():
        if failed or halt:
            raise ValueError("A blocked candidate cannot carry final evidence")
        required = {"closed.png", "open.png", "motion.mp4", "decoded.png", "motion.json"}
        required.update(f"f{i:03}.png" for i in range(1, 61))
        token = check(film, head["pin"], required)
        proof = read_json(film / "motion.json")
        if (
            proof["passed"] is not True
            or type(proof["video"]["frames"]) is not int
            or proof["video"]["frames"] != 60
        ):
            raise ValueError("Decoded motion proof did not pass")
        result.update(status="awaiting_independent_review", evidence=token)
        if review_path.exists():
            review = validate_review(read_json(review_path), token, brief["producer"])
            for key in ("likeness", "art", "motion"):
                result[key] = getattr(review, key).result
            result["status"] = "revision_requested" if "revise" in result.values() else "reviewed"
    return result
