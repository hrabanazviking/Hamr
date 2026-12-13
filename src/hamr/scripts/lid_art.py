"""Portrait eye accents in lid coordinates. No world-space or projected artwork."""

import numpy as np


def rouge(x, z, size, tint):
    """Wrap upper and lower shadows around the same almond used for the liner."""
    r = abs(x)
    t = (r - 2.11) / (1.36 * size)
    h = np.maximum(0, 1 - t * t) ** 0.78
    upper = 92 + 0.086 * t + 0.424 * h
    lower = 92 + 0.086 * t - (0.312 + 0.074 * t) * h

    def veil(cx, rx, axis, rz):
        return np.exp(-(((t - cx) / rx) ** 2) - ((z - axis) / rz) ** 2)[..., None]

    shade = veil(0.08, 1.03, upper + 0.19, 0.45)
    tail = veil(0.95, 0.39, upper + 0.01, 0.4)
    waterline = veil(0.18, 0.88, lower - 0.10, 0.175)
    cheek = veil(0.29, 1.1, 90.69 + 0.24 * t, 0.70)
    glow = veil(-0.14, 0.54, lower - 0.36, 0.15)
    flush = veil(-1.54, 0.26, 89.95, 0.23)
    sweep = veil(0.48, 0.78, upper + 0.11 + 0.14 * (t + 0.5), 0.18)
    # Warm red in the upper socket. Preserve a light break across the lower lid.
    return np.clip(
        tint
        * (
            1
            - shade * [0.078, 0.22, 0.21]
            - sweep * [0.07, 0.23, 0.21]
            - tail * [0.19, 0.30, 0.21]
            - waterline * [0.093, 0.32, 0.26]
            - cheek * [0.00, 0.24, 0.24]
            - flush * [0, 0.20, 0.10]
        )
        * [1.15, 0.98, 0.89]
        + glow * [0.13, 0.065, 0.052],
        0.018,
        1.2,
    )


def crease(t, upper, lower, patch):
    """Taper the folded line at both ends and break the tear-line reflection."""
    v = np.array([[0.0], [1.0]])
    arch = np.maximum(1 - t * t, 0)
    z = upper + 0.154 + 0.29 * arch + 0.064 * t
    tone = (1.48 - 0.86 * np.maximum(t, 0))[:, None]
    patch("Rouge", t, z + v * (0.002 + 0.053 * arch**0.8), 0.059, tone * [0.87, 1.31, 1.05])
    for start, end, shift, width, mat in (
        (-0.81, 0.37, 0.092, 0.061, "Pearl"),
        (0.43, 0.84, 0.079, 0.037, "Pearl"),
        (0.22, 0.86, 0.21, 0.019, "Rouge"),
    ):
        u = np.linspace(0, 1, 19)
        q = start + (end - start) * u
        along = np.sin(np.pi * u)
        base = np.interp(q, t, lower) - shift * (0.32 + 0.68 * along)
        tint = [1.0, 0.98, 0.99] if mat == "Pearl" else [1.69, 3.4, 2.85]
        patch(mat, q, base + v * (0.001 + width * along), 0.061, tint)
    # One short dewdrop at the inner corner, shaped in lid coordinates.
    u = np.linspace(-0.99, 0.99, 11)
    q = -0.875 + 0.069 * u
    patch(
        "Glint", q, np.interp(q, t, lower) - 0.035 + (v - 0.5) * 0.062 * np.sqrt(1 - u * u), 0.095
    )
    q = np.linspace(-0.79, 0.35, 17)
    patch(
        "Pearl",
        q,
        np.interp(q, t, z) - 0.094 + v * 0.044 * np.sin(np.linspace(0, np.pi, 17)),
        0.071,
    )


def fans(m, side, s, t, lid, *, lower):
    """Build distinct wedges and fine companions on the two posed liner surfaces."""
    from hamr.scripts.portrait import tube

    # Root T, length, root radius, swept reach and uplift. Outer bristles
    # have stronger lateral reach and a negative-space notch between groups.
    strokes = (
        [
            (0.26, 0.113, 0.018, 0.63, 0.96),
            (0.54, 0.18, 0.026, 0.54, 0.82),
            (0.67, 0.123, 0.014, 0.82, 0.83),
            (0.79, 0.214, 0.029, 0.78, 0.85),
            (0.86, 0.132, 0.013, 0.96, 0.85),
            (0.95, 0.17, 0.028, 0.97, 0.61),
        ]
        if lower
        else [
            (-0.34, 0.163, 0.028, 0.20, 1.0),
            (-0.12, 0.21, 0.038, 0.24, 1.0),
            (0.10, 0.28, 0.053, 0.30, 0.96),
            (0.14, 0.199, 0.024, 0.52, 1.0),
            (0.34, 0.425, 0.091, 0.56, 0.97),
            (0.397, 0.274, 0.038, 0.74, 0.98),
            (0.56, 0.585, 0.127, 0.69, 0.94),
            (0.61, 0.479, 0.048, 0.88, 0.93),
            (0.70, 0.34, 0.035, 1.09, 0.76),
            (0.78, 0.62, 0.139, 0.95, 0.81),
            (0.829, 0.466, 0.053, 1.10, 0.72),
            (0.916, 0.533, 0.119, 1.18, 0.55),
            (0.955, 0.38, 0.036, 1.16, 0.42),
        ]
    )
    manual = (
        not lower and m.features and m.features.get("eye_fit", {}).get(side, {}).get("clusters")
    )
    roots, length, width, fan, lift = np.array(manual or strokes, dtype=float).T[..., None]
    power = 1.1
    if m.features:
        params = m.features["lashes"]
        # Authored clusters have fixed anchors. Density still affects fine fibres.
        count = (
            len(roots)
            if manual
            else max(2, round(len(roots) * params["density"] * (1 if m.fans else 0.72)))
        )
        t0 = np.arange(len(roots))
        t1 = np.linspace(0, len(roots) - 1, count)
        roots, length, width, fan, lift = [
            np.interp(t1, t0, item[:, 0])[:, None] for item in (roots, length, width, fan, lift)
        ]
        length *= params["length"]
        width *= 1 if m.fans else 0.65
        fan *= params["direction"]
        power = params["taper"]
    u = np.linspace(0, 1, 7)
    radius = width * (1 - 0.993 * u) ** power
    dx = s * length * (fan * (0.27 * u + 0.73 * u * u))
    dy = -length * (1.55 * u - 0.88 * u * u)
    dz = length * lift * (0.96 * u - 0.18 * u * u)
    opened, closed = lid
    positions = np.stack([opened[len(opened) // 2], closed[len(closed) // 2]])
    i = np.searchsorted(t, roots[:, 0])
    f = (roots - t[i - 1, None]) / (t[i] - t[i - 1])[:, None]
    base = (1 - f) * positions[:, i - 1] + f * positions[:, i]
    rise = np.stack((-dz if lower else dz, -0.39 * dz if lower else 0.35 * dz - 0.48 * u * length))
    axes = base[:, :, None] + np.stack(np.broadcast_arrays(dx, dy, rise), axis=-1)
    poses = tube(axes, radius, (0, 1, 0), 0.62, 4)
    tint = (0.44 + 0.64 * u**2)[:, None, None]
    section = m.grid(
        "Brow" if lower else "Lashes",
        *np.moveaxis(poses[0], -1, 0),
        wrap=True,
        bone=side + "Eye",
        tint=tint,
    )
    m.morphs["blink" + side.title()].append((section, poses[1]))
