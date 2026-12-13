"""Attach a sampled design to a general-v1 face without changing legacy eye fits."""

import numpy as np

from .curves import paths, strips, template

# Names are existing materials on the general portrait mesh, including user colours.
PAINT = {
    "white": ("Ivory", 1.0),
    "shadow": ("Ivory", [0.69, 0.61, 0.69]),
    "rim": ("Iris", 0.12),
    "iris": ("Iris", 0.46),
    "pool": ("Iris", 1.0),
    "light": ("Iris", 1.55),
    "pupil": ("Pupil", 1.0),
    "glint": ("Glint", 1.0),
}


def controls(fit):
    model = template(fit["template"])
    model["brush"] = [v * fit["liner"] for v in model["brush"]]
    model["flare"] *= fit["flare"]
    model["iris"][0] += fit["iris_shift"]
    for key, gain in (("fans", "upper_length"), ("lower_fans", "lower_length")):
        scale = fit[gain]
        model[key] = [[u, dx * scale, dy * scale, w] for u, dx, dy, w in model[key] if scale]
    return model


def height(model, fit, plan, tilt, u, v):
    # Remove part of the projected slant on a neutral head. No hidden socket inference.
    mid = 0.5 * (model["upper"][3] + model["lower"][3])
    y = v - mid - model["slope"] * (u + (0.5 - u) * fit["slope_mix"])
    return 92 + tilt * (2 * u - 1) - 1.18 * plan[1] * fit["aperture"] * y


def bounds(fit, plan, tilt, t):
    model = template(fit["template"])
    u = np.clip((t + 1) / 2, 0.0, 1.0)
    return tuple(height(model, fit, plan, tilt, u, v) for v in paths(model, u)[:2])


def apply(m, sign, side, fit, width, tilt, face_y):
    model = controls(fit)
    if m.groom:
        # Only generate the sampled clusters on this side. Random eyelashes
        # would also insert new lower lashes where the reference is unresolved.
        m.groom.sampled_eyes.add(side)

    def frame(blink):
        for i, (key, a, b) in enumerate(strips(model, blink, keep=True)):
            paint = PAINT.get(key, ("Lashes", 1.0))
            if len(a) > 100:
                step = 2 if key == "liner" else 4
                a, b = a[::step], b[::step]
            rails = a + (b - a) * np.linspace(0, 1, 7 if key in PAINT else 3)[:, None, None]
            u, v = rails.transpose(2, 0, 1)
            x = sign * (m.plan[0] + width * (2 * u - 1))
            z = height(model, fit, m.plan, tilt, u, v)
            depth = 0.044 + 0.009 * i + 0.065 * np.maximum(0, 1 - (2 * u - 1) ** 2)
            if blink == 1 and key in PAINT:
                depth = -0.035
            yield key, paint, np.stack((x, face_y(x, z) - depth, z), axis=-1)

    for opened, mid, closed in zip(frame(0.0), frame(0.5), frame(1.0), strict=True):
        key, (mat, tint), xyz = opened
        span = m.grid(mat, *np.moveaxis(xyz, -1, 0), bone=side + "Eye", reverse=sign > 0, tint=tint)
        m.groups["Atlas." + side + "." + key].extend(range(span.start, span.stop))
        m.morphs["blink" + side.title()].append((span, closed[2]))
        correction = mid[2] - 0.5 * (xyz + closed[2])
        m.morphs["atlasHalf" + side.title()].append((span, xyz + correction))


def drivers(obj):
    keys = obj.data.shape_keys
    for suffix in ("Left", "Right"):
        key = keys.key_blocks.get("atlasHalf" + suffix)
        if key is None:
            continue
        driver = key.driver_add("value").driver
        var = driver.variables.new()
        var.name = "b"
        var.targets[0].id_type = "KEY"
        var.targets[0].id = keys
        var.targets[0].data_path = keys.key_blocks["blink" + suffix].path_from_id("value")
        driver.expression = "max(0,1-abs(2*b-1))"
