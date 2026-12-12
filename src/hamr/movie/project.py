"""Strict authoring document. All timeline positions are absolute and zero based."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Name = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_-]{0,63}$")]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Dimension = Annotated[int, Field(ge=16, le=4096, multiple_of=2)]
Sha = Annotated[str, StringConstraints(pattern="^[a-f0-9]{64}$")]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def fingerprint(value: object) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(payload.encode()).hexdigest()


def read_json(path: Path) -> dict[str, Any]:
    def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for key, value in pairs:
            if key in out:
                raise ValueError(f"duplicate key: {key}")
            out[key] = value
        return out

    value = json.loads(path.read_bytes(), object_pairs_hook=unique)
    if not isinstance(value, dict):
        raise ValueError(f"expected a JSON object in {path}")
    return value


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Approved(Record):
    path: Text
    sha256: Sha
    approved_by: Text


class Character(Record):
    spec: Text
    canon: Text
    references: list[Approved] = Field(default_factory=list)


class Blocking(Record):
    type: Literal["hamr"]
    camera: Literal["arc", "push", "pullback"]
    action: Literal["wave", "nod"]


class Native(Record):
    type: Literal["native"]
    seed: int = Field(ge=0, le=2**32 - 1)
    camera: Literal["locked", "drift", "push"] = "locked"
    wind: float = Field(default=1.0, ge=0, le=2, allow_inf_nan=False)
    yaw: float = Field(default=0.0, ge=-20, le=20, allow_inf_nan=False)
    pitch: float = Field(default=-2.0, ge=-10, le=10, allow_inf_nan=False)
    fov: float = Field(default=38.0, ge=30, le=70, allow_inf_nan=False)


class Imported(Record):
    type: Literal["import"]
    clip: Approved
    origin: Text


class Observation(Record):
    sha256: Sha
    fps: int = Field(ge=1, le=240)
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    reviewer: Text
    observation: Text

    @model_validator(mode="after")
    def interval(self) -> Observation:
        if self.start >= self.end:
            raise ValueError("reference window must be nonempty")
        return self


class TimedObservation(Record):
    """Shot ticks from a hamr.reference_video report. Keep fractional and variable rates."""

    sha256: Sha
    shot: Name
    time_base: Annotated[str, StringConstraints(pattern=r"^[1-9][0-9]*/[1-9][0-9]*$")]
    start_pts: int
    end_pts: int
    reviewer: Text
    observation: Text

    @model_validator(mode="after")
    def interval(self) -> TimedObservation:
        if self.start_pts >= self.end_pts:
            raise ValueError("reference window must be nonempty")
        return self


class Recipe(Record):
    version: int = Field(ge=1, le=1)
    name: Literal["atmospheric_space", "reflective_environment", "continuous_scale_reveal"]
    subject: Text
    composition: Text
    camera_start: Text
    camera_end: Text
    lighting: Text
    palette: Text
    exposure_ev: float = Field(default=0, ge=-5, le=5, allow_inf_nan=False)
    sound: Text
    sound_frame: int = Field(default=0, ge=0)
    subtitle: Text | None = None
    face: bool = False
    variant: Literal["layout", "detail"] | None = None
    edge_optics: bool = False
    surface: Text | None = None
    reveal_frame: int | None = Field(default=None, gt=0)
    evidence: list[Observation | TimedObservation] = Field(default_factory=list)
    style: Literal["stylized", "naturalistic"] = "stylized"


class CharacterView(Record):
    """Orthographic still, in a character-relative orbit about a fixed pivot."""

    scene_sha256: Sha
    image: Approved
    azimuth_degrees: int = Field(ge=0, le=315, multiple_of=45)
    elevation_degrees: int
    projection: Literal["orthographic"]
    ortho_scale: float = Field(gt=0, allow_inf_nan=False)
    distance: float = Field(gt=0, allow_inf_nan=False)
    target: list[Annotated[float, Field(allow_inf_nan=False)]] = Field(min_length=3, max_length=3)

    @property
    def check(self) -> str:
        return (
            "view_overhead" if self.elevation_degrees == 90 else f"view_{self.azimuth_degrees:03}"
        )


class Rebuild(Record):
    baseline: Approved
    rebuilt: Approved
    alternate: Literal["lighting", "scale"]
    nine_view: list[CharacterView] | None = None
    camera_report: Approved | None = None

    @model_validator(mode="after")
    def matched_orbit(self) -> Rebuild:
        views = self.nine_view
        if views is None:
            if self.camera_report:
                raise ValueError("Camera report requires its nine_view evidence")
            return self
        expected = {(angle, 0) for angle in range(0, 360, 45)} | {(0, 90)}
        if (
            len(views) != 9
            or {(v.azimuth_degrees, v.elevation_degrees) for v in views} != expected
            or len({v.image.sha256 for v in views}) != 9
        ):
            raise ValueError("Require eight distinct horizontal views and a true overhead view")
        if any(v.scene_sha256 != self.rebuilt.sha256 for v in views):
            raise ValueError("All nine views must come from the pinned rebuilt scene")
        if len({(v.ortho_scale, v.distance, tuple(v.target)) for v in views}) != 1:
            raise ValueError("Inconsistent nine-view camera geometry")
        return self


class Shot(Record):
    id: Name
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    direction: Text
    source: Blocking | Imported | Native = Field(discriminator="type")
    references: list[Approved] = Field(default_factory=list)
    recipe: Recipe | None = None
    intentional_exceptions: dict[Literal["freeze", "black", "silence"], Text] | None = None
    portrait_controls: dict[Name, Approved] | None = None
    rebuild: Rebuild | None = None

    @model_validator(mode="after")
    def validate_recipe(self) -> Shot:
        if (self.portrait_controls is None) != (self.rebuild is None):
            raise ValueError("Provide both portrait_controls and rebuild for a matched comparison")
        if self.portrait_controls is not None:
            views = {"front", "quarter", "profile"}
            required = {f"{angle}_{look}" for angle in views for look in ("matte", "finish")}
            if (
                self.portrait_controls.keys() != required | {"alternate"}
                or len({ref.sha256 for ref in self.portrait_controls.values()}) != 7
                or isinstance(self.source, Native)
            ):
                raise ValueError(
                    "Provide six distinct front/quarter/profile controls and one alternate"
                )
        if isinstance(self.source, Native) and (
            self.end > 1_000_000 or self.end - self.start > 3600
        ):
            raise ValueError("Native shot exceeds frame range")
        r = self.recipe
        if not r:
            return self
        length = self.end - self.start
        if r.sound_frame >= length:
            raise ValueError("sound_frame must fall inside the shot")
        if r.name != "atmospheric_space" and (r.variant or r.edge_optics):
            raise ValueError("layout/detail and edge optics require atmospheric_space")
        if r.face and isinstance(self.source, Native):
            raise ValueError("Native environment shots do not support face direction")
        if r.face and r.edge_optics:
            raise ValueError("keep portrait optics clean")
        if r.name == "continuous_scale_reveal":
            if r.reveal_frame is None or not 0 < r.reveal_frame < length - 1 or not r.surface:
                raise ValueError("give a reflection surface and an interior reveal_frame")
            if isinstance(self.source, Native):
                raise ValueError("Native camera does not support pullback")
            if isinstance(self.source, Blocking) and self.source.camera != "pullback":
                raise ValueError("continuous_scale_reveal requires a Hamr pullback camera")
        elif r.reveal_frame is not None:
            raise ValueError("reveal_frame requires continuous_scale_reveal")
        if r.name == "reflective_environment" and not r.surface:
            raise ValueError("give a reflective surface")
        if r.name == "atmospheric_space" and r.surface is not None:
            raise ValueError("surface is a reflection control")
        return self

    @property
    def exposure(self) -> float:
        return self.recipe.exposure_ev if self.recipe else 0.0

    @property
    def reveal(self) -> int:
        return self.recipe.reveal_frame if self.recipe and self.recipe.reveal_frame else 0


class Budget(Record):
    max_attempts_per_shot: int = Field(gt=0)
    max_total_frames: int = Field(gt=0)
    external_cents: int = Field(ge=0, le=0)


class Project(Record):
    version: int = Field(ge=1, le=1)
    title: Text
    producer: Text
    profile: Literal["technical", "release"] = "technical"
    fps: int = Field(ge=1, le=60)
    rate: int = Field(ge=8000, le=96000)
    width: Dimension
    height: Dimension
    master: Text
    stems: dict[Name, Text] = Field(default_factory=dict)
    beats: list[int] = Field(default_factory=list)
    character: Character
    budget: Budget
    shots: list[Shot] = Field(min_length=1)

    @model_validator(mode="after")
    def timeline(self) -> Project:
        previous = 0
        ids: set[str] = set()
        for shot in self.shots:
            if shot.id in ids:
                raise ValueError(f"duplicate shot id: {shot.id}")
            ids.add(shot.id)
            if shot.start != previous or shot.end - shot.start < 2:
                raise ValueError(f"{shot.id}: require contiguous shots of at least two frames")
            previous = shot.end
        if previous * self.rate % self.fps:
            raise ValueError("project end must land on a whole audio sample")
        if self.beats != sorted(set(self.beats)) or any(
            b < 0 or b >= self.sample(previous) for b in self.beats
        ):
            raise ValueError("beats must be increasing sample offsets inside the master")
        if "master" in self.stems:
            raise ValueError("reserved stem name: master")
        return self

    def sample(self, frame: int) -> int:
        # Floor absolute boundaries. Even if rate/fps is fractional, windows tile exactly.
        return frame * self.rate // self.fps

    @property
    def video(self) -> dict[str, int]:
        return {"fps": self.fps, "width": self.width, "height": self.height}

    def window(self, shot: Shot) -> dict[str, Any]:
        start, end = self.sample(shot.start), self.sample(shot.end)
        return {
            "start_sample": start,
            "end_sample": end,
            "beats": [
                {
                    "sample": b - start,
                    "frame": ((b + 1) * self.fps - 1) // self.rate - shot.start,
                }
                for b in self.beats
                if start <= b < end
            ],
        }
