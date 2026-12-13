"""Strict data for reference measurements and local scene edits."""

from typing import Annotated, Literal

from pydantic import Field, model_validator

from hamr.costume.schema import V2, File, Frame, Index, Label, Note, Num, check, unique
from hamr.movie.project import Record, Sha

Scale = Annotated[float, Field(ge=0.4, le=1.65, allow_inf_nan=False)]
Strength = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
Pair = Annotated[list[V2], Field(min_length=2, max_length=2)]


class Portrait(Record):
    object: Label
    skin: Label
    follow: list[Label] = Field(default_factory=list, max_length=24)
    eyes: Pair
    nose: V2
    cheek_scale: Scale = 1.0
    mandible_scale: Scale = 1.0
    chin_shift: float = Field(default=0.0, ge=-0.26, le=0.26, allow_inf_nan=False)
    nose_scale: Scale = 1.0
    projection_scale: float = Field(default=1.0, ge=0.12, le=1.7, allow_inf_nan=False)
    bridge_ipd: float | None = Field(default=None, ge=0.21, le=0.62, allow_inf_nan=False)
    vellus: Label | None = None
    paint_layer: Label | None = None
    warmth: Strength = 0.0
    nose_shift: float = Field(default=0.0, ge=-0.08, le=0.08, allow_inf_nan=False)
    nose_marks: list[Label] = Field(default_factory=list, max_length=8)
    mark_strength: Strength = 1.0
    bounds: list[Index] | None = Field(default=None, min_length=2, max_length=2)

    @model_validator(mode="after")
    def registration(self):
        check(
            self.eyes[1][0] - self.eyes[0][0] > 6 and abs(self.eyes[0][1] - self.eyes[1][1]) < 1,
            "register a level front view",
        )
        check(
            self.eyes[0][0] < self.nose[0] < self.eyes[1][0] and self.nose[1] > self.eyes[0][1],
            "invalid nose",
        )
        unique([self.skin, *self.follow], "face slot")
        check(self.warmth == 0 or self.paint_layer, "provide a point color layer for warmth")
        unique(self.nose_marks, "mark")
        check(set(self.nose_marks) <= set(self.follow), "marks must follow the face")
        check(not self.bounds or self.bounds[0] < self.bounds[1], "invalid skin bounds")
        return self


class Surface(Record):
    object: Label
    role: Literal["fabric", "embroidery", "binding"]
    uv: Label
    warp: Literal["u", "v"]
    pitch_mm: float = Field(ge=0.18, le=2, allow_inf_nan=False)
    bump_mm: float = Field(ge=0.001, le=0.12, allow_inf_nan=False)
    sheen: float = Field(ge=0, le=0.48, allow_inf_nan=False)
    anisotropy: float = Field(ge=0, le=0.65, allow_inf_nan=False)


class Braid(Record):
    object: Label
    ring_size: int = Field(ge=3, le=96)
    diameter_mm: float = Field(ge=0.025, le=0.32, allow_inf_nan=False)
    pitch_mm: float = Field(ge=0.65, le=32, allow_inf_nan=False)
    strands: int = Field(ge=2, le=36)
    fuzz_per_cm: float = Field(ge=0, le=40, allow_inf_nan=False)
    fuzz_mm: float = Field(ge=0.1, le=3, allow_inf_nan=False)
    hand: Literal["S", "Z"]


class Detail(Record):
    version: Literal["astrally.detail/1"]
    source_sha256: Sha
    camera: Label
    pixels: list[Annotated[int, Field(ge=32, le=8192)]] = Field(min_length=2, max_length=2)
    frames: list[Frame] = Field(min_length=1, max_length=32)
    seed: int = Field(ge=0, le=2**31 - 1)
    lod: Literal["macro", "shot"]
    shader: bool = True
    geometry: bool = True
    portrait: Portrait | None = None
    surfaces: list[Surface] = Field(default_factory=list, max_length=48)
    braids: list[Braid] = Field(default_factory=list, max_length=24)
    protected: list[Label] = Field(default_factory=list, max_length=64)

    @model_validator(mode="after")
    def validate_targets(self):
        unique(self.frames, "frame")
        unique(self.protected, "protected")
        check(sorted(self.frames) == self.frames, "frame order")
        names = unique((s.object for s in self.surfaces), "surface")
        braid = unique((b.object for b in self.braids), "braid")
        check(
            braid <= {s.object for s in self.surfaces if s.role != "fabric"},
            "braid needs a binding or embroidery surface",
        )
        if self.portrait:
            check(self.portrait.object not in names, "face conflicts with cloth")
            names.add(self.portrait.object)
            if self.portrait.vellus:
                check(self.portrait.vellus not in names, "invalid vellus target")
                names.add(self.portrait.vellus)
        check(names and not set(self.protected) & names, "missing or protected targets")
        return self


Contour = Annotated[list[V2 | None], Field(min_length=2, max_length=2)]


class Trace(Record):
    image: File
    note: Note
    expression: Label
    projection: Literal["ortho", "perspective", "estimated", "unknown"]
    pitch_deg: Num | None
    yaw_deg: Num | None
    lens_mm: Num | None = None
    eyes: Pair
    cheek: Contour | None
    jaw: Contour | None
    chin: V2 | None
    mouth: V2 | None
    alae: Pair | None
    nose: V2 | None
    profile: File | None = None
    profile_scale_px: float | None = Field(default=None, gt=0, le=8192)
    profile_bridge_tip: Pair | None = None
    hidden: list[
        Literal[
            "left_cheek", "right_cheek", "left_jaw", "right_jaw", "chin", "alae", "nose", "mouth"
        ]
    ] = Field(default_factory=list)
    uncertainty_px: float = Field(ge=0.1, le=20, allow_inf_nan=False)

    @model_validator(mode="after")
    def calibration(self):
        check(self.eyes[1][0] - self.eyes[0][0] > 6, "invalid eye line")
        check(
            all(x is None for x in (self.profile, self.profile_bridge_tip, self.profile_scale_px))
            or all(
                x is not None
                for x in (self.profile, self.profile_bridge_tip, self.profile_scale_px)
            ),
            "need independently registered profile and scale",
        )
        for pair in (self.cheek, self.jaw, self.alae):
            check(not pair or None in pair or pair[1][0] > pair[0][0], "expected ordered landmarks")
        return self


class Compare(Record):
    version: Literal["astrally.face-trace/1"]
    reference: Trace
    candidate: Trace
    ratio_tolerance: float = Field(gt=0, le=0.3, allow_inf_nan=False)
    angle_tolerance_deg: float = Field(gt=0, le=30, allow_inf_nan=False)
    tone_tolerance: float = Field(gt=0, le=0.4, allow_inf_nan=False)
