"""Data-only eye templates. Local coordinates run nose to temple, positive Y down."""

import json
from pathlib import Path

import numpy as np


def library():
    path = Path(__file__).with_name("data")
    bank = json.loads((path / "templates.v1.json").read_text(encoding="utf-8"))
    catalog = json.loads((path / "observations.v1.json").read_text(encoding="utf-8"))
    if (
        bank["version"] != "astrally.eye-templates/1"
        or catalog["version"] != "astrally.eye-observations/1"
    ):
        raise ValueError("unsupported eye atlas version")
    index = {entry["template"]: entry for entry in catalog["samples"].values()}
    models = bank["templates"]
    if set(index) != set(models) or len(index) != len(catalog["samples"]):
        raise ValueError("inconsistent eye template index")
    return models, index


def template(code):
    models, _ = library()
    if code not in models:
        raise ValueError(f"unknown eye template {code!r}, see astrally eyes list")
    return models[code]


def smooth(u, values):
    """Shape-preserving cubic interpolation on an evenly spaced grid."""
    y = np.asarray(values, dtype=float)
    delta = np.diff(y)
    a, b = delta[:-1], delta[1:]
    m = np.zeros_like(y)
    m[0], m[-1] = delta[0], delta[-1]
    np.divide(2 * a * b, a + b, out=m[1:-1], where=a * b > 0)
    x = np.clip(u, 0, 1) * (len(y) - 1)
    i = np.minimum(x.astype(int), len(y) - 2)
    t = x - i
    return y[i] + t * t * (3 - 2 * t) * delta[i] + t * (1 - t) * ((1 - t) * m[i] - t * m[i + 1])


def paths(model, u, blink=0.0):
    if not 0 <= blink <= 1:
        raise ValueError("blink must be in [0,1]")
    u = np.asarray(u)
    axis = model["slope"] * u
    up = axis + smooth(u, model["upper"])
    low = axis + smooth(u, model["lower"])
    crease = axis + 4 * u * (1 - u) * (0.25 * model["upper"][3] + 0.75 * model["lower"][3])
    return (
        up + (crease - up) * blink,
        low + (crease - low) * blink,
        smooth(u, model["brush"]) * (1 - 0.38 * blink),
    )


def feathers(model, blink, outer, lower=False):
    """Curved wedges. The root lies inside the current ink stroke, including mid-blink."""
    for anchor, dx, dy, width in model["lower_fans" if lower else "fans"]:
        up, low, _ = paths(model, anchor, blink)
        x, y = anchor, low
        if not lower:
            ox, oy = (np.interp(anchor, np.linspace(0, 1, len(outer)), coord) for coord in outer.T)
            x = anchor * 0.52 + ox * 0.48
            y = up * 0.52 + oy * 0.48
        dy = dy * (1 - 0.60 * blink)
        t = np.linspace(0, 1, 13)
        cx = x + dx * t
        cy = y + dy * t + (1 if not lower else -1) * 0.56 * abs(dx) * t * (1 - t)
        span = 0.5 * width * (1 - t) ** 1.23
        length = np.hypot(dx, dy)
        edge = np.stack([-dy * span / length, dx * span / length], axis=1)
        center = np.stack([cx, cy], axis=1)
        yield center - edge, center + edge


def strips(model, blink=0.0, *, keep=False):
    """Ordered, editable pairs of XY rails with pigment names. No source pixels."""
    u = np.linspace(0, 1, 121)
    up, low, width = paths(model, u, blink)

    def xy(x, y):
        return np.column_stack((x, y))

    if blink < 1 or keep:
        yield "white", xy(u, up), xy(u, low)
        yield "shadow", xy(u, up), xy(u, up + 0.21 * (low - up))
        cx, cy, rx, ry = model["iris"]

        def disc(key, x, y, a, b):
            # Sample the iris independently, clip to the actual eyelids.
            q = np.clip(np.linspace(x - a, x + a, 129), 0, 1)
            r = b * np.sqrt(np.maximum(0, 1 - ((q - x) / a) ** 2))
            top, bot, _ = paths(model, q, blink)
            yield key, xy(q, np.clip(y - r, top, bot)), xy(q, np.clip(y + r, top, bot))

        yield from disc("rim", cx, cy, rx, ry)
        yield from disc("iris", cx, cy, rx * 0.90, ry * 0.91)
        yield from disc("pool", cx, cy + 0.30 * ry, rx * 0.78, ry * 0.56)
        yield from disc("light", cx, cy + 0.55 * ry, rx * 0.53, ry * 0.28)
        yield from disc("pupil", cx, cy - 0.15 * ry, rx * 0.40, ry * 0.62)
        yield from disc("glint", cx - 0.38 * rx, cy - 0.33 * ry, rx * 0.19, ry * 0.16)
        yield from disc("glint", cx + 0.49 * rx, cy + 0.32 * ry, rx * 0.085, ry * 0.066)
    # Bridge the lateral turn with a tangent continuous outer arc. The inner
    # rail remains registered to the measured lid, even where X folds back.
    outer = xy(u, up - width)
    if model["flare"]:
        v = np.linspace(0, 1, 41)[:, None]
        p = outer[-41]
        tip = outer[-1]
        a = p + 14 * (p - outer[-42])
        b = tip + [1.65 * model["flare"], -0.28 * (tip[1] - p[1])]
        bezier = (1 - v) ** 3 * p + 3 * v * (1 - v) ** 2 * a + 3 * v * v * (1 - v) * b + v**3 * tip
        blend = (1 - blink) ** 1.1
        outer[-41:] += blend * (bezier - outer[-41:])
    yield "liner", outer, xy(u, up)
    if model["underline"]:
        a, b, w = model["underline"]
        q = np.linspace(a, b, 35)
        y = paths(model, q, blink)[1]
        yield "underline", xy(q, y), xy(q, y + w * np.sin(np.linspace(0, np.pi, len(y))) ** 0.62)
    for lower in (False, True):
        for rail_a, rail_b in feathers(model, blink, outer, lower):
            yield "lower" if lower else "fan", rail_a, rail_b


COLORS = dict(
    white="fffcf8",
    shadow="d9cdda",
    rim="392339",
    iris="634063",
    pool="bc6284",
    light="fcac96",
    pupil="361e37",
    glint="ffffff",
    liner="291b2c",
    underline="563148",
    lower="462136",
    fan="291b2c",
    base="ffebdc",
)
