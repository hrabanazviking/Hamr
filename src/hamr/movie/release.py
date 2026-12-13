"""Release a reviewed, byte-identical rehearsal after independent playback review."""

from __future__ import annotations

import shutil
import wave
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Literal

from pydantic import Field, field_validator

from .assets import checked, write_json
from .project import Name, Record, Sha, Text, fingerprint, read_json
from .workflow import Movie, now


class Observed(Record):
    observation: Text

    @field_validator("observation")
    @classmethod
    def require_description(cls, value: str) -> str:
        if _normalize(value).strip(" .!") in {
            "ok",
            "pass",
            "passed",
            "approved",
            "n/a",
            "none",
        } or not any(c.isalpha() for c in value):
            raise ValueError("Describe what was seen or heard")
        return value


MOTION_CHECKS = {
    "blink_attachment",
    "follow_through",
    "final_framing",
    "turn",
    "makeup",
    "eye_contact",
    "outer_lashes",
    "hair_silhouette",
    "directional_sheen",
}


class Witness(Observed):
    check: Name
    artifact_sha256: Sha
    start_frame: int
    end_frame_exclusive: int
    disposition: Literal["observed", "cleared", "intentional"]


class Finding(Observed):
    severity: Literal["P0", "P1", "P2"]
    status: Literal["open", "resolved"]
    evidence: Name  # References the timed witness in this shot.
    cause_hypothesis: Text | None = None
    fix: Text
    verification: Text


class IdentityReview(Observed):
    version: int = Field(ge=1, le=1)
    role: Literal["identity_reviewer"]
    reviewer: Text
    candidate: Sha
    spec_sha256: Sha
    baseline_sha256: Sha
    rebuilt_sha256: Sha
    alternate: Literal["lighting", "scale"]
    matched: bool


class ShotReview(Record):
    shot_id: Name
    candidate: Sha
    start_frame: int
    end_frame_exclusive: int
    reviewed_video: bool
    reviewed_audio: bool
    silence_justification: Text | None = None
    evidence: list[Witness] = Field(min_length=1)
    findings: list[Finding]
    identity: IdentityReview | None = None


class Review(Record):
    version: int = Field(ge=1, le=1)
    cut_sha256: Sha
    screening: Sha
    role: Literal["independent_reviewer"]
    reviewer: Text
    decision: Literal["NOT_REVIEWED", "APPROVE", "REJECT"]
    unreviewed_requirements: list[Text]
    shots: list[ShotReview] = Field(min_length=1)


def _silent(path: Path) -> bool:
    # A waiver may cover deliberate digital silence only, never a missing track.
    with wave.open(str(path), "rb") as stream:
        while data := stream.readframes(65536):
            if any(data):
                return False
    return True


def rehearse(movie: Movie, *, verify_only: bool = False) -> dict[str, Any]:
    from .diagnostics import diagnose

    if movie.p.profile != "release":
        raise ValueError("Use profile release to rehearse")
    cut = movie.cut(verify_only=verify_only)
    diagnostics = diagnose(Path(cut["path"]))
    if diagnostics["sha256"] != cut["sha256"]:
        raise ValueError("Rehearsal changed while inspecting media")
    instructions = {}
    shots = []
    for shot in movie.p.shots:
        item = movie.describe(shot)
        packet = read_json(movie.root / item["request"])
        track = packet["audio"]["master"]
        exceptions = shot.intentional_exceptions or {}
        checks = {
            "video": "Watch the entire cut at speed, including motion and adjacent edits.",
            "audio": "Listen to the original mix with picture. Check timing and transitions.",
        }
        artifacts = {"video": item["sha256"], "audio": track["sha256"]}
        identity = None
        if shot.portrait_controls and shot.rebuild:
            from .portrait_review import portrait_recipe

            identity = {
                "version": 1,
                "role": "identity_reviewer",
                "reviewer": "",
                "candidate": item["candidate"],
                "spec_sha256": movie.state["spec"],
                "baseline_sha256": shot.rebuild.baseline.sha256,
                "rebuilt_sha256": shot.rebuild.rebuilt.sha256,
                "alternate": shot.rebuild.alternate,
                "matched": False,
                "observation": "",
            }
            checks.update(portrait_recipe()["checks"])
            artifacts.update({k: ref.sha256 for k, ref in shot.portrait_controls.items()})
            for view in shot.rebuild.nine_view or []:
                direction = (
                    "true overhead, face pointing down the image"
                    if view.elevation_degrees
                    else f"{view.azimuth_degrees}° horizontal, from −Y through −X"
                )
                checks[view.check] = (
                    f"Verify {direction}. Compare the outline, part, eye shape where visible "
                    "and costume to the rebuilt scene and adjacent views."
                )
                artifacts[view.check] = view.image.sha256
        intervals = {}
        for i, flag in enumerate(diagnostics["flags"]):
            start = max(shot.start, flag["start_frame"])
            end = min(shot.end, flag["end_frame_exclusive"])
            if start < end:
                key = f"flag_{i}"
                checks[key] = f"Inspect suspected {flag['kind']} against the brief."
                intervals[key] = (start, end)
                artifacts[key] = cut["sha256"]
        instructions[shot.id] = {
            "direction": shot.direction,
            "checks": checks,
            "exceptions": exceptions,
            "full_hold": item["proof"]["unique_frames"] == 1,
            "missing_portrait_controls": bool(shot.recipe and shot.recipe.face and not identity),
            "rendered_scene_sha256": item.get("scene_sha256"),
            "silence_allowed": "silence" in exceptions and _silent(movie.root / track["path"]),
            "request": item["request"],
        }
        evidence = []
        for key in checks:
            first, end = intervals.get(key, (shot.start, shot.end))
            evidence.append(
                {
                    "check": key,
                    "artifact_sha256": artifacts.get(key, item["sha256"]),
                    "start_frame": first,
                    "end_frame_exclusive": end,
                    "observation": "",
                    "disposition": "" if key in intervals else "observed",
                }
            )
        shots.append(
            {
                "shot_id": shot.id,
                "candidate": item["candidate"],
                "start_frame": shot.start,
                "end_frame_exclusive": shot.end,
                "reviewed_video": False,
                "reviewed_audio": False,
                "evidence": evidence,
                "findings": [],
                **({"identity": identity} if identity else {}),
            }
        )
    key = fingerprint([movie.p.title, cut["sha256"], instructions, shots, diagnostics["flags"]])
    draft = {
        "version": 1,
        "cut_sha256": cut["sha256"],
        "screening": key,
        "role": "independent_reviewer",
        "reviewer": "",
        "decision": "NOT_REVIEWED",
        "unreviewed_requirements": [],
        "shots": shots,
    }
    template = movie.root / "rehearsals" / (key + ".template.json")
    if not verify_only and not template.exists():
        write_json(template, draft)
    return {
        "cut": cut,
        "diagnostics": diagnostics,
        "instructions": instructions,
        "template": str(template),
        "draft": draft,
    }


def _normalize(text: str) -> str:
    return " ".join(text.casefold().split())


def _check_identity(
    review: ShotReview, target: dict[str, Any], brief: dict[str, Any], producer: str, reviewer: str
) -> None:
    if brief["missing_portrait_controls"]:
        raise ValueError(f"{review.shot_id}: face shot requires portrait_controls and rebuild")
    expected, identity = target.get("identity"), review.identity
    if not expected:
        if identity:
            raise ValueError("Unexpected identity record")
        return
    if identity is None or not identity.matched:
        raise ValueError("Separate verification of the rebuilt character is required")
    for field in ("candidate", "spec_sha256", "baseline_sha256", "rebuilt_sha256", "alternate"):
        if getattr(identity, field) != expected[field]:
            raise ValueError(f"Stale identity record: {field}")
    scene = brief["rendered_scene_sha256"]
    if scene is not None and scene != identity.rebuilt_sha256:
        raise ValueError("Rebuilt scene does not match the rendered scene")
    if _normalize(identity.reviewer) in {_normalize(producer), _normalize(reviewer)}:
        raise ValueError("Identity and visual approval require independent reviewers")
    if brief["full_hold"]:
        raise ValueError("A static portrait cannot demonstrate the required turn and blink")


def _bind(report: Review, screening: dict[str, Any], producer: str) -> None:
    draft = screening["draft"]
    if report.screening != draft["screening"] or report.cut_sha256 != draft["cut_sha256"]:
        raise ValueError("Stale screening or movie digest")
    if _normalize(report.reviewer) == _normalize(producer):
        raise ValueError("An independent reviewer must inspect the release")
    if len(report.shots) != len(draft["shots"]):
        raise ValueError("Review must cover every shot exactly once")
    for review, target in zip(report.shots, draft["shots"], strict=True):
        for field in ("shot_id", "candidate", "start_frame", "end_frame_exclusive"):
            if getattr(review, field) != target[field]:
                raise ValueError(f"Stale or duplicate shot review: {field}")
        cited = {w.check for w in review.evidence} & {w["check"] for w in target["evidence"]}
        if any(f.evidence not in cited for f in review.findings):
            raise ValueError("Finding must cite a timed evidence check in the same shot")


def validate(report: Review, screening: dict[str, Any], producer: str) -> None:
    _bind(report, screening, producer)
    if report.unreviewed_requirements or report.decision != "APPROVE":
        raise ValueError("Unreviewed requirements or missing independent approval")
    for review, target in zip(report.shots, screening["draft"]["shots"], strict=True):
        brief = screening["instructions"][review.shot_id]
        _check_identity(review, target, brief, producer, report.reviewer)
        if brief["full_hold"] and "freeze" not in brief["exceptions"]:
            raise ValueError(f"{review.shot_id}: document the full hold in intentional_exceptions")
        if not review.reviewed_video:
            raise ValueError(f"{review.shot_id}: video playback required")
        if not review.reviewed_audio:
            if not (review.silence_justification and brief["silence_allowed"]):
                raise ValueError(f"{review.shot_id}: listen to audio or justify declared silence")
        elif review.silence_justification:
            raise ValueError("Silence waiver conflicts with audio playback attestation")
        expected = {w["check"]: w for w in target["evidence"]}
        seen: set[str] = set()
        observations = {_normalize(review.identity.observation)} if review.identity else set()
        for w in review.evidence:
            ref = expected.get(w.check)
            note = _normalize(w.observation)
            if ref is None or w.check in seen or note in observations:
                raise ValueError(f"Unknown or duplicate evidence in {review.shot_id}")
            seen.add(w.check)
            observations.add(note)
            if w.artifact_sha256 != ref["artifact_sha256"] or not (
                ref["start_frame"]
                <= w.start_frame
                < w.end_frame_exclusive
                <= ref["end_frame_exclusive"]
            ):
                raise ValueError(f"Wrong evidence digest or frame range: {w.check}")
            if w.check.startswith("flag_"):
                index = int(w.check.split("_")[1])
                kind = screening["diagnostics"]["flags"][index]["kind"]
                if w.disposition == "observed" or (
                    w.disposition == "intentional" and kind not in brief["exceptions"]
                ):
                    raise ValueError(f"Inspect {kind} or document the intent in the shot brief")
            elif w.disposition != "observed":
                raise ValueError("Only triage flags accept a disposition")
            minimum = 3 if w.check == "blink_attachment" else 2
            if w.check in MOTION_CHECKS and w.end_frame_exclusive - w.start_frame < minimum:
                raise ValueError(f"{w.check} requires motion evidence")
        if seen != expected.keys():
            raise ValueError(f"Missing required evidence in {review.shot_id}")
        for finding in review.findings:
            if finding.severity in ("P0", "P1") and finding.status == "open":
                raise ValueError(f"Unresolved {finding.severity} in {review.shot_id}")


def _check_history(history: list[dict[str, Any]]) -> None:
    # A fresh form cannot erase a serious finding on the same exact screening.
    unresolved = set()
    for entry in history:
        review = Review.model_validate(entry["report"])
        for shot in review.shots:
            for finding in shot.findings:
                key = (
                    shot.shot_id,
                    finding.severity,
                    finding.evidence,
                    _normalize(finding.observation),
                )
                if finding.severity in ("P0", "P1") and finding.status == "open":
                    unresolved.add(key)
                elif entry is history[-1] and finding.status == "resolved":
                    unresolved.discard(key)
    if unresolved:
        raise ValueError("Unresolved P0/P1 in earlier review. Record the fix and verification")


def release(movie: Movie, report: Path | None, *, verify_only: bool) -> dict[str, Any]:
    """Rebuild the expected binding even for cached approvals. Never regenerate in verify."""
    if verify_only and report is not None:
        raise ValueError("Submit reports with assemble")
    screening = rehearse(movie, verify_only=True)
    draft, cut = screening["draft"], screening["cut"]
    key = draft["screening"]
    approvals = movie.state.setdefault("release_reviews", {})
    if report is not None:
        review = Review.model_validate(read_json(report))
        _bind(review, screening, movie.p.producer)
        # A matching negative review supersedes any previous approval immediately.
        history = approvals.setdefault(key, [])
        if not history or history[-1]["report"] != review.model_dump():
            history.append({"submitted": now(), "report": review.model_dump()})
            movie.save()
    if not approvals.get(key):
        raise ValueError("Independent release review required. Use rehearse and assemble --review")
    current = Review.model_validate(approvals[key][-1]["report"])
    validate(current, screening, movie.p.producer)
    _check_history(approvals[key])
    review_key = fingerprint(current.model_dump())
    target = movie.root / "releases" / (key + ".mov")
    reused = target.exists()
    if not reused:
        if verify_only:
            raise ValueError("Missing release master")
        with TemporaryDirectory(dir=movie.root) as work:
            staged = Path(work) / "release.mov"
            shutil.copyfile(cut["path"], staged)
            checked(staged, cut["sha256"]).replace(target)
    checked(target, cut["sha256"])
    return {
        **cut,
        "path": str(target),
        "reused": reused,
        "profile": "release",
        "review_sha256": review_key,
        "reviewer": current.reviewer,
        "screening": key,
    }
