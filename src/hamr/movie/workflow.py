"""One locked workspace per project. Requests, media and decisions have distinct keys."""

from __future__ import annotations

import fcntl
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from . import media, render
from .assets import Assets, checked, write_json
from .project import Blocking, Native, Project, Shot, fingerprint, read_json, sha256
from .recipes import compile_shot


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def session(path: Path) -> Iterator[Movie]:
    path = path.resolve(strict=True)
    project = Project.model_validate(read_json(path))
    root = path.with_name(path.name + ".work")
    root.mkdir(exist_ok=True)
    children = ["assets", "audio", "requests", "scenes", "clips", "exports", "handoffs"]
    if project.profile == "release":
        children += ["rehearsals", "releases"]
    for entry in [root, *(root / s for s in [*children, "state.json", "lock"])]:
        if entry.is_symlink():
            raise ValueError(f"Unexpected symlink in workspace: {entry}")
    with (root / "lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError("This project is busy") from exc
        for name in children:
            (root / name).mkdir(exist_ok=True)
        state_file = root / "state.json"
        if state_file.exists():
            state = read_json(state_file)
            if state.get("version") != 1 or not state.get("master"):
                raise ValueError("Invalid or unsupported project state")
        else:
            # Failed initial validation may have prepared some packets, but no jobs.
            if any(any((root / name).iterdir()) for name in children[3:]):
                raise ValueError("Missing state.json in existing workspace")
            state = {
                "version": 1,
                "slices": {},
                "scenes": {},
                "jobs": {},
                "attempts": [],
                "reviews": [],
                "exports": {},
            }
        yield Movie(root, project, state)


class Movie:
    def __init__(self, root: Path, project: Project, state: dict[str, Any]):
        self.root = root
        self.p = project
        self.state = state
        self.assets = Assets(root, project, state)
        self.requests = self.assets.prepare()
        self.save()

    def save(self) -> None:
        write_json(self.root / "state.json", self.state)

    def select(self, shot_id: str | None) -> list[Shot]:
        shots = [s for s in self.p.shots if shot_id is None or s.id == shot_id]
        if not shots:
            raise ValueError(f"Unknown shot: {shot_id}")
        return shots

    def job_key(self, shot: Shot) -> str:
        # Editing notes, cut positions or approval metadata needs new QC, not new pixels.
        inputs: dict[str, Any] = {"frames": shot.end - shot.start, **self.p.video}
        if isinstance(shot.source, Blocking):
            inputs.update(
                source=shot.source.model_dump(),
                scene=self.state["scene_key"],
                tools=self.assets.tools,
                exposure=shot.exposure,
                reveal=shot.reveal,
            )
        elif isinstance(shot.source, Native):
            inputs.update(
                source=shot.source.model_dump(), start=shot.start, tools=self.assets.native_tools
            )
        else:
            inputs.update(import_sha256=shot.source.clip.sha256)
        return fingerprint(inputs)

    def describe(self, shot: Shot) -> dict[str, Any]:
        job_key = self.job_key(shot)
        job = self.state["jobs"].get(job_key, {"status": "planned"})
        key = self.requests[shot.id]
        item = {**job, "id": shot.id, "request": f"requests/{key}.json", "job": job_key}
        if shot.recipe:
            item["checklist"] = compile_shot(self.p, shot)["review"]
        if job["status"] != "rendered":
            return item
        clip = self.root / "clips" / (job_key + ".mov")
        checked(clip, job["sha256"])
        if job["proof"]["unique_frames"] < 2 and not self._allows_hold(shot):
            raise ValueError("Static clip, no temporal motion")
        token = fingerprint([key, job["sha256"]])
        item.update(candidate=token, clip=str(clip), status="pending")
        for review in self.state["reviews"]:
            if (
                review["decision"] == "reject"
                and review["frames_sha256"] == job["proof"]["frames_sha256"]
            ):
                item.update(status="rejected", review=review)
                break
            if review["candidate"] == token:
                if (
                    review["decision"] != "accept"
                    or review["id"] != shot.id
                    or review["frames_sha256"] != job["proof"]["frames_sha256"]
                    or review["sha256"] != job["sha256"]
                    or (
                        shot.recipe
                        and (
                            not 0 <= review["frame"] < shot.end - shot.start
                            or review["master_sample"]
                            != self.p.sample(shot.start + review["frame"])
                        )
                    )
                    or not review["by"].strip()
                    or not review["note"].strip()
                    or review["by"].casefold() == self.p.producer.casefold()
                ):
                    raise ValueError("Invalid acceptance record")
                item.update(status="accepted", review=review)
        return item

    def summary(self) -> dict[str, Any]:
        return {
            "workspace": str(self.root),
            "profile": self.p.profile,
            "master_sha256": self.state["master"],
            "shots": [self.describe(s) for s in self.p.shots],
            "attempts": len(self.state["attempts"]),
            "frames_charged": sum(a["frames"] for a in self.state["attempts"]),
            "budget": self.p.budget.model_dump(),
        }

    def scene(self) -> Path:
        key = self.state["scene_key"]
        scene = self.root / "scenes" / (key + ".blend")
        if key not in self.state["scenes"]:
            if scene.exists():
                raise ValueError(f"Unregistered scene: {scene}")
            spec = self.root / "assets" / (self.state["spec"] + ".yaml")
            render.build(spec, scene)
            self.state["scenes"][key] = sha256(scene)
            self.save()
        return checked(scene, self.state["scenes"][key])

    def generate(self, shot_id: str | None, retry: bool = False) -> dict[str, Any]:
        jobs: dict[str, Shot] = {}
        for shot in self.select(shot_id):
            item = self.describe(shot)
            status = item["status"]
            if retry:
                if not shot_id or status not in ("failed", "running"):
                    raise ValueError("Retry requires one failed or interrupted shot")
            elif status in ("failed", "running"):
                raise ValueError(f"{shot.id}: {status} job, inspect state before --retry")
            elif status != "planned":
                continue
            jobs.setdefault(item["job"], shot)

        attempts = self.state["attempts"]
        budget = self.p.budget
        frames = sum(a["frames"] for a in attempts)
        for shot in jobs.values():
            frames += shot.end - shot.start
            if (
                sum(a["id"] == shot.id for a in attempts) >= budget.max_attempts_per_shot
                or frames > budget.max_total_frames
            ):
                raise ValueError(f"{shot.id}: attempt or total frame budget exceeded")
        for key, shot in jobs.items():
            self._run(key, shot)
        return {**self.summary(), "generated": [s.id for s in jobs.values()]}

    def _allows_hold(self, shot: Shot) -> bool:
        return self.p.profile == "release" or "freeze" in (shot.intentional_exceptions or {})

    def _run(self, key: str, shot: Shot) -> None:
        count = shot.end - shot.start
        target = self.root / "clips" / (key + ".mov")
        if target.exists():
            raise ValueError(f"Unregistered clip: inspect {target} before retrying")
        job: dict[str, Any] = {
            "id": shot.id,
            "job": key,
            "request_key": self.requests[shot.id],
            "started": now(),
            "source": shot.source.type,
            "frames": count,
            "status": "running",
        }
        self.state["attempts"].append(job)
        self.state["jobs"][key] = job
        self.save()  # Reserve before even starting Blender, including on interruption.
        try:
            with TemporaryDirectory(dir=self.root) as work:
                out = Path(work) / "shot.mov"
                if isinstance(shot.source, Blocking):
                    scene = self.scene()
                    job["scene_sha256"] = self.state["scenes"][self.state["scene_key"]]
                    render.render(
                        scene,
                        out,
                        camera=shot.source.camera,
                        action=shot.source.action,
                        exposure=shot.exposure,
                        reveal=shot.reveal,
                        frames=count,
                        **self.p.video,
                    )
                elif isinstance(shot.source, Native):
                    from . import native

                    tools = self.assets.native_tools
                    checked(native.binary_path(), tools["binary_sha256"])
                    parameters = shot.source.model_dump(exclude={"type"})
                    job["native"] = {**tools, "start": shot.start, **parameters}
                    native.render(
                        out, start=shot.start, frames=count, **{**parameters, **self.p.video}
                    )
                    checked(native.binary_path(), tools["binary_sha256"])
                else:
                    digest = shot.source.clip.sha256
                    shutil.copyfile(self.root / "assets" / (digest + ".mov"), out)
                    checked(out, digest)
                proof = media.inspect_clip(out, frames=count, **self.p.video)
                if proof["unique_frames"] < 2 and not self._allows_hold(shot):
                    raise ValueError("Static clip, no temporal motion")
                digest = sha256(out)
                out.replace(target)
                job.update(status="rendered", sha256=digest, proof=proof, finished=now())
        except Exception as exc:
            job.update(status="failed", error=str(exc), finished=now())
            raise
        finally:
            self.save()

    def review(
        self,
        shot_id: str,
        candidate: str,
        decision: str,
        by: str,
        note: str,
        frame: int | None = None,
    ) -> dict[str, Any]:
        by, note = by.strip(), note.strip()
        if not by or not note or by.casefold() == self.p.producer.casefold():
            raise ValueError("Require independent reviewer and nonempty note")
        shot = self.select(shot_id)[0]
        item = self.describe(shot)
        if (shot.recipe and frame is None) or (
            frame is not None and (type(frame) is not int or not 0 <= frame < shot.end - shot.start)
        ):
            raise ValueError("Specify a valid shot-local --frame for the observation")
        if decision not in ("accept", "reject") or candidate != item.get("candidate"):
            raise ValueError("Invalid decision or stale candidate token")
        if item["status"] != "pending" and not (
            item["status"] == "accepted" and decision == "reject"
        ):
            raise ValueError("Already reviewed, change the source to replace a rejected take")
        record = {
            "id": shot_id,
            "candidate": candidate,
            "decision": decision,
            "by": by,
            "note": note,
            "time": now(),
            "sha256": item["sha256"],
            "frames_sha256": item["proof"]["frames_sha256"],
        }
        if frame is not None:
            record.update(frame=frame, master_sample=self.p.sample(shot.start + frame))
        self.state["reviews"].append(record)
        self.save()
        return record

    def finish(self, *, verify_only: bool, report: Path | None = None) -> dict[str, Any]:
        if self.p.profile == "release":
            from .release import release

            return release(self, report, verify_only=verify_only)
        if report is not None:
            raise ValueError("Set profile to release before submitting a release review")
        return self.cut(verify_only=verify_only)

    def cut(self, *, verify_only: bool) -> dict[str, Any]:
        """A technical movie or a review-only cut, depending on the project profile."""
        clips = []
        counts = []
        candidates = []
        for shot in self.p.shots:
            item = self.describe(shot)
            if item["status"] != "accepted":
                raise ValueError(f"{shot.id}: {item['status']}, need accepted candidate")
            clips.append(Path(item["clip"]))
            counts.append(shot.end - shot.start)
            candidates.append(item["candidate"])
        master = self.root / "assets" / (self.state["master"] + ".wav")
        key = fingerprint([self.state["master"], candidates, self.assets.tools["ffmpeg"]])
        folder = "rehearsals" if self.p.profile == "release" else "exports"
        target = self.root / folder / (key + ".mov")
        registry = self.state.setdefault(folder, {})
        record = registry.get(key)
        if record:
            if (
                record["candidates"] != candidates
                or record["master_sha256"] != self.state["master"]
            ):
                raise ValueError("Stale cut provenance")
            checked(target, record["sha256"])
            proof = media.verify(clips, master, target, counts=counts, **self.p.video)
            if proof != record["proof"]:
                raise ValueError("Export verification differs from saved record")
            return {**record, "path": str(target), "reused": True}
        if verify_only or target.exists():
            raise ValueError("No registered export for this cut")
        with TemporaryDirectory(dir=self.root) as work:
            out = Path(work) / "cut.mov"
            proof = media.assemble(clips, master, out, counts=counts, **self.p.video)
            record = {
                "candidates": candidates,
                "master_sha256": self.state["master"],
                "proof": proof,
                "sha256": sha256(out),
                "created": now(),
            }
            out.replace(target)
        registry[key] = record
        self.save()
        return {**record, "path": str(target), "reused": False}
