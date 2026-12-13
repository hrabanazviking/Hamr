"""Editable ink on the corneal surface and sweeping, liner-rooted graphic lashes."""

import numpy as np


def swatch(side, panel):
    return f"{panel['role']}.{side}.{panel['name']}"


def inlays(patch, fit, sign, rx, rz, center, height, t, lower, upper):
    """Bend bounded vertical sections to the cornea before the shared blink morph."""
    for i, panel in enumerate(fit["panels"]):
        x, lo, hi = np.asarray(panel["sections"]).T
        # Include every designed break. Subdivide long spans for the corneal bulge.
        q = np.concatenate(
            [
                np.linspace(a, b, max(1, int(np.ceil((b - a) / 0.17))), endpoint=False)
                for a, b in zip(x, x[1:], strict=False)
            ]
            + [x[-1:]]
        )
        if sign < 0:
            q = q[::-1]
        tx = np.clip(center + sign * rx * q, t[0], t[-1])
        bottom = np.interp(q, x, lo)
        span = np.interp(q, x, hi) - bottom
        z = height + rz * (bottom + span * np.linspace(0, 1, 6)[:, None])
        z = np.clip(z, np.interp(tx, t, lower), np.interp(tx, t, upper))
        # Pigment sits underneath the pupil. Reflections sit on the cornea, under ink.
        depth = (0.116 if panel["role"] == "light" else 0.07) + i * 0.0022
        rise = np.linspace(0, 1, 6)[:, None]
        tone = 1 - panel.get("shadow", 0) * (0.12 + 0.88 * rise**1.36)
        patch(swatch("left" if sign > 0 else "right", panel), tx, z, depth, tint=tone[..., None])


def brush_fans(m, side, sign, t, lid, fit):
    """Grow curved ribbons from overlapping spans of the actual posed liner.

    Every base is a barycentric sample of the open and shut edge rows. At a
    fractional blink this is exactly the same interpolation as the eyelid mesh.
    """
    params = m.features["lashes"]
    for index, (at, length, half, reach, lift) in enumerate(fit["clusters"]):
        width = 1.36 * m.eye_size * fit["width"]
        q = np.linspace(-1, 1, 7)
        anchor = np.clip(at + q * half * 1.57 / width, t[0], t[-1])
        j = np.searchsorted(t, anchor).clip(1, len(t) - 1)
        f = ((anchor - t[j - 1]) / (t[j] - t[j - 1]))[:, None]
        u = np.linspace(0, 1, 10)[:, None]
        extent = length * params["length"]
        poses = []
        for shut, rows in enumerate(lid):
            # Start in the liner body. Keep the roots attached during closure.
            edge = 0.66 * rows[1] + 0.34 * rows[2]
            roots = (1 - f) * edge[j - 1] + f * edge[j]
            origin = roots[3]
            taper = (1 - 0.998 * u) ** params["taper"]
            spread = (roots - origin) * taper[..., None]
            dx = sign * extent * reach * params["direction"] * (1.34 * u - 0.34 * u * u)
            dy = -extent * (0.45 * u + 0.21 * u * u)
            dz = extent * (
                lift * (0.09 * u + 0.86 * u * u) if not shut else -0.31 * u + 0.12 * u * u
            )
            curl = extent * (0.19 if not shut else 0.07) * np.sin(u * np.pi)
            spread[..., 2] -= curl * q * reach
            xyz = origin + spread + np.stack((dx, dy, dz), axis=-1)
            poses.append(xyz)
        section = m.grid(
            "Lashes",
            *np.moveaxis(poses[0], -1, 0),
            reverse=sign < 0,
            bone=side + "Eye",
            tint=(0.6 + 0.22 * q[None, :, None] ** 2),
        )
        m.groups[f"Ink.{side}.{index}"].extend(range(section.start, section.stop))
        m.morphs["blink" + side.title()].append((section, poses[1]))


def folded_line(patch, t, upper, lower):
    """Very fine broken lower edge and a pigmented shadow just above the ink."""
    v = np.array([[0.0], [1.0]])
    for lo, hi, base, bias, mat, weight in (
        (-0.8, 0.88, upper, 0.38, "Rouge", 0.036),
        (-0.48, 0.74, lower, -0.014, "Brow", 0.043),
        (0.6, 0.98, lower, -0.071, "Rouge", 0.042),
    ):
        p = np.linspace(0, 1, 23)
        q = lo + p * (hi - lo)
        a = np.sin(np.pi * p)
        z = np.interp(q, t, base) + bias * (0.19 + 0.78 * a) + v * (0.002 + weight * a)
        patch(mat, q, z, 0.097, [1.14, 1.21, 1.19])


def expression_keys(m, sign, side, first, start):
    """Resample aperture and clipping at three poses without changing topology."""
    from types import SimpleNamespace

    from hamr.scripts.portrait import Surface, eye

    suffix = side.title()
    rest = np.concatenate(m.points[first:])
    closed = rest.copy()
    for span, target in m.morphs["blink" + suffix]:
        closed[span.start - start : span.stop - start] = target.reshape(-1, 3)
    for name in ("alert", "soft", "inbetween"):
        shadow = SimpleNamespace(lid_starts={}, lids={}, brows={}) if m.groom else None
        trial = Surface(shadow)
        for key in ("features", "eye_size", "plan", "fans", "rose"):
            setattr(trial, key, getattr(m, key))
        eye(trial, sign, side, stage=name)
        target = np.concatenate(trial.points)
        if target.shape != rest.shape:
            raise ValueError(f"Eye topology differs for {name}")
        if name == "inbetween":
            # Add the difference from a linear blink. Vertices on the disk
            # remain at their iris height until they meet the moving eyelid.
            target = rest + target - 0.5 * (rest + closed)
        m.morphs[name + suffix].append((slice(start, m.count), target))


def expression_drivers(obj):
    """Use only simple Blender expressions. The blink always wins at full closure."""
    keys = obj.data.shape_keys
    for side in ("left", "right"):
        suffix = side.title()
        if "alert" + suffix not in keys.key_blocks:
            continue
        prop = "Lid." + side
        obj[prop] = 0.0
        obj.id_properties_ui(prop).update(
            min=-1.0, max=1.0, description="Soft / neutral / open upper lid"
        )
        for name, expr in (
            ("alert", "max(0,a)*max(0,1-2*b)"),
            ("soft", "max(0,-a)*max(0,1-2*b)"),
            ("inbetween", "max(0,1-abs(2*b-1))"),
        ):
            driver = keys.key_blocks[name + suffix].driver_add("value").driver
            var = driver.variables.new()
            var.name = "b"
            source = var.targets[0]
            source.id_type = "KEY"
            source.id = keys
            source.data_path = keys.key_blocks["blink" + suffix].path_from_id("value")
            if name != "inbetween":
                var = driver.variables.new()
                var.name = "a"
                var.targets[0].id = obj
                var.targets[0].data_path = f'["{prop}"]'
            driver.expression = expr
