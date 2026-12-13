"""Structural QA, locked camera checks and monotone fitting decisions."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

from hamr.movie.project import read_json

from .contours import compare, overlay

Data = dict[str, Any]


def sheet(items: list[tuple[str, Path]], dest: Path, cols: int = 3) -> None:
    """Lay out observed frames without adjusting the registration or color."""
    with Image.open(items[0][1]) as image:
        w, h = image.size
    canvas = Image.new(
        "RGB", ((w + 8) * cols + 8, (h + 31) * math.ceil(len(items) / cols) + 8), (19, 20, 26)
    )
    draw = ImageDraw.Draw(canvas)
    for i, (label, path) in enumerate(items):
        x, y = 8 + i % cols * (w + 8), 8 + i // cols * (h + 31)
        with Image.open(path) as image:
            if image.size != (w, h):
                raise ValueError("Contact sheet contains differently sized views")
            canvas.paste(image, (x, y))
        draw.text((x + 3, y + h + 5), label, fill="#f4dba7")
    with dest.open("xb") as stream:
        canvas.save(stream, format="PNG")


def check_camera(
    actual: Data, eye: list[float], aim: list[float], scale: float, lens: float
) -> None:
    pos = np.asarray(eye, dtype=float)
    axis = aim - pos
    axis /= np.linalg.norm(axis)
    expected = np.cross(axis, [0, 0, 1])
    if np.linalg.norm(expected) < 1e-6:
        expected = np.array([1.0, 0.0, 0.0])
    else:
        expected /= np.linalg.norm(expected)
    frame = np.column_stack((expected, np.cross(expected, axis), -axis, pos))
    if (
        not np.allclose(np.asarray(actual["matrix"])[:3, :], frame, atol=1e-5, rtol=0)
        or abs(actual["scale"] - scale) > 1e-5
        or abs(actual["lens"] - lens) > 1e-5
    ):
        raise ValueError("Camera registration changed")


def masks(root: Path, folder: Path, brief: Data) -> None:
    """Decode actual RGB emission renders to categorical masks and diagnostic overlays."""
    plates = []
    for name, cam in brief["views"].items():
        with Image.open(folder / f"{name}-pass.png") as frame:
            rgb = np.asarray(frame.convert("RGB"))
        labels = np.where(rgb.max(axis=-1) > 127, rgb.argmax(axis=-1) + 1, 0).astype("uint8")
        dest = folder / f"{name}-mask.png"
        with dest.open("xb") as file:
            Image.fromarray(labels).save(file, format="PNG")
        marked = folder / f"{name}-overlay.png"
        overlay(root / "plates" / f"{name}.png", dest, marked)
        plates.append((name.upper() + "   /   " + cam["role"].upper(), marked))
    sheet(plates, folder / "overlays.png")
    sheet(
        [
            (f"{name.upper()}   /   F{data[3]:02d}", folder / f"{name}.png")
            for name, data in brief["beauty"].items()
        ],
        folder / "views.png",
    )


def assess(root: Path, folder: Path, brief: Data) -> Data:
    """Score only as a diagnostic. Every required predicate can veto a take independently."""
    log = read_json(folder / "audit.json")
    limits = brief["limits"]
    gates: dict[str, bool] = {}
    data: Data = {}
    for name, cam in brief["views"].items():
        check_camera(log["views"][name], cam["eye"], cam["aim"], cam["scale"], 50)
        target = root / "plates" / f"{name}.png"
        mask = folder / f"{name}-mask.png"
        result = compare(target, mask)
        data[name] = result
        gates[name + ".outline"] = result["iou"] >= limits["outer_iou"]
        gates[name + ".edge"] = result["chamfer_px"] <= limits["edge_px"]
        if name in ("front", "rear", "left", "right", "top"):
            lid = compare(target, mask, label=2)
            result["lid_iou"] = lid["iou"]
            gates[name + ".lid"] = lid["iou"] >= limits["lid_iou"]
        if name == "front":
            boss = compare(target, mask, label=3)
            result.update(boss_iou=boss["iou"], boss_center_px=boss["centroid_px"])
            gates["front.boss"] = boss["iou"] >= limits["boss_iou"]
            gates["front.center"] = boss["centroid_px"] <= limits["boss_center_px"]
    clipped = {}
    for name, (eye, aim, lens, _) in brief["beauty"].items():
        check_camera(log["beauty"][name], eye, aim, 0, lens)
        with Image.open(folder / f"{name}.png") as pic:
            if pic.size != (brief["render"]["view"],) * 2:
                raise ValueError("Unregistered beauty resolution")
            pixels = np.asarray(pic.convert("RGB"))
        clipped[name] = float((pixels.max(axis=2) >= 254).mean())
        gates[name + ".exposure"] = (
            clipped[name] <= limits["clipped_fraction"] and pixels.std() > 12
        )
    radii = {}
    for part, key in (("Body", "body_radius"), ("Lid", "lid_radius"), ("Boss", "clasp_radius")):
        obj = log["solids"]["Casket." + part]
        radii[key] = obj["width"] / 2
        gates[key] = abs(radii[key] - brief["dimensions"][key]) <= limits["radius_error"]
        gates[part + ".mesh"] = (
            obj["vertices"] > 12
            and obj["faces"] > 12
            and not any(obj[k] for k in ("bad_edges", "flipped", "degenerate"))
        )
    poses = log["poses"]
    if [p["frame"] for p in poses] != list(range(1, 61)):
        raise ValueError("Incomplete motion samples")
    angles = np.asarray([p["angle"] for p in poses])
    steps = np.diff(angles)
    motion = dict(
        joint_drift=max(max(p["drift"], math.dist(p["pivot"], [0, 1, 0.8])) for p in poses),
        min_clearance=min(p["clearance"] for p in poses),
        peak_step_deg=float(steps.max()),
        end_deg=float(angles[-1]),
    )
    gates["motion.rigid"] = motion["joint_drift"] <= limits["joint_drift"]
    gates["motion.clearance"] = motion["min_clearance"] >= limits["clearance"]
    gates["motion.travel"] = bool(
        abs(angles[0]) < 0.001
        and abs(angles[-1] - 96) <= limits["travel_error_deg"]
        and steps.min() >= -1e-4
        and steps.max() <= limits["peak_step_deg"]
    )
    front = data["front"]
    w = brief["weights"]
    loss = sum(
        w[k] * (1 - front[attr])
        for k, attr in (("outer", "iou"), ("lid", "lid_iou"), ("boss", "boss_iou"))
    )
    return dict(
        measurements=data,
        radii=radii,
        clipped=clipped,
        kinematics=motion,
        fit_loss=loss,
        gates={k: bool(v) for k, v in gates.items()},
        failed=[k for k, v in gates.items() if not v],
    )


def next_edit(report: Data, params: Data, brief: Data) -> Data | None:
    """Drive dimensional changes from measured solids. Holdout pixels never enter the solver."""
    updates = {}
    diagnoses = []
    for key, goal in brief["dimensions"].items():
        actual = report["radii"][key]
        if key in report["failed"]:
            updates[key] = round(params[key] * goal / actual, 6)
            diagnoses.append(f"{key} measured {actual:.5f}, specified {goal:.5f}")
    if not updates:
        return None
    return {"params": {**params, **updates}, "diagnosis": diagnoses, "changes": updates}


def progress(previous: Data, now: Data) -> bool:
    """Reject a new veto, including a regressed holdout. Never trade one feature for another."""
    old, new = set(previous["failed"]), set(now["failed"])
    return new < old or (new == old and now["fit_loss"] < previous["fit_loss"] - 1e-5)
