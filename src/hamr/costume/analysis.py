"""Diagnose each part independently. Each failed check remains a veto."""

import math
from typing import Literal

import numpy as np
from PIL import Image
from pydantic import Field

from hamr.movie.project import Record, Sha, read_json
from hamr.production.contours import compare, overlay

from .route import SUBTYPES
from .schema import Label, Note, check
from .shoulder import ArcResult, measure_arc


class Issue(Record):
    part: str
    at: str
    gate: str
    detail: str
    route: str
    action: str


class Observed(Record):
    state: Literal["observed"]
    size_px: list[int]
    dimension: float
    edge: float
    iou: float
    chamfer_px: float
    centroid_px: float
    landmarks: dict[str, float | None]


class Unmeasured(Record):
    state: Literal["inferred", "hidden"]
    visible_px: int


class Order(Record):
    front: str
    back: str
    passed: bool
    depths_m: list[float | None]


class SectionResult(Record):
    front: str | None
    intruders: list[str]
    relief_mm: float | None
    thickness_mm: float | None
    passed: bool


class Scores(Record):
    role: Literal["fit", "holdout", "diagnostic"]
    parts: dict[str, Observed | Unmeasured]
    ignored: int
    order: list[Order]
    sections: dict[str, SectionResult]
    shoulder_arcs: dict[str, ArcResult] = Field(default_factory=dict)
    iou: float


class Result(Record):
    version: Literal["astrally.costume-report/1"] = "astrally.costume-report/1"
    manifest: Sha
    scene: Sha
    stage: Literal["fit", "audit"]
    technical: bool
    matched: bool
    status: Literal["repair", "fit_only", "limited", "awaiting_independent_review"]
    limits: list[str]
    issues: list[Issue]
    views: dict[str, Scores]


class Decision(Record):
    result: Literal["accept", "revise"]
    observation: Note


class Review(Record):
    reviewer: Label
    evidence: Sha
    views: list[str]
    frames: list[int]
    parts: dict[str, Decision]
    art: Decision
    motion: Decision


def judge(path, spec, token, report):
    review = Review.model_validate(read_json(path))
    check(review.evidence == token, "stale assessment")
    check(
        review.reviewer.casefold() != spec.producer.casefold()
        and "astra" not in review.reviewer.casefold(),
        "independent reviewer required",
    )
    check(
        sorted(review.views) == sorted(v.id for v in spec.views)
        and review.frames == spec.poses
        and set(review.parts) == {p.id for p in spec.parts},
        "review all parts, views and poses",
    )
    ok = all(a.result == "accept" for a in [review.art, review.motion, *review.parts.values()])
    return dict(
        reviewer=review.reviewer,
        decision="accept" if ok else "revise",
        release=ok and report.status == "awaiting_independent_review",
        review=review.model_dump(),
    )


FIX = {
    "shoulder_visibility": (
        "structure",
        "Check the visible owner, sleeve occlusion and sampling band.",
    ),
    "shoulder_outline": (
        "structure",
        "Compare each side with and without the sleeve. Refit the affected section.",
    ),
    "shoulder_bend": (
        "structure",
        "Check the joint transition, normals and shell edges against the intended profile.",
    ),
    "construction": (
        "structure",
        "Inspect connected shells, boundary loops and through-holes in clay.",
    ),
    "opening": ("structure", "Cut the opening and separate bridged pieces at this section."),
    "relief": ("structure", "Check the underlying layer and restore the measured depth step."),
    "thickness": ("structure", "Add actual shell thickness and inspect the section in profile."),
    "camera": ("reference", "Restore the locked camera transform, lens and horizontal sensor fit."),
    "count": ("repeats", "Restore the exact named objects and visibility at this frame."),
    "ownership": ("reference", "Correct the object's astrally_id and compare its registered mask."),
    "unowned": (
        "reference",
        "Declare or isolate unexpected geometry and realize counted instances.",
    ),
    "seam": (
        "panels",
        "Match the two boundary chains in opposite sewing directions and adjust the stitch line.",
    ),
    "skin_collision": (
        "layers",
        "Refit against the body proxy and inspect the nearest triangle pair in this pose.",
    ),
    "layer_collision": (
        "layers",
        "Adjust the separation or bevel of these two pieces at the cited frame.",
    ),
    "order": ("layers", "Restore the measured front-to-back crossing along this camera ray."),
    "material": (
        "surface",
        "Restore the named finish or split the material region into a separate part.",
    ),
    "uv": ("surface", "Unwrap and verify both UV axes against the declared scale."),
    "stretch": ("folds", "Redistribute support loops or weights in the stress region."),
    "whole": (
        "reference",
        "Check the camera and remaining silhouette discrepancies at native size.",
    ),
}
for k in ["attachment", "rigid", "fixed", "motion", "collapsed", "topology"]:
    FIX[k] = (
        "motion",
        "Inspect socket orientation, skin weights and evaluated topology in this pose.",
    )


def extent(mask):
    y, x = np.nonzero(mask)
    return np.array([int(np.ptp(x)) + 1, int(np.ptp(y)) + 1]) if len(x) else np.zeros(2, dtype=int)


def inspect(spec, source, job, target):
    req = read_json(job / "request.json")
    raw = read_json(job / "samples.json")
    check([q["frame"] for q in raw["poses"]] == spec.poses, "missing samples")
    issues = []
    limits = []
    parts = {p.id: p for p in spec.parts}

    def fail(part, gate, at, detail):
        skill = SUBTYPES[parts[part].category][0] if part in parts else "reference"
        route, action = FIX.get(
            gate,
            (skill, "Compare the local overlay and refit this piece without moving the camera."),
        )
        if at in holdouts:
            action = (
                "Withheld veto. Diagnose from fit sources. "
                "Reserve an independent view for the next trial."
            )
        issues.append(
            Issue(part=part, at=str(at), gate=gate, detail=detail, route=route, action=action)
        )

    holdouts = {v.id for v in spec.views if v.role == "holdout"}
    if not holdouts:
        limits.append("No independent holdout supplied")
    for e in raw["issues"]:
        fail(**e)
    technical = not issues
    results = {}
    active = [v for v in spec.views if req["stage"] == "audit" or v.role != "holdout"]
    check(set(raw["views"]) == {v.id for v in active}, "view inventory")
    for p in spec.parts:
        observations = [v.observations[p.id] for v in active if v.role != "diagnostic"]
        if not any(a.state == "observed" for a in observations):
            limits.append(p.id + ": inferred or hidden throughout")
        elif p.category != "body" and not any(a.landmarks for a in observations):
            limits.append(p.id + ": no measured landmarks")
    for v in active:
        k = v.id
        data = raw["views"][k]
        a = np.array(Image.open(v.mask.local(source)))
        ref = Image.open(v.image.local(source)).convert("RGB")
        beauty = Image.open(job / (k + "-beauty.png")).convert("RGB")
        b = np.asarray(Image.open(job / (k + "-ids.png")).convert("RGB"))
        check(
            beauty.size == ref.size
            and b.shape == (*a.shape, 3)
            and np.array_equal(b[:, :, 0], b[:, :, 1])
            and np.array_equal(b[:, :, 0], b[:, :, 2]),
            "invalid ID pass",
        )
        b = b[:, :, 0].copy()
        check(
            set(np.unique(b)) <= set([0] + [p.label for p in spec.parts]),
            f"{k}: unknown ID in capture",
        )
        unknown = a == 255
        a[unknown] = 0
        b[unknown] = 0
        aa = target / (k + "-target.png")
        bb = target / (k + "-measured.png")
        diag = target / (k + "-diff.png")
        Image.fromarray(a).save(aa)
        Image.fromarray(b).save(bb)
        overlay(aa, bb, diag)
        rec = results[k] = dict(
            role=v.role, parts={}, ignored=int(unknown.sum()), order=[], sections={}
        )
        if any(p.construction for p in spec.parts) or v.sections or v.shoulder_arcs:
            with Image.open(job / (k + "-clay.png")) as clay:
                check(clay.size == ref.size, "missing or mismatched clay pass")
                clay.verify()
        check(set(data["sections"]) == {s.id for s in v.sections}, "section inventory")
        for s in v.sections:
            rays = data["sections"][s.id]
            actual_front = min(rays, key=lambda x, rays=rays: rays[x]["depth_m"], default=None)
            intruders = sorted(set(s.absent) & set(rays))
            thickness = rays.get(s.owner, {}).get("thickness_mm")
            relief = None
            before = len(issues)
            if intruders or actual_front != s.owner or b[s.y, s.x] != parts[s.owner].label:
                fail(
                    s.owner, "opening", k, f"{s.id}: visible {actual_front}, forbidden {intruders}"
                )
            if s.under:
                if s.owner in rays and s.under in rays:
                    relief = 1000 * (rays[s.under]["depth_m"] - rays[s.owner]["depth_m"])
                if relief is None or relief <= 0 or relief + 1e-4 < (s.min_relief_mm or 0):
                    fail(s.owner, "relief", k, f"{s.id}: {s.under} depth step {relief} mm")
            if s.min_thickness_mm and (thickness is None or thickness + 1e-4 < s.min_thickness_mm):
                fail(s.owner, "thickness", k, f"{s.id}: path through first shell {thickness} mm")
            rec["sections"][s.id] = dict(
                front=actual_front,
                intruders=intruders,
                thickness_mm=thickness,
                relief_mm=relief,
                passed=before == len(issues),
            )
        rec["shoulder_arcs"] = {}
        for arc in v.shoulder_arcs:
            result = measure_arc(arc, b, parts[arc.owner].label)
            rec["shoulder_arcs"][arc.id] = result
            if result.max_error_px is None:
                fail(arc.owner, "shoulder_visibility", k, f"{arc.id}: missing or clipped contour")
                continue
            if result.max_error_px > arc.tolerance_px:
                fail(
                    arc.owner,
                    "shoulder_outline",
                    k,
                    f"{arc.id}: maximum {result.max_error_px} px, rise {result.peak_rise_px} px",
                )
            if result.bend_error_px > arc.bend_tolerance_px:
                fail(
                    arc.owner,
                    "shoulder_bend",
                    k,
                    f"{arc.id}: chord residual {result.bend_error_px} px",
                )
        garment = [p.label for p in spec.parts if p.category != "body"]
        m, n = np.isin(a, garment), np.isin(b, garment)
        rec["iou"] = float((m & n).sum() / (m | n).sum())
        if rec["iou"] < spec.overall_iou:
            fail("scene", "whole", k, f"IoU {rec['iou']:.4f}")
        for p in spec.parts:
            pid = p.id
            obs = v.observations[pid]
            region = a == p.label
            measured = b == p.label
            if obs.state != "observed":
                rec["parts"][pid] = dict(state=obs.state, visible_px=int(measured.sum()))
                if obs.state == "hidden" and measured.any():
                    fail(pid, "visibility", k, "unexpected visible pixels")
                continue
            stats = compare(aa, bb, label=p.label)
            size = extent(region)
            denom = int(size.max())
            stats["size_px"] = size.tolist()
            stats["dimension"] = float(np.max(abs(extent(measured) / size - 1)))
            stats["edge"] = stats["chamfer_px"] / denom
            expected = obs.landmarks
            actual = data["marks"][pid]
            distances = {
                f"{i}-{pnt.feature}": float(math.dist(pt, pnt.xy) / denom)
                if pt is not None
                else None
                for i, (pnt, pt) in enumerate(zip(expected, actual, strict=True))
            }
            stats["landmarks"] = distances
            if any(d is None or d > p.max_landmark for d in distances.values()):
                fail(pid, "landmark", k, str(distances)[:600])
            for label, ok in [
                ("mask", stats["iou"] >= p.min_iou),
                ("dimension", stats["dimension"] <= p.max_dimension),
                ("edge", stats["edge"] <= p.max_edge),
            ]:
                if not ok:
                    fail(pid, label, k, str(stats["iou" if label == "mask" else label]))
            rec["parts"][pid] = dict(state=obs.state, **stats)
            y, x = np.nonzero(region | measured)
            box = (
                max(0, int(x.min()) - 6),
                max(0, int(y.min()) - 6),
                min(a.shape[1], int(x.max()) + 7),
                min(a.shape[0], int(y.max()) + 7),
            )
            w, h = box[2] - box[0], box[3] - box[1]
            strip = Image.new("RGB", (3 * w, h))
            for index, im in enumerate([ref, beauty, Image.open(diag)]):
                strip.paste(im.crop(box), (index * w, 0))
            strip.save(target / f"{k}.{pid}.png")
        for probe, (first, last) in zip(v.crossings, data["depths"], strict=True):
            ok = (
                first is not None
                and last is not None
                and first + 1e-6 < last
                and int(b[probe.y, probe.x]) == parts[probe.front].label
            )
            rec["order"].append(
                dict(front=probe.front, back=probe.back, passed=ok, depths_m=[first, last])
            )
            if not ok:
                fail(
                    probe.front,
                    "order",
                    k,
                    f"{probe.back} at {probe.x},{probe.y}: {first} vs {last}",
                )
    matched = not any(
        i.gate
        in (
            "mask",
            "opening",
            "shoulder_outline",
            "shoulder_visibility",
            "shoulder_bend",
            "thickness",
            "relief",
            "construction",
            "visibility",
            "landmark",
            "whole",
            "order",
            "camera",
            "dimension",
            "edge",
            "side",
            "ownership",
            "count",
        )
        for i in issues
    )
    status = (
        "repair"
        if issues
        else "fit_only"
        if req["stage"] == "fit"
        else "limited"
        if limits
        else "awaiting_independent_review"
    )
    return Result(
        manifest=req["manifest"],
        scene=req["scene"],
        stage=req["stage"],
        technical=technical,
        matched=matched,
        status=status,
        limits=limits,
        issues=issues,
        views=results,
    )
