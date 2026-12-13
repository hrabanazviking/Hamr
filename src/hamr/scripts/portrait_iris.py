"""Fit and clip layered pigment, a faceted pupil and corneal glints to one lid aperture."""

import numpy as np


def iris(patch, t, upper, lower, side_sign, gain, fit):
    # Nasal to temporal in lid space. Reflections instead use shared screen-right X.
    rx, rz = 0.477 * gain * fit["iris_width"], 0.608 * gain * fit["iris_height"]
    x, z0 = fit["iris_x"], 92 + fit["iris_z"]

    def bounds(tx):
        return np.interp(tx, t, lower), np.interp(tx, t, upper)

    def layer(mat, xx, zz, depth, paint=1.0):
        tx = np.clip(x + rx * xx, t[0], t[-1])
        patch(mat, tx, np.clip(z0 + rz * zz, *bounds(tx)), depth, paint)

    u = np.linspace(-0.999, 0.999, 57)
    tx = np.clip(x + rx * u, t[0], t[-1])
    arc = np.sqrt(1 - u**2)
    lo, hi = bounds(tx)
    bot = np.clip(z0 - rz * arc, lo, hi)
    top = np.clip(z0 + rz * arc, lo, hi)
    z = bot + np.linspace(0, 1, 23)[:, None] * (top - bot)
    v = (z - z0) / rz
    r = np.hypot(u, v)
    angle = np.arctan2(v, u)

    # A broad lower pool broken into facets, bounded by a dark limbus. The upper
    # shadow follows the lid, not the top of the underlying ellipse.
    def ease(a):
        k = np.clip(a, 0, 1)
        return k * k * (3 - 2 * k)

    facet = 0.91 + 0.12 * np.cos(8 * angle + 1.2 * r) + 0.06 * np.sin(17 * angle)
    pool = ease((0.08 - v + 0.065 * np.cos(7 * angle)) / 0.48)
    facet *= 0.5 + 0.5 * ease((r - 0.31) / 0.14)
    wash = fit["wash"]
    dye = np.array([0.12, 0.081, 0.17]) + (0.34 * ease(0.68 - v) + pool * facet * wash)[
        ..., None
    ] * [0.96, 0.91, 0.88]
    crescent = np.exp(-(((r - 0.67) / 0.18) ** 2)) * ease((-v - 0.12) / 0.37)
    dye += (wash * crescent)[..., None] * [0.17, 0.82, 0.46]
    shade = ease((hi - z) / (0.51 * rz))
    dye *= (0.4 + 0.6 * shade)[..., None]
    edge = ease((r - 1 + fit["rim"]) / 0.062)[..., None]
    dye += edge * ([0.035, 0.025, 0.065] - dye)
    facets = fit["facets"]
    if facets:
        # Vary the lit edge by sector without painting a second floating decal.
        sector = 5 * angle + 0.3
        cut = ease((-0.06 - v + 0.082 * np.sin(sector) + 0.059 * np.cos(2 * sector)) / 0.125)
        valleys = 1 - 0.4 * ease((np.cos(2 * sector) - 0.64) / 0.34)
        pool = wash * cut * valleys * (0.31 + 0.56 * ease((r - 0.37) / 0.28))
        panel = np.array([0.052, 0.032, 0.082]) + (0.14 * shade)[..., None] * [0.96, 0.62, 0.86]
        panel += pool[..., None] * [0.9, 1.05, 1.02]
        panel += (wash * crescent * cut)[..., None] * [0.31, 0.86, 0.38]
        panel += edge * ([0.025, 0.018, 0.044] - panel)
        dye += facets * (panel - dye)
    if fit.get("panels"):
        from hamr.scripts.portrait_layers import inlays

        # Dark value under the cut planes, with a narrow violet limbus.
        dye *= [0.57, 0.5, 0.57]
        inlays(patch, fit, side_sign, rx, rz, x, z0, t, lower, upper)
    patch("Iris", tx, z, 0.066, dye)

    p = np.linspace(-0.999, 0.999, 17)
    width, height = fit["pupil_width"], fit["pupil_height"]
    profile = 1.0 - 0.32 * abs(p) - 0.67 * np.maximum(0, (abs(p) - 0.72) / 0.28)
    shape = np.linspace(-1, 1, 7)[:, None] * profile
    if fit.get("pupil_slant"):
        # Shear in screen-right coordinates. Keep the tapered sides of the jewel.
        shape = shape + fit["pupil_slant"] * p * side_sign
    layer("Pupil", width * p, 0.08 + height * shape, 0.096 if fit.get("panels") else 0.092)
    layer(
        "Iris",
        0.74 * width * p,
        0.066 + 0.77 * height * shape,
        0.107,
        (0.24 - 0.105 * shape)[..., None] * (1 - 0.47 * facets) * [0.91, 0.76, 0.81],
    )
    p = np.linspace(-0.999, 0.999, 13)
    disk = np.linspace(-1, 1, 5)[:, None] * np.sqrt(1 - p * p)
    for dx, dz, w, h in fit["glints"]:
        layer("Glint", side_sign * dx + p * w, dz + h * disk, 0.14)
