"""Strict costume-v1 data. Paths in a brief are local reference files only."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Annotated, Literal

import numpy as np
from PIL import Image
from pydantic import Field, StringConstraints, model_validator

from hamr.movie.project import Name, Record, Sha, read_json, sha256

from .route import SUBTYPES

Num = Annotated[float, Field(allow_inf_nan=False, ge=-1e5, le=1e5)]
Positive = Annotated[float, Field(gt=0, le=1e5, allow_inf_nan=False)]
Unit = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
V2 = Annotated[list[Num], Field(min_length=2, max_length=2)]
V3 = Annotated[list[Num], Field(min_length=3, max_length=3)]
Label = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=63, pattern=r"^[^\x00-\x1f/\\]+$"
    ),
]
Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=4, max_length=900)]
Index = Annotated[int, Field(ge=0, le=10_000_000)]
Frame = Annotated[int, Field(ge=0, le=1_000_000)]
Pixel = Annotated[int, Field(ge=0, lt=4096)]


def check(ok, message):
    if not ok:
        raise ValueError(message)


def unique(items, where):
    keys = list(items)
    check(len(set(keys)) == len(keys), f"duplicate {where}")
    return set(keys)


class File(Record):
    path: Annotated[str, StringConstraints(min_length=1, max_length=400)]
    sha256: Sha

    def local(self, root: Path):
        f = (root / self.path).resolve()
        check(
            not Path(self.path).is_absolute() and f.is_relative_to(root.resolve()) and f.is_file(),
            f"Expected local file under manifest folder: {self.path}",
        )
        check(sha256(f) == self.sha256, f"Reference changed: {self.path}")
        return f


class Camera(Record):
    object: Label
    position_m: V3
    rotation_xyz_deg: V3
    projection: Literal["ortho", "perspective"]
    width_m: Positive | None = None
    focal_mm: Positive | None = None
    sensor_mm: Positive = 36
    shift: V2 = Field(default_factory=lambda: [0.0, 0.0])
    calibration: Note

    @model_validator(mode="after")
    def calibrated(self):
        ortho = self.projection == "ortho"
        check(
            (self.width_m is not None) == ortho and (self.focal_mm is None) == ortho,
            "choose ortho width_m or perspective focal_mm",
        )
        return self


class Point(Record):
    object: Label
    vertex: Index
    xy: V2
    feature: Label


class Observation(Record):
    state: Literal["observed", "inferred", "hidden"]
    note: Note
    landmarks: list[Point] = Field(default_factory=list, max_length=128)


class Crossing(Record):
    front: Name
    back: Name
    x: Pixel
    y: Pixel


class Section(Record):
    """Point on the image with an independently specified material stack."""

    id: Name
    x: Pixel
    y: Pixel
    owner: Name
    absent: list[Name] = Field(default_factory=list, max_length=128)
    under: Name | None = None
    min_relief_mm: Positive | None = None
    min_thickness_mm: Positive | None = None

    @model_validator(mode="after")
    def measured(self):
        unique(self.absent, "absent part")
        check(self.owner not in self.absent and self.under not in self.absent, "conflicting stack")
        check(self.under is None or self.owner != self.under, "self overlap")
        check(bool(self.absent or self.under or self.min_thickness_mm), "empty section")
        check(self.min_relief_mm is None or self.under, "relief needs an underlying part")
        return self


class Construction(Record):
    """Topology of each physical object after modifiers."""

    components: int = Field(default=1, ge=1, le=256)
    boundaries: int = Field(ge=0, le=256)
    genus: int = Field(default=0, ge=0, le=256)
    rationale: Note


class ShoulderArc(Record):
    """Native-pixel visible top contour. Sample regularly from neck to arm."""

    id: Name
    owner: Name
    profile: Literal["exposed", "puff", "angular"]
    xy: list[Annotated[list[Pixel], Field(min_length=2, max_length=2)]] = Field(
        min_length=5, max_length=128
    )
    band_px: int = Field(ge=3, le=512)
    tolerance_px: float = Field(ge=1, le=128, allow_inf_nan=False)
    bend_tolerance_px: float = Field(ge=1, le=128, allow_inf_nan=False)

    @model_validator(mode="after")
    def registered(self):
        steps = {b[0] - a[0] for a, b in zip(self.xy, self.xy[1:], strict=False)}
        check(len(steps) == 1 and 0 not in steps, f"{self.id}: sample with equal nonzero x steps")
        check(self.tolerance_px < self.band_px, f"{self.id}: band must exceed tolerance")
        return self


class View(Record):
    id: Name
    role: Literal["fit", "holdout", "diagnostic"]
    frame: Frame
    image: File
    mask: File
    camera: Camera
    observations: dict[Name, Observation]
    sections: list[Section] = Field(default_factory=list, max_length=256)
    shoulder_arcs: list[ShoulderArc] = Field(default_factory=list, max_length=16)
    crossings: list[Crossing] = Field(default_factory=list, max_length=512)


class Anchor(Record):
    object: Label
    bone: Label | None = None
    vertex: Index
    offset_m: V3
    tolerance_mm: Positive = 1.0


class Part(Record):
    id: Name
    label: int = Field(ge=1, le=254)
    category: Name
    subtype: Name
    side: Literal["left", "right", "center", "bilateral"]
    layer: int = Field(ge=0, le=100)
    material: Label
    finish: Literal["fabric", "leather", "metal", "skin", "gem", "other"]
    repeat_mm: Positive | None = None
    count: int = Field(ge=1, le=256)
    objects: list[Label] = Field(min_length=1, max_length=256)
    binding: Literal["rigid", "soft", "fixed"]
    anchors: dict[Label, Anchor] = Field(default_factory=dict)
    min_gap_mm: float = Field(default=0.25, ge=0, le=100, allow_inf_nan=False)
    max_stretch: Unit = 0.25
    min_iou: Unit = 0.95
    max_landmark: Unit = 0.01
    max_dimension: Unit = 0.01
    max_edge: Unit = 0.02
    uv_required: bool = True
    construction: Construction | None = None
    intent: Note

    @model_validator(mode="after")
    def valid(self):
        check(
            self.category in SUBTYPES and self.subtype in SUBTYPES[self.category][1],
            f"{self.id}: unsupported category/subtype",
        )
        check(
            len(unique(self.objects, "object")) == self.count,
            f"{self.id}: count must equal named instances",
        )
        check(set(self.anchors) <= set(self.objects), f"{self.id}: anchor owner")
        if self.binding != "fixed":
            check(
                set(self.anchors) == set(self.objects), f"{self.id}: bind each instance to a socket"
            )
        for a in self.anchors.values():
            check(a.object not in self.objects, f"{self.id}: self anchor")
        check(
            (self.category == "body") == (self.layer == 0),
            f"{self.id}: layer zero reserved for body",
        )
        if self.category in ("plate", "buckle"):
            check(self.binding == "rigid", f"{self.id}: rigid hardware required")
        return self


class Edge(Record):
    start: V2
    handles: list[V2] = Field(default_factory=list, max_length=2)
    treatment: Literal["sewn", "hem", "open", "fold"]


class Panel(Record):
    id: Name
    part: Name
    grain: V2
    allowance_mm: float = Field(ge=0, le=100, allow_inf_nan=False)
    edges: list[Edge] = Field(min_length=3, max_length=80)

    def length(self, i):
        edge = self.edges[i]
        p = np.array(
            [edge.start, *edge.handles, self.edges[(i + 1) % len(self.edges)].start], float
        )
        u = np.linspace(0, 1, 129)[:, None, None]
        a = p[None, :, :]
        for _ in range(len(p) - 1):
            a = (1 - u) * a[:, :-1] + u * a[:, 1:]
        return float(np.linalg.norm(np.diff(a[:, 0], axis=0), axis=1).sum())

    @model_validator(mode="after")
    def valid(self):
        check(math.hypot(*self.grain) > 1e-6, f"{self.id}: missing grain")
        p = np.array([e.start for e in self.edges])
        check(all(math.dist(q, p[i - 1]) > 0.001 for i, q in enumerate(p)), f"{self.id}: zero edge")
        check(
            float((p[:, 0] * np.roll(p[:, 1], -1) - p[:, 1] * np.roll(p[:, 0], -1)).sum()) > 1e-5,
            f"{self.id}: order pattern counterclockwise",
        )
        return self


class SeamEnd(Record):
    panel: Name
    edge: Index
    object: Label
    vertices: list[Index] = Field(min_length=2, max_length=4096)


class Seam(Record):
    id: Name
    a: SeamEnd
    b: SeamEnd
    orientation: Literal["opposed"]
    ease: float = Field(default=0, ge=0, le=0.3, allow_inf_nan=False)
    gap_mm: Positive = 1.0


class Brief(Record):
    version: Literal["astrally.costume/1"]
    producer: Label
    provenance: Note
    midline_x_m: Num = 0.0
    overall_iou: Unit = 0.97
    parts: list[Part] = Field(min_length=2, max_length=128)
    poses: list[Frame] = Field(min_length=2, max_length=128)
    views: list[View] = Field(min_length=1, max_length=32)
    panels: list[Panel] = Field(default_factory=list, max_length=256)
    seams: list[Seam] = Field(default_factory=list, max_length=512)

    @model_validator(mode="after")
    def graph(self):
        ids = unique((p.id for p in self.parts), "part id")
        unique((o for p in self.parts for o in p.objects), "object owner")
        unique((p.label for p in self.parts), "mask id")
        unique((v.id for v in self.views), "view")
        unique((p.id for p in self.panels), "panel")
        unique((s.id for s in self.seams), "seam")
        unique(self.poses, "frame")
        check(self.poses == sorted(self.poses), "poses must be in order")
        check(
            any(p.category == "body" for p in self.parts)
            and any(p.category != "body" for p in self.parts),
            "supply a body or proxy and costume",
        )
        check(any(v.role == "fit" for v in self.views), "at least one fit view")
        for f in ("image", "mask"):
            fit = {getattr(v, f).sha256 for v in self.views if v.role != "holdout"}
            check(
                not any(getattr(v, f).sha256 in fit for v in self.views if v.role == "holdout"),
                "holdout reused for tuning",
            )
        parts = {p.id: p for p in self.parts}
        for v in self.views:
            check(
                v.frame in self.poses and set(v.observations) == ids,
                f"{v.id}: declare frame and visibility for every part",
            )
            observed = {i for i, q in v.observations.items() if q.state == "observed"}
            check(
                any(parts[i].category != "body" for i in observed),
                f"{v.id}: missing observed clothing",
            )
            for owner, obs in v.observations.items():
                check(not obs.landmarks or owner in observed, f"{v.id}/{owner}: hidden landmark")
                check(
                    all(t.object in parts[owner].objects for t in obs.landmarks),
                    f"{v.id}/{owner}: landmark owner",
                )
            unique((arc.id for arc in v.shoulder_arcs), "shoulder arc")
            for arc in v.shoulder_arcs:
                check(arc.owner in observed, f"{arc.id}: shoulder owner must be observed")
                body = parts[arc.owner].category == "body"
                check(body == (arc.profile == "exposed"), f"{arc.id}: wrong shoulder owner type")
            unique((s.id for s in v.sections), "section")
            for s in v.sections:
                check(s.owner in observed and set(s.absent) <= ids, f"{s.id}: section owner")
                if s.under:
                    check(
                        s.under in ids and parts[s.under].layer < parts[s.owner].layer,
                        f"{s.id}: section layers",
                    )
                if s.min_thickness_mm:
                    shape = parts[s.owner].construction
                    check(
                        shape and shape.boundaries == 0,
                        f"{s.id}: thickness requires a closed shell",
                    )
            for c in v.crossings:
                check(
                    c.front in observed
                    and c.back in ids
                    and parts[c.front].layer > parts[c.back].layer,
                    f"{v.id}: wrong layer order",
                )
        panels = {p.id: p for p in self.panels}
        expected = set()
        for p in self.panels:
            check(
                p.part in ids
                and parts[p.part].category in ("garment", "footwear", "glove", "strap"),
                f"{p.id}: unknown panel owner",
            )
            expected.update((p.id, i) for i, e in enumerate(p.edges) if e.treatment == "sewn")
        used = set()
        for s in self.seams:
            lengths = []
            for e in (s.a, s.b):
                k = (e.panel, e.edge)
                check(
                    k in expected and k not in used, f"{s.id}: missing, duplicate or non-sewn edge"
                )
                used.add(k)
                p = panels[e.panel]
                check(e.object in parts[p.part].objects, f"{s.id}: wrong seam owner")
                unique(e.vertices, "seam vertex")
                lengths.append(p.length(e.edge))
            check(
                max(lengths) <= min(lengths) * (1 + s.ease) + 1e-6,
                f"{s.id}: incompatible stitch lengths {lengths}",
            )
        check(expected == used, f"unpaired sewn edges: {sorted(expected - used)}")
        return self


def load(path):
    path = Path(path).resolve()
    check(path.stat().st_size <= 8_000_000, "manifest too large")
    pin = sha256(path)
    spec = Brief.model_validate(read_json(path))
    sizes = {}
    for v in spec.views:
        with (
            Image.open(v.image.local(path.parent)) as photo,
            Image.open(v.mask.local(path.parent)) as m,
        ):
            w, h = m.size
            check(
                m.format == "PNG"
                and m.mode == "L"
                and photo.size == m.size
                and min(w, h) >= 16
                and max(w, h) <= 4096
                and m.n_frames == 1,
                f"{v.id}: registered 8-bit ID PNG and same-sized source required",
            )
            sizes[v.id] = [w, h]
            a = np.asarray(m)
            check(
                set(np.unique(a)) <= set([0, 255] + [p.label for p in spec.parts]),
                f"{v.id}: unknown mask owner",
            )
            for p in spec.parts:
                obs = v.observations[p.id]
                check(
                    bool((a == p.label).any()) == (obs.state == "observed"),
                    f"{v.id}/{p.id}: inconsistent mask ownership",
                )
                for t in obs.landmarks:
                    x, y = t.xy
                    check(0 <= x < w and 0 <= y < h, f"{v.id}: landmark outside reference")
            for arc in v.shoulder_arcs:
                label = next(p.label for p in spec.parts if p.id == arc.owner)
                for x, y in arc.xy:
                    check(
                        x < w and arc.band_px <= y < h - arc.band_px,
                        f"{arc.id}: shoulder sampling band outside image",
                    )
                    check(
                        a[y, x] != 255 and (a[y - 3 : y + 4, x] == label).any(),
                        f"{arc.id}: shoulder arc conflicts with reference ownership",
                    )
            for s in v.sections:
                check(
                    s.x < w
                    and s.y < h
                    and a[s.y, s.x] == next(p.label for p in spec.parts if p.id == s.owner),
                    f"{v.id}/{s.id}: section conflicts with mask",
                )
            for c in v.crossings:
                check(
                    c.x < w
                    and c.y < h
                    and a[c.y, c.x] == next(p.label for p in spec.parts if p.id == c.front),
                    f"{v.id}: front mark conflicts with mask",
                )
    check(sha256(path) == pin, "manifest changed while reading")
    return spec, pin, sizes
