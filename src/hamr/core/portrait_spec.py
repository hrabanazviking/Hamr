"""Data-only image observations and the supported portrait-v1 authoring surface."""

from __future__ import annotations

import math
import re
from dataclasses import asdict, dataclass, field

VIEWS = ("front", "three-quarter", "side", "back", "overhead")
STYLES = ("bob", "twin-tails", "straight", "long-straight", "wavy", "wild-curly")
LEGACY = "tsubaki-v1"
GENERAL = "general-v1"


@dataclass
class Observation:
    source: str
    view: str
    evidence: str


@dataclass
class Guide:
    name: str
    points: list[list[float]]
    side: str = "center"
    depth: float = 0.46
    twist_deg: float = 0
    taper: float = 1


@dataclass
class Proportions:
    neck_follow: float = 0
    chin_raise: float = 0.32
    chin_width: float = 1
    cheek_width: float = 1
    eye_width: float = 1
    eye_height: float = 1
    eye_spacing: float = 1
    canthus_deg: float = 0
    iris_scale: float = 1


@dataclass
class Lashes:
    density: float = 1
    taper: float = 1.1
    direction: float = 1
    length: float = 1


@dataclass
class Cosmetics:
    liner: float = 1
    liner_hex: str = "#331627"
    shadow: float = 0.36
    shadow_hex: str = "#D67B90"


@dataclass
class EyePanel:
    name: str
    color: str
    sections: list[list[float]]
    role: str = "pigment"
    shadow: float = 0


@dataclass
class AtlasFit:
    template: str
    width: float = 1
    tilt_deg: float = 0
    slope_mix: float = 0.35
    iris_shift: float = 0
    aperture: float = 1
    liner: float = 1
    flare: float = 1
    upper_length: float = 1
    lower_length: float = 1


@dataclass
class EyeFit:
    # Five nonnegative aperture multipliers, always read nose to temple.
    upper: list[float] = field(default_factory=lambda: [1.0] * 5)
    lower: list[float] = field(default_factory=lambda: [1.0] * 5)
    tilt_deg: float = 0
    width: float = 1
    iris_width: float = 1
    iris_height: float = 1
    iris_x: float = -0.055
    iris_z: float = 0.086
    pupil_width: float = 0.32
    pupil_height: float = 0.40
    pupil_slant: float = 0
    rim: float = 0.12
    wash: float = 0.72
    facets: float = 0
    liner: float = 1
    clusters: list[list[float]] = field(default_factory=list)
    brush: list[float] = field(default_factory=list)
    inner_lift: float = 0
    outer_lift: float = 0
    travel: float = 0
    panels: list[EyePanel] = field(default_factory=list)
    glints: list[list[float]] = field(default_factory=lambda: [[-0.48, 0.2, 0.12, 0.14]])


@dataclass
class LockFit:
    # Relative edits preserve a guide's root, base cut and length relationship.
    offsets: list[list[float]] = field(default_factory=list)
    path: list[list[float]] = field(default_factory=list)
    depth: float = 0
    layer: float = 0
    roll_deg: float = 0
    tone: float = 1
    ridge: float = 0
    crest: float = 0


@dataclass
class Cut:
    fringe: str = "parted"
    left_length: float = 1
    right_length: float = 1
    crown: str = "smooth"
    accessory: str = "none"
    guides: list[Guide] = field(default_factory=list)
    lock_fit: dict[str, LockFit] = field(default_factory=dict)
    stroke_contrast: float = 1
    ribbon_light: float = 0


@dataclass
class Portrait:
    profile: str = GENERAL
    references: list[Observation] = field(default_factory=list)
    unknown_views: list[str] = field(default_factory=lambda: list(VIEWS))
    proportions: Proportions = field(default_factory=Proportions)
    eye_fit: dict[str, EyeFit | AtlasFit] = field(default_factory=dict)
    lashes: Lashes = field(default_factory=Lashes)
    makeup: Cosmetics = field(default_factory=Cosmetics)
    cut: Cut = field(default_factory=Cut)
    outfit: str = "tunic"


def require(condition, key, expected):
    if not condition:
        raise ValueError(f"{key}: expected {expected}")


def mapping(obj, key, fields):
    require(type(obj) is dict, key, "a mapping")
    for k in obj:
        if k not in fields:
            raise ValueError(f"{key}.{k}: unsupported portrait instruction")
    return obj


def number(value, key, low, high):
    require(
        type(value) in (int, float) and low <= value <= high, key, f"a number in [{low}, {high}]"
    )


def label(value, key, limit=64):
    require(
        isinstance(value, str) and value.isprintable() and value.strip() and len(value) <= limit,
        key,
        f"1–{limit} printable characters",
    )


def color(value, key):
    require(isinstance(value, str) and re.fullmatch("#[a-fA-F0-9]{6}", value), key, "#RRGGBB")


def guide(obj, index):
    k = f"portrait.cut.guides[{index}]"
    mapping(obj, k, Guide.__dataclass_fields__)
    label(obj.get("name"), k + ".name", 40)
    pts = obj.get("points")
    require(
        type(pts) is list and 3 <= len(pts) <= 12, k + ".points", "3–12 [x,y,z,radius] controls"
    )
    g = Guide(**obj)
    require(
        g.side in ("center", "left", "right", "both"), k + ".side", "center, left, right or both"
    )
    number(g.depth, k + ".depth", 0.15, 1)
    number(g.twist_deg, k + ".twist_deg", -135, 135)
    number(g.taper, k + ".taper", 0.35, 3)
    for j, p in enumerate(pts):
        where = f"{k}.points[{j}]"
        require(type(p) is list and len(p) == 4, where, "[x,y,z,radius]")
        for i, (lo, hi) in enumerate(
            [(-18 if g.side == "center" else 0, 18), (-10, 24), (35, 105), (0.003, 2.5)]
        ):
            number(p[i], f"{where}[{i}]", lo, hi)
        if j:
            require(math.dist(pts[j - 1][:3], p[:3]) >= 0.05, where, "distinct consecutive points")
        else:
            x, y, z = p[:3]
            require(
                ((x / 5.3) ** 2 + ((y - 0.52) / 5.9) ** 2 + ((z - 92.8) / 7.1) ** 2) <= 1.04,
                where,
                "a root in the head envelope",
            )
    require(
        pts[-1][-1] <= 0.25 * max(p[3] for p in pts), k + ".points", "a tapered tip (≤25% of peak)"
    )
    return g


def rows(values, key, count, ranges):
    require(type(values) is list and len(values) <= count, key, f"0–{count} controls")
    for i, row in enumerate(values):
        part = f"{key}[{i}]"
        require(type(row) is list and len(row) == len(ranges), part, f"{len(ranges)} numbers")
        for j, limits in enumerate(ranges):
            number(row[j], f"{part}[{j}]", *limits)


def eye_fit(data, side):
    key = f"portrait.eye_fit.{side}"
    if isinstance(data, dict) and "template" in data:
        from hamr.eyes.curves import library

        sampled = AtlasFit(**mapping(data, key, AtlasFit.__dataclass_fields__))
        require(
            isinstance(sampled.template, str) and sampled.template in library()[0],
            key + ".template",
            "a template ID from astrally eyes list",
        )
        for field_name, bounds in {
            "width": (0.85, 1.12),
            "tilt_deg": (-5, 5),
            "slope_mix": (0, 1),
            "iris_shift": (-0.22, 0.22),
            "aperture": (0.68, 1.26),
            "liner": (0.5, 1.6),
            "flare": (0, 1.5),
            "upper_length": (0, 1.45),
            "lower_length": (0, 1.45),
        }.items():
            number(getattr(sampled, field_name), key + "." + field_name, *bounds)
        return sampled
    fit = EyeFit(**mapping(data, key, EyeFit.__dataclass_fields__))
    for name in ("upper", "lower"):
        v = getattr(fit, name)
        require(type(v) is list and len(v) == 5, key + "." + name, "five aperture gains")
        for i, value in enumerate(v):
            number(value, f"{key}.{name}[{i}]", 0.48, 1.55)
    for name, bounds in {
        "tilt_deg": (-5, 5),
        "inner_lift": (-0.29, 0.29),
        "outer_lift": (-0.29, 0.29),
        "travel": (0, 0.42),
        "width": (0.85, 1.12),
        "iris_width": (0.68, 1.25),
        "iris_height": (0.65, 1.45),
        "iris_x": (-0.22, 0.22),
        "iris_z": (-0.25, 0.34),
        "pupil_width": (0.16, 0.46),
        "pupil_height": (0.18, 0.57),
        "pupil_slant": (-0.55, 0.55),
        "rim": (0.04, 0.24),
        "wash": (0, 1),
        "facets": (0, 1),
        "liner": (0.55, 1.45),
    }.items():
        number(getattr(fit, name), key + "." + name, *bounds)
    rows(
        fit.clusters,
        key + ".clusters",
        12,
        [(-0.93, 0.97), (0.08, 0.82), (0.012, 0.22), (0.1, 1.3), (0.14, 1.18)],
    )
    for a, b in zip(fit.clusters, fit.clusters[1:], strict=False):
        require(b[0] > a[0], key + ".clusters", "increasing upper lash anchors")
    rows(fit.glints, key + ".glints", 4, [(-0.88, 0.88), (-0.88, 0.88), (0.02, 0.26), (0.02, 0.26)])
    for x, z, w, h in fit.glints:
        require(math.hypot(x, z) + max(w, h) <= 1, key + ".glints", "marks inside the iris")
    require(
        type(fit.brush) is list and len(fit.brush) in (0, 7),
        key + ".brush",
        "seven width samples or []",
    )
    for i, v in enumerate(fit.brush):
        number(v, f"{key}.brush[{i}]", 0.01, 0.44)
    require(type(fit.panels) is list and len(fit.panels) <= 10, key + ".panels", "0–10 panels")
    panels = []
    for i, panel in enumerate(fit.panels):
        k = f"{key}.panels[{i}]"
        mapping(panel, k, EyePanel.__dataclass_fields__)
        name = panel.get("name")
        require(
            isinstance(name, str) and re.fullmatch("[A-Za-z][A-Za-z0-9_ -]{0,23}", name),
            k + ".name",
            "a short unique ASCII label",
        )
        require(all(x.name != name for x in panels), k + ".name", "unique panel names")
        color(panel.get("color"), k + ".color")
        number(panel.get("shadow", 0), k + ".shadow", 0, 0.95)
        require(
            panel.get("role", "pigment") in ("pigment", "light"), k + ".role", "pigment or light"
        )
        strips = panel.get("sections")
        rows(strips, k + ".sections", 12, [(-1, 1)] * 3)
        require(len(strips) >= 3, k + ".sections", "at least three [x, bottom, top] sections")
        for j, (x, lo, hi) in enumerate(strips):
            require(
                lo < hi and x * x + max(lo * lo, hi * hi) <= 1.000001,
                f"{k}.sections[{j}]",
                "an ordered vertical interval in the iris disc",
            )
            require(not j or x > strips[j - 1][0], k + ".sections", "increasing X")
        panels.append(EyePanel(**panel))
    fit.panels = panels
    return fit


def lock_fit(data, key):
    fit = LockFit(**mapping(data, key, LockFit.__dataclass_fields__))
    number(fit.depth, key + ".depth", 0, 1)
    require(fit.depth == 0 or fit.depth >= 0.12, key + ".depth", "0 or a section depth of 0.12–1")
    require(type(fit.path) is list, key + ".path", "a control sequence")
    if fit.path:
        require(
            not fit.offsets, key + ".path", "choose a full replacement path or relative offsets"
        )
        # Inherit the same calibrated head volume and tapered-tip rules as free guides.
        try:
            guide({"name": "Replacement", "points": fit.path}, 0)
        except ValueError as err:
            raise ValueError(f"{key}.path: {err}") from err
    rows(fit.offsets, key + ".offsets", 10, [(0.05, 1), (-6, 6), (-3, 3), (-4, 4), (0.25, 1.8)])
    for a, b in zip(fit.offsets, fit.offsets[1:], strict=False):
        require(b[0] > a[0], key + ".offsets", "increasing fractions")
    for name, bounds in {
        "layer": (-1.25, 1.25),
        "roll_deg": (-90, 90),
        "tone": (0.45, 1.65),
        "ridge": (-1, 1),
        "crest": (-0.15, 0.15),
    }.items():
        number(getattr(fit, name), key + "." + name, *bounds)
    return fit


# Project expanded CharacterSpec defaults back onto the supported authoring fields.
FIELDS = {
    "name": None,
    "portrait": None,
    "body": {"height_cm": None, "skin": {"base_hex": None}},
    "face": {"jaw": None, "eyes": dict.fromkeys(("iris_hex", "shape", "size", "makeup", "lashes"))},
    "hair": {
        **dict.fromkeys(
            ("style", "length", "volume", "fringe", "finish", "highlight_strength", "bloom")
        ),
        "color": dict.fromkeys(("roots", "mid", "tips")),
        "groom": dict.fromkeys(
            ("preset", "device", "guide_count", "strand_count", "points", "seed", "samples")
        ),
    },
    "clothing": [dict.fromkeys(("primary_hex", "accent_hex", "trim_hex"))],
    "export": {"format": None},
}


def project(raw, schema=FIELDS, key="spec", *, check=False):
    if schema is None:
        return raw
    if isinstance(schema, list):
        require(type(raw) is list and len(raw) <= 1, key, "zero or one palette")
        return [project(v, schema[0], key + "[0]", check=check) for v in raw]
    if check:
        mapping(raw, key, schema)
    return {
        k: project(v, schema[k], key + "." + k, check=check)
        for k, v in raw.items()
        if k in schema and (check or v is not None)
    }


def parse_portrait(raw):
    data = mapping(raw["portrait"], "portrait", Portrait.__dataclass_fields__)
    if data.get("profile") == LEGACY:
        mapping(data, "portrait", ["profile"])
        return Portrait(profile=LEGACY)
    require(data.get("profile") == GENERAL, "portrait.profile", f"{GENERAL} or {LEGACY}")
    project(raw, check=True)
    label(raw.get("name"), "name", 48)
    require(
        not any(c in raw["name"] for c in "/\\") and raw["name"].strip() not in (".", ".."),
        "name",
        "a single filename",
    )
    require(raw.get("export", {}).get("format") == "blend", "export.format", "blend for general-v1")
    body = raw.get("body", {})
    number(body.get("height_cm", 170), "body.height_cm", 100, 250)
    face = raw.get("face", {})
    eyes = face.get("eyes", {})
    hair = raw.get("hair", {})
    for obj, fields in (
        (eyes, ("shape", "makeup", "lashes")),
        (face, ("jaw",)),
        (hair, ("style", "length", "fringe", "finish")),
    ):
        for key in fields:
            if key in obj:
                label(obj[key], key)
    number(eyes.get("size", 1), "face.eyes.size", 0.83, 1.18)
    require(hair.get("style") in STYLES, "hair.style", str(STYLES))
    for k in ("highlight_strength", "volume", "bloom"):
        number(hair.get(k, 0), "hair." + k, 0, 1)
    if "groom" in hair:
        require(hair["groom"].get("preset") == "anime", "hair.groom.preset", "anime")
        require(hair["groom"].get("device") == "cpu", "hair.groom.device", "cpu")
    for obj in [body.get("skin", {}), eyes, *raw.get("clothing", [])]:
        for k, v in obj.items():
            if k.endswith("_hex"):
                color(v, k)
    for k, v in hair.get("color", {}).items():
        color(v, "hair.color." + k)
    refs = data.get("references", [])
    require(type(refs) is list and len(refs) <= 8, "portrait.references", "0–8 observations")
    obs = []
    for item in refs:
        mapping(item, "reference", Observation.__dataclass_fields__)
        label(item.get("source"), "reference.source", 128)
        label(item.get("evidence"), "reference.evidence", 360)
        require(item.get("view") in VIEWS, "reference.view", str(VIEWS))
        obs.append(Observation(**item))
    missing = set(VIEWS) - {r.view for r in obs}
    unknown = data.get("unknown_views", [v for v in VIEWS if v in missing])
    require(
        type(unknown) is list
        and len(unknown) == len(missing)
        and all(v in VIEWS for v in unknown)
        and set(unknown) == missing,
        "portrait.unknown_views",
        f"unobserved views {sorted(missing)}",
    )
    result = Portrait(references=obs, unknown_views=unknown, outfit=data.get("outfit", "tunic"))
    require(result.outfit in ("tunic", "high-collar"), "portrait.outfit", "tunic or high-collar")
    for group, limits in {
        "proportions": {
            "neck_follow": (0, 1),
            "chin_raise": (-0.5, 1.35),
            "chin_width": (0.72, 1.28),
            "cheek_width": (0.90, 1.10),
            "eye_width": (0.80, 1.14),
            "eye_height": (0.72, 1.55),
            "eye_spacing": (0.92, 1.10),
            "canthus_deg": (-8, 8),
            "iris_scale": (0.70, 1.28),
        },
        "lashes": {
            "density": (0.35, 1.8),
            "taper": (0.5, 2.4),
            "direction": (0.3, 1.6),
            "length": (0.45, 1.4),
        },
        "makeup": {"liner": (0.2, 1.75), "shadow": (0, 1), "shadow_hex": None, "liner_hex": None},
    }.items():
        for k, v in mapping(data.get(group, {}), "portrait." + group, limits).items():
            path = f"portrait.{group}.{k}"
            if limits[k] is None:
                color(v, path)
            else:
                number(v, path, *limits[k])
            setattr(getattr(result, group), k, v)
    cut = mapping(data.get("cut", {}), "portrait.cut", Cut.__dataclass_fields__)
    result.eye_fit = {
        s: eye_fit(v, s)
        for s, v in mapping(data.get("eye_fit", {}), "portrait.eye_fit", ["left", "right"]).items()
    }
    result.cut = Cut(**cut)
    c = result.cut
    require(
        c.fringe in ("parted", "diagonal", "blunt"),
        "portrait.cut.fringe",
        "parted, diagonal or blunt",
    )
    require(c.crown in ("smooth", "pointed-pair"), "portrait.cut.crown", "smooth or pointed-pair")
    require(
        c.accessory in ("none", "leaf-left", "leaf-right"),
        "portrait.cut.accessory",
        "none, leaf-left or leaf-right",
    )
    for k in ("left_length", "right_length"):
        number(getattr(c, k), "portrait.cut." + k, 0.55, 1.25)
    require(type(c.guides) is list and len(c.guides) <= 8, "portrait.cut.guides", "0–8 guides")
    c.guides = [guide(g, i) for i, g in enumerate(c.guides)]
    require(len({g.name for g in c.guides}) == len(c.guides), "portrait.cut.guides", "unique names")
    number(c.ribbon_light, "portrait.cut.ribbon_light", 0, 1)
    if c.ribbon_light:
        require(
            hair.get("finish") in ("satin", "directional"),
            "portrait.cut.ribbon_light",
            "a satin or directional finish",
        )
    number(c.stroke_contrast, "portrait.cut.stroke_contrast", 0, 1)
    require(isinstance(c.lock_fit, dict), "portrait.cut.lock_fit", "a mapping by guide name")
    if c.lock_fit:
        # Resolve the exact guide inventory of this cut. Never accept silent misses.
        from hamr.scripts.portrait_hair import design

        settings = {"volume": 0.7, "length": "shoulder-plus", "fringe": "classic", **hair}
        require(
            settings["fringe"] in ("classic", "swept", "layered", "woven"),
            "hair.fringe",
            "a portrait fringe",
        )
        require(
            settings["length"]
            in ("short", "medium", "shoulder", "shoulder-plus", "long", "very-long"),
            "hair.length",
            "a portrait length",
        )
        inventory = {
            lock.name
            for lock in design(
                settings, dict(vars(c), guides=[asdict(g) for g in c.guides], lock_fit={})
            )
        }
        c.lock_fit = {
            name: lock_fit(v, "portrait.cut.lock_fit." + name)
            for name, v in mapping(c.lock_fit, "portrait.cut.lock_fit", inventory).items()
        }
        design(settings, asdict(c))
    return result


def resolve(payload, base, suffix):
    opts = payload.get("portrait")
    if opts and opts["profile"] == GENERAL and (base != "portrait" or suffix != "blend"):
        raise ValueError("general-v1 requires --base portrait -f blend")
    if base != "portrait" or (opts and opts["profile"] == LEGACY):
        return
    if payload["hair"]["style"] not in STYLES:
        raise ValueError(f"Unsupported portrait hair.style. Choose one of {STYLES}")
    payload["portrait"] = opts or asdict(Portrait())
