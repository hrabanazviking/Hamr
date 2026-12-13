"""Measurements of explicitly authored, matching face traces in original pixels."""

import math

import numpy as np
from PIL import Image

from hamr.costume.schema import check


def features(t, root):
    raw = {}
    with Image.open(t.image.local(root)) as im:
        w, h = im.size
        check(max(w, h) <= 8192, "trace image too large")
        img = np.asarray(im.convert("RGB"), float) / 255
    for xy in [*t.eyes, *(t.cheek or []), *(t.jaw or []), *(t.alae or []), t.chin, t.mouth, t.nose]:
        check(xy is None or (0 <= xy[0] < w and 0 <= xy[1] < h), "trace outside image")
    left, right = np.asarray(t.eyes)
    eye = (left + right) * 0.5
    u = right - left
    ipd = float(np.linalg.norm(u))
    u /= ipd
    down = np.array([-u[1], u[0]])

    def width(points):
        return float((np.array(points[1]) - points[0]) @ u)

    def valid(name):
        return getattr(t, name) is not None and name not in t.hidden

    def visible(name, i):
        return (
            valid(name)
            and getattr(t, name)[i] is not None
            and ("left_" if i == 0 else "right_") + name not in t.hidden
        )

    def seen(name):
        return visible(name, 0) and visible(name, 1)

    if valid("alae"):
        raw["alar_width_ipd"] = width(t.alae) / ipd
    if t.profile:
        with Image.open(t.profile.local(root)) as profile:
            check(
                all(
                    0 <= x < profile.width and 0 <= y < profile.height
                    for x, y in t.profile_bridge_tip
                ),
                "profile outside image",
            )
        a, b = t.profile_bridge_tip
        raw["profile_projection_ipd"] = abs(b[0] - a[0]) / t.profile_scale_px
    if seen("cheek"):
        raw["cheek_width_ipd"] = width(t.cheek) / ipd
    if seen("jaw"):
        raw["jaw_width_ipd"] = width(t.jaw) / ipd
        if seen("cheek"):
            check(width(t.cheek) > 0, "invalid cheek spacing")
            raw["jaw_to_cheek"] = width(t.jaw) / width(t.cheek)
    if valid("chin"):
        raw["chin_drop_ipd"] = float((t.chin - eye) @ down / ipd)
        if valid("mouth"):
            raw["chin_height_ipd"] = float((np.array(t.chin) - t.mouth) @ down / ipd)
    for i, side in enumerate(("left", "right")):
        if visible("jaw", i) and visible("cheek", i) and valid("chin"):
            a = np.array(t.jaw[i]) - t.cheek[i]
            b = np.array(t.chin) - t.jaw[i]
            check(np.linalg.norm(a) > 1 and np.linalg.norm(b) > 1, "degenerate jaw")
            raw[side + "_slope_deg"] = math.degrees(math.atan2(a @ down, abs(a @ u)))
            raw[side + "_angle_deg"] = math.degrees(
                math.acos(np.clip((-a @ b) / (np.linalg.norm(a) * np.linalg.norm(b)), -1, 1))
            )
    if valid("nose") and ipd >= 16:
        # Sample in eye-aligned coordinates. Compare to the two flanks on the same scanline.
        r = round(0.25 * ipd)
        half = max(2, round(0.12 * ipd))
        dx, dy = np.meshgrid(np.arange(-r, r + 1), np.arange(-half, half + 1))
        coords = np.floor(np.array(t.nose) + dx[..., None] * u + dy[..., None] * down).astype(int)
        xx, yy = coords.transpose(2, 0, 1)
        check(
            xx.min() >= 0 and xx.max() < w and yy.min() >= 0 and yy.max() < h,
            "nose window outside image",
        )
        area = img[yy, xx]
        stripe = max(1, round(0.05 * ipd))
        baseline = np.median(
            np.concatenate((area[:, :stripe], area[:, -stripe:]), 1), axis=1, keepdims=True
        )
        d = area[:, stripe:-stripe] - baseline
        contrast = np.max(abs(d), axis=2)
        raw["nose_mark_width_ipd"] = float(
            np.count_nonzero((contrast > 0.055).mean(axis=0) > 0.15) / ipd
        )
        # Sparse tip or nostril strokes can be far apart even when little ink is present.
        # Require at least two rows at render resolution to reject isolated bright pixels.
        occupied = np.flatnonzero(
            (contrast > 0.055).sum(axis=0) >= max(2, math.ceil(0.06 * contrast.shape[0]))
        )
        raw["nose_span_ipd"] = (
            float((occupied[-1] - occupied[0] + 1) / ipd) if occupied.size else 0.0
        )
        raw["nose_tone"] = float(np.sqrt(np.mean(contrast**2)))
        luma = d @ np.array([0.2126, 0.7152, 0.0722])
        raw["nose_shadow"] = float(max(0, -np.percentile(luma, 5)))
        raw["nose_light"] = float(max(0, np.percentile(luma, 95)))
    return raw, ipd


def compare(doc, root):
    ref, test = doc.reference, doc.candidate
    x, p = features(ref, root)
    y, q = features(test, root)
    why = []
    if ref.expression != test.expression:
        why.append("expression")
    for attr in ("pitch_deg", "yaw_deg"):
        a, b = getattr(ref, attr), getattr(test, attr)
        if a is None or b is None or abs(a - b) > 2 or max(abs(a), abs(b)) > 5:
            why.append(attr)
    projected = {ref.projection, test.projection}
    if "unknown" in projected or {"ortho", "perspective"} <= projected:
        why.append("projection")
    if "perspective" in projected and (
        not ref.lens_mm
        or not test.lens_mm
        or min(ref.lens_mm, test.lens_mm) <= 0
        or abs(ref.lens_mm / test.lens_mm - 1) > 0.05
    ):
        why.append("lens")
    rows = {}
    uncertainty = math.hypot(ref.uncertainty_px / p, test.uncertainty_px / q)
    for key in (
        "alar_width_ipd",
        "nose_mark_width_ipd",
        "nose_span_ipd",
        "nose_shadow",
        "nose_light",
        "nose_tone",
        "profile_projection_ipd",
        "cheek_width_ipd",
        "jaw_width_ipd",
        "jaw_to_cheek",
        "chin_drop_ipd",
        "chin_height_ipd",
        "left_slope_deg",
        "right_slope_deg",
        "left_angle_deg",
        "right_angle_deg",
    ):
        tol = max(doc.ratio_tolerance, uncertainty * 1.5)
        if key.endswith("_deg"):
            tol = max(doc.angle_tolerance_deg, math.degrees(2 * uncertainty))
        if key in ["nose_shadow", "nose_light", "nose_tone"]:
            tol = doc.tone_tolerance
        row = rows[key] = dict(
            reference=x.get(key), candidate=y.get(key), tolerance=tol, status="unassessed"
        )
        if key in x and key in y and not why:
            delta = y[key] - x[key]
            row.update(delta=delta, status="repair" if abs(delta) > tol + 1.0e-10 else "consistent")
    return dict(
        measurements=rows,
        ipd_px=[p, q],
        unmatched=why,
        estimated="estimated" in projected,
        repair=[k for k, v in rows.items() if v["status"] == "repair"],
        unassessed=[k for k, v in rows.items() if v["status"] == "unassessed"],
        release=False,
    )
