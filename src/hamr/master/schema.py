"""Local, closed, versioned asset and fit documents. Distances are metres."""

from typing import Annotated, Literal

from pydantic import Field, StringConstraints, model_validator

from hamr.costume.schema import V2, V3, File, Frame, Index, Label, Note, check, unique
from hamr.movie.project import Name, Record, Sha

Version = Annotated[str, StringConstraints(pattern=r"^[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}$")]
Value = Annotated[float, Field(allow_inf_nan=False, ge=-0.5, le=0.5)]


class Channel(Record):
    name: Name
    targets: list[Label] = Field(min_length=1, max_length=32)
    axis: Literal["x", "y", "z"]
    operation: Literal["scale", "shift"]
    side: Literal["both", "positive", "negative"] = "both"
    lower: V3
    upper: V3
    feather: V3
    origin: float = Field(default=0.0, allow_inf_nan=False, ge=-100, le=100)
    limit: float = Field(gt=0, le=0.5, allow_inf_nan=False)

    @model_validator(mode="after")
    def validate_region(self):
        unique(self.targets, "target")
        check(
            all(
                0 < 2 * f <= hi - lo
                for lo, hi, f in zip(self.lower, self.upper, self.feather, strict=True)
            ),
            f"{self.name}: invalid region or feather",
        )
        if self.operation == "shift":
            check(
                self.origin == 0 and self.limit <= 0.1, "shift is in metres and has no scale origin"
            )
        return self


class Asset(Record):
    version: Literal["astrally.master/1"]
    id: Name
    revision: Version
    provenance: Note
    license: Note
    source_sha256: Sha
    rig: Label
    body: list[Label] = Field(min_length=1, max_length=64)
    fittings: list[Label] = Field(default_factory=list, max_length=64)
    midline: float = Field(default=0.0, ge=-100, le=100, allow_inf_nan=False)
    poses: list[Frame] = Field(min_length=1, max_length=24)
    controls: list[Channel] = Field(min_length=1, max_length=48)

    def document(self):
        """Canonical descriptor. An omitted fittings list keeps a body-only pin stable."""
        return self.model_dump(exclude={"fittings"} if not self.fittings else None)

    @model_validator(mode="after")
    def validate_routing(self):
        unique(self.body + self.fittings, "master mesh")
        check(all(len(c.name) <= 59 for c in self.controls), "control name too long for Blender")
        unique(self.poses, "pose")
        unique((c.name for c in self.controls), "channel")
        check(self.poses == sorted(self.poses), "pose order")
        check(
            all(
                set(c.targets) <= set(self.body) or set(c.targets) <= set(self.fittings)
                for c in self.controls
            ),
            "each channel must target only the master body or only its fittings",
        )
        return self


class Select(Record):
    id: Name
    revision: Version
    pin: Sha


class Mark(Record):
    id: Name
    object: Label
    vertex: Index
    xy: V2


class Reference(Record):
    image: File
    camera: Label
    frame: Frame
    role: Literal["fit", "diagnostic"]
    note: Note
    marks: list[Mark] = Field(min_length=1, max_length=256)


class Fit(Record):
    version: Literal["astrally.master-fit/1"]
    master: Select
    values: dict[Name, Value] = Field(min_length=1, max_length=48)
    reference: Reference | None = None

    def validate_for(self, a: Asset):
        cs = {c.name: c for c in a.controls}
        for k, value in self.values.items():
            check(k in cs, f"unknown control {k}")
            check(abs(value) <= cs[k].limit, f"{k}: out of range")
        if self.reference:
            ref = self.reference
            check(ref.frame in a.poses, "unregistered reference pose")
            unique((m.id for m in ref.marks), "reference landmark")
            check(all(m.object in a.body for m in ref.marks), "landmark outside selected meshes")
