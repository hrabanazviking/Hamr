"""Reusable proportions and clothing for the general portrait family."""

import numpy as np

from hamr.export.variants import linear_rgb

# Width, aperture, outside corner in degrees, upper-lid exponent.
EYES = {
    "round": (0.91, 1.45, 0, 0.60),
    "almond": (1, 1, 1.5, 0.78),
    "cat-tilt": (0.98, 1.12, 6, 0.70),
    "narrow": (1.02, 0.80, 2, 0.82),
    "droopy": (0.97, 1.16, -5, 0.73),
}
# Local jaw width and chin lift. Head pivot and scalp are invariant.
JAWS = {
    "V-shape": (1, 0),
    "round": (1.12, 0.42),
    "square": (1.23, 0.13),
    "heart": (0.94, 0.31),
    "oval": (1.04, -0.28),
}


def configure(surface, spec):
    d = spec["portrait"]
    p = d["proportions"]
    e = spec["face"]["eyes"]
    w, h, angle, exp = EYES[e["shape"]]
    surface.eye_size *= w * p["eye_width"]
    surface.features = d
    surface.plan = (
        2.11 * p["eye_spacing"],
        h * p["eye_height"],
        np.tan(np.deg2rad(angle + p["canthus_deg"])) * 1.36 * surface.eye_size,
        exp,
    )
    if surface.groom:
        surface.groom.lash_style = d["lashes"]


def aperture(m, side):
    fit = m.features.get("eye_fit", {}).get(side)
    width = 1.36 * m.eye_size
    tilt = m.plan[2]
    if fit:
        tilt = width * fit["width"] * np.tan(np.arctan(tilt / width) + np.deg2rad(fit["tilt_deg"]))
        width *= fit["width"]
    return fit, width, tilt


def lift(fit, t):
    return np.clip(t, -1, 1) ** 2 * np.where(
        t < 0, fit.get("inner_lift", 0), fit.get("outer_lift", 0)
    )


def lids(m, t, side=None):
    _, height, tilt, exponent = m.plan
    dome = np.maximum(0, 1 - t * t) ** exponent
    fit, _, tilt = aperture(m, side)
    if fit and fit.get("template"):
        from hamr.eyes.retarget import bounds

        return bounds(fit, m.plan, tilt, t)
    seam = 92 + tilt * t
    if fit:
        seam = seam + lift(fit, t)
        # Smoothly interpolated gains keep the two lids ordered all the way to the canthi.
        u = np.clip(2 * (t + 1), 0, 4)
        i = np.minimum(u.astype(int), 3)
        f = (u - i) ** 2 * (3 - 2 * (u - i))

        def gain(key):
            y = np.asarray(fit[key])
            return y[i] + (y[i + 1] - y[i]) * f

        return (
            seam + 0.424 * height * dome * gain("upper"),
            seam - (0.312 + 0.074 * t) * height * dome * gain("lower"),
        )
    return seam + 0.424 * height * dome, seam - (0.312 + 0.074 * t) * height * dome


def cosmetics(m, x, z):
    """Pigment follows this actor's lid curve. Liners have a separate material."""
    opt = m.features["makeup"]
    t = (abs(x) - m.plan[0]) / (1.36 * m.eye_size)
    upper, lower = lids(m, t)
    for side in m.features.get("eye_fit", {}):
        mask = x >= 0 if side == "left" else x < 0
        u = (abs(x) - m.plan[0]) / aperture(m, side)[1]
        a, b = lids(m, u, side)
        t, upper, lower = np.where(mask, u, t), np.where(mask, a, upper), np.where(mask, b, lower)
    falloff = np.exp(-((t / 1.02) ** 4))
    veil = falloff * (
        np.exp(-(((z - upper - 0.19) / 0.45) ** 2))
        + 0.45 * np.exp(-(((z - lower + 0.10) / 0.21) ** 2))
    )
    pigment = np.asarray(linear_rgb(opt["shadow_hex"]))
    tint = 1 - veil[..., None] * opt["shadow"] * (1 - pigment)
    warmth = np.exp(-(((abs(x) - 2.63) / 1.42) ** 2) - ((z - 90.55) / 0.58) ** 2)
    tint -= warmth[..., None] * ([0, 0.36, 0.28] if m.rose else [0, 0.12, 0.09])
    return np.clip(tint, 0.025, 1)


def sculpt(m, start, jaw):
    """Apply one continuous warp to skin, mouth, all morph targets and groom roots."""
    p = m.features["proportions"]
    width, lift = JAWS[jaw]

    def warp(a):
        x, y, z = np.moveaxis(a, -1, 0)
        weight = np.clip((90.65 - z) / 4.65, 0, 1)
        cheek = np.exp(-(((z - 90.15) / 1.4) ** 2)) * np.clip((91.6 - z) / 1.2, 0, 1)
        shape = weight * (2 - weight)
        x *= (
            1
            + (width - 1) * shape
            + (p["chin_width"] - 1) * weight**1.6
            + cheek * (p["cheek_width"] - 1)
        )
        z += (p["chin_raise"] + lift) * weight

    # The groom's skin and eyebrow grids are views on these same arrays.
    for a in m.points[start:]:
        warp(a)
    for changes in m.morphs.values():
        for _, target in changes:
            warp(target)


def clothes(m, high):
    """Simple raised collar or round-neck top and trousers. No character insignia."""
    m.loft(
        "Outfit",
        [
            (49, 8.9, 5.7, 0, 0),
            (61, 7.1, 5.3, 0, 0),
            (73, 9.1, 6, 0, -0.8),
            (78, 10.6, 4.6, 0, 0),
            (80.7, 9.2, 3.5, 0, 0),
            (82.4, 2.7, 2.8, 0, 0.1),
        ],
        bone="chest",
        n=36,
    )
    if high:
        m.loft(
            "Scarf",
            [
                (79.68, 5.27, 3.28, 0, 0),
                (80.98, 5.86, 3.79, 0, 0),
                (82.5, 3.05, 3.12, 0, 0),
                (85.6, 2.56, 2.54, 0, 0.16),
            ],
            bone="upperChest",
        )
        m.loft(
            "Trim", [(85.42, 2.63, 2.6, 0, 0.16), (85.61, 2.62, 2.6, 0, 0.16)], bone="upperChest"
        )
        for s in (-1, 1):
            for material, w, offset in [("Scarf", 1.35, 0), ("Trim", 0.09, -0.46)]:
                m.lock(
                    material,
                    [
                        (s * x, y + offset, z, r * w)
                        for x, y, z, r in [
                            (1.9, -2.24, 84.1, 0.52),
                            (3.6, -3.52, 79, 0.85),
                            (3, -5.56, 75, 1.1),
                            (1.2, -6.95, 72, 0.89),
                            (0, -6.3, 69, 0.01),
                        ]
                    ],
                    bone="chest",
                    depth=0.38,
                )
    else:
        m.loft(
            "Scarf",
            [(81.25, 6.21, 3.15, 0, 0), (81.6, 6.5, 3.48, 0, 0), (83.25, 2.8, 2.85, 0, 0)],
            bone="upperChest",
        )
    for side, s in (("left", 1), ("right", -1)):
        for bone, mat, rows in [
            ("UpperLeg", "Ink", [(25, 2.44), (36, 3.2), (51, 4.1)]),
            ("LowerLeg", "Ink", [(2, 1.73), (14, 2.32), (26, 2.48)]),
        ]:
            m.loft(mat, [(z, r, r, 4 * s, 0) for z, r in rows], bone=side + bone, n=16)
        m.loft(
            "Ink",
            [(0, 2, 4.95, 4 * s, -3), (2, 2.1, 5, 4 * s, -3), (4, 1.94, 2.31, 4 * s, 0)],
            bone=side + "Foot",
        )
        for bone, mat, coords in [
            (
                "UpperArm",
                "Outfit",
                [(6.65, 0.012), (7.2, 1.89), (8.41, 2.8), (10, 3.05), (15, 2.55), (25.8, 1.82)],
            ),
            ("LowerArm", "Outfit", [(24.5, 1.86), (30, 1.98), (40.5, 1.42)]),
            ("LowerArm", "Scarf", [(37, 1.73), (40.6, 1.56)]),
            ("LowerArm", "Trim", [(40, 1.62), (40.3, 1.62)]),
            ("Hand", "Skin", [(39.7, 1.08), (43, 1.58), (47.5, 0.12)]),
        ]:
            m.lock(
                mat,
                [(s * d, 0, 78.8, r) for d, r in coords],
                depth=1,
                steps=9,
                sides=16,
                bone=side + bone,
            )


def weight_neck(obj, indices, heights, amount):
    """Blend the neck into the moving jaw. Keep the base fixed inside the collar."""
    head, neck = (obj.vertex_groups[k] for k in ("head", "neck"))
    for index in indices:
        t = float(np.clip((heights[index] - 85.0) / 4.0, 0.0, 1.0))
        if t:
            weight = amount * t * t * (3.0 - 2.0 * t)
            neck.add([index], 1.0 - weight, "REPLACE")
            head.add([index], weight, "REPLACE")
