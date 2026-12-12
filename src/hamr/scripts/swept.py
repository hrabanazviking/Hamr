"""Wavy portrait fringe. Coordinates are chin-relative in head heights.

The same paths drive the portable envelope and the optional Blender groom.
Side identifies the free falls so an animator can mount those on separate pivots.
"""

from typing import NamedTuple

Point = tuple[float, float, float, float]


class Lock(NamedTuple):
    name: str
    path: list[Point]
    value: float
    depth: float
    sheen: float
    side: int


def swept_locks(volume: float = 0.68) -> list[Lock]:
    """Scale the fullness, keeping the part, the eyeline and the tapered tips stable."""
    if not 0 <= volume <= 1:
        raise ValueError("volume must be between zero and one")
    locks: list[Lock] = []

    def lock(
        name: str, path: list[Point], lum: float, depth: float, shine: float = 0.53, side: int = 0
    ) -> None:
        gain = 0.728 + 0.4 * volume
        path = [(x, y, z, w * gain) for x, y, z, w in path]
        locks.append(Lock(name, path, lum, depth, shine, side))

    # Each strand has its own changing width, root depth and tangent at the temple.
    lock(
        "Sweep • crest",
        [
            (-0.109, -0.086, 1.041, 0.004),
            (-0.029, -0.289, 1.049, 0.086),
            (0.163, -0.377, 0.933, 0.106),
            (0.308, -0.384, 0.747, 0.103),
            (0.388, -0.302, 0.545, 0.058),
            (0.491, -0.243, 0.387, 0.036),
            (0.551, -0.188, 0.365, 0.021),
            (0.582, -0.139, 0.419, 0.0004),
        ],
        0.94,
        0.43,
    )
    lock(
        "Sweep • petal",
        [
            (-0.112, -0.16, 1.037, 0.004),
            (-0.044, -0.359, 0.997, 0.075),
            (0.028, -0.455, 0.893, 0.092),
            (0.111, -0.492, 0.739, 0.081),
            (0.238, -0.453, 0.605, 0.069),
            (0.382, -0.389, 0.454, 0.063),
            (0.503, -0.304, 0.365, 0.037),
            (0.581, -0.226, 0.353, 0.013),
            (0.617, -0.204, 0.392, 0.0002),
        ],
        1.03,
        0.46,
    )
    lock(
        "Sweep • inner",
        [
            (-0.109, -0.205, 1.029, 0.006),
            (-0.084, -0.383, 0.962, 0.033),
            (-0.04, -0.474, 0.842, 0.036),
            (0.012, -0.513, 0.679, 0.039),
            (0.111, -0.5, 0.576, 0.026),
            (0.238, -0.434, 0.516, 0.024),
            (0.346, -0.37, 0.434, 0.013),
            (0.424, -0.293, 0.353, 0.0004),
        ],
        0.86,
        0.43,
    )
    lock(
        "Sweep • upper ribbon",
        [
            (-0.084, -0.149, 1.051, 0.003),
            (0.089, -0.322, 1.004, 0.034),
            (0.212, -0.417, 0.873, 0.029),
            (0.312, -0.422, 0.743, 0.018),
            (0.391, -0.365, 0.544, 0.009),
            (0.523, -0.249, 0.421, 0.001),
        ],
        0.88,
        0.43,
    )
    lock(
        "Sweep • loose",
        [
            (-0.104, -0.354, 0.964, 0.001),
            (-0.078, -0.479, 0.842, 0.013),
            (-0.033, -0.518, 0.667, 0.014),
            (0.005, -0.517, 0.551, 0.011),
            (0.032, -0.489, 0.467, 0.006),
            (0.091, -0.456, 0.390, 0.005),
            (0.174, -0.416, 0.358, 0.004),
            (0.242, -0.376, 0.375, 0.0001),
        ],
        1.04,
        0.46,
    )
    lock(
        "Sweep • glint",
        [
            (-0.088, -0.234, 1.041, 0.001),
            (0.022, -0.449, 0.958, 0.012),
            (0.143, -0.522, 0.755, 0.008),
            (0.278, -0.466, 0.562, 0.006),
            (0.432, -0.379, 0.445, 0.004),
            (0.565, -0.259, 0.396, 0.0002),
        ],
        0.97,
        0.49,
    )
    lock(
        "Sweep • flyaway",
        [
            (0.04, -0.271, 1.035, 0.0002),
            (0.22, -0.347, 0.958, 0.008),
            (0.37, -0.315, 0.769, 0.011),
            (0.515, -0.135, 0.554, 0.009),
            (0.507, -0.122, 0.427, 0.001),
        ],
        0.84,
        0.54,
    )
    lock(
        "Part • arch",
        [
            (-0.083, -0.108, 1.04, 0.005),
            (-0.191, -0.239, 1.015, 0.079),
            (-0.313, -0.326, 0.863, 0.073),
            (-0.356, -0.319, 0.677, 0.071),
            (-0.437, -0.26, 0.507, 0.054),
            (-0.511, -0.111, 0.356, 0.038),
            (-0.47, 0.004, 0.228, 0.008),
            (-0.43, 0.021, 0.204, 0.001),
        ],
        0.88,
        0.57,
    )
    lock(
        "Part • arc",
        [
            (-0.102, -0.145, 1.046, 0.002),
            (-0.149, -0.347, 0.983, 0.061),
            (-0.195, -0.439, 0.864, 0.064),
            (-0.234, -0.462, 0.719, 0.047),
            (-0.302, -0.398, 0.546, 0.044),
            (-0.405, -0.304, 0.409, 0.028),
            (-0.477, -0.217, 0.336, 0.002),
        ],
        1.02,
        0.43,
    )
    lock(
        "Part • hollow",
        [
            (-0.08, -0.323, 0.95, 0.002),
            (-0.124, -0.432, 0.888, 0.023),
            (-0.164, -0.49, 0.762, 0.027),
            (-0.221, -0.474, 0.6, 0.022),
            (-0.312, -0.408, 0.462, 0.013),
            (-0.313, -0.358, 0.313, 0.007),
            (-0.256, -0.326, 0.225, 0.0002),
        ],
        0.92,
        0.49,
    )
    lock(
        "Part • thread",
        [
            (-0.117, -0.22, 1.04, 0.0002),
            (-0.188, -0.419, 0.96, 0.01),
            (-0.25, -0.456, 0.802, 0.012),
            (-0.319, -0.42, 0.641, 0.011),
            (-0.399, -0.336, 0.591, 0.001),
        ],
        1.03,
        0.56,
    )
    for sign in (-1, 1):

        def side(name, points, lum, depth, direction=sign):
            lock(name, [(direction * x, y, z, w) for x, y, z, w in points], lum, depth)

        side(
            "Temple • backfold",
            [
                (0.272, -0.283, 0.862, 0.012),
                (0.373, -0.201, 0.686, 0.063),
                (0.436, -0.15, 0.506, 0.054),
                (0.484, 0.062, 0.345, 0.043),
                (0.459, 0.18, 0.226, 0.041),
                (0.38, 0.223, 0.147, 0.018),
                (0.306, 0.284, 0.132, 0.001),
            ],
            0.71,
            0.56,
        )
        side(
            "Temple • ear loop",
            [
                (0.311, -0.247, 0.65, 0.008),
                (0.405, -0.234, 0.491, 0.039),
                (0.499, -0.141, 0.348, 0.032),
                (0.518, -0.05, 0.178, 0.019),
                (0.466, 0.015, 0.104, 0.012),
                (0.417, 0.041, 0.121, 0.001),
            ],
            0.94,
            0.49,
        )
        side(
            "Temple • split tip",
            [
                (0.389, -0.183, 0.536, 0.002),
                (0.452, -0.077, 0.403, 0.018),
                (0.42, 0.048, 0.293, 0.023),
                (0.431, 0.111, 0.179, 0.019),
                (0.38, 0.225, 0.082, 0.012),
                (0.316, 0.285, 0.086, 0.001),
            ],
            0.75,
            0.53,
        )
        side(
            "Temple • comma",
            [
                (0.406, -0.155, 0.536, 0.002),
                (0.494, -0.124, 0.417, 0.011),
                (0.557, -0.023, 0.257, 0.009),
                (0.552, 0.084, 0.143, 0.005),
                (0.505, 0.135, 0.141, 0.0002),
            ],
            0.95,
            0.53,
        )

        # Two separated falls clear the cheek, turn toward the collar, then taper asymmetrically.
        def fall(name, path, lum, direction=sign):
            lock(
                name, [(direction * x, y, z, w) for x, y, z, w in path], lum, 0.55, 0.29, direction
            )

        fall(
            "Rill • main",
            [
                (0.283, -0.286, 0.663, 0.008),
                (0.306, -0.342, 0.511, 0.033),
                (0.307, -0.341, 0.369, 0.028),
                (0.315, -0.304, 0.218, 0.022),
                (0.342, -0.308, 0.031, 0.028),
                (0.331, -0.343, -0.161, 0.031),
                (0.338, -0.465, -0.384, 0.021),
                (0.388, -0.532, -0.519, 0.014),
                (0.461, -0.536, -0.596 + 0.04 * sign, 0.0002),
            ],
            0.94,
        )
        fall(
            "Rill • float",
            [
                (0.338, -0.272, 0.55, 0.002),
                (0.346, -0.291, 0.402, 0.012),
                (0.366, -0.268, 0.244, 0.013),
                (0.404, -0.246, 0.079, 0.009),
                (0.421, -0.258, -0.098, 0.008),
                (0.378, -0.345, -0.185, 0.0004),
            ],
            0.77,
        )
        fall(
            "Rill • silver",
            [
                (0.309, -0.368, 0.466, 0.001),
                (0.284, -0.369, 0.299, 0.007),
                (0.297, -0.333, 0.106, 0.011),
                (0.304, -0.344, -0.078, 0.006),
                (0.293, -0.41, -0.244, 0.007),
                (0.337, -0.52, -0.505, 0.0002),
            ],
            1.09,
        )
        fall(
            "Rill • curl",
            [
                (0.351, -0.3, 0.187, 0.001),
                (0.381, -0.298, 0.026, 0.011),
                (0.371, -0.351, -0.16, 0.01),
                (0.388, -0.422, -0.314, 0.006),
                (0.345, -0.497, -0.382, 0.0001),
            ],
            0.82,
        )

    return locks


def portrait_path(lock: Lock) -> list[Point]:
    """Fit the normalized guides to the portrait head and its shallower profile."""
    return [(x * 12.86, y * 10.48 - 0.24, z * 13.0 + 86, w * 12.88) for x, y, z, w in lock.path]


def silk_band(tree, base, comb, strength: float):
    """Two editable reflections in lock space, broken up along the grain.

    Comb.z measures distance from the crest, with a small bend across the
    lock. Both reflections travel with a posed head.
    """

    def node(kind, label, x, y, *values, **props):
        n = tree.nodes.new("ShaderNode" + kind)
        n.label = n.name = label
        n.location = (x, y)
        for prop, value in props.items():
            setattr(n, prop, value)
        for i, value in enumerate(values):
            if isinstance(value, (float, int, tuple)):
                n.inputs[i].default_value = value
            else:
                tree.links.new(value, n.inputs[i])
        return n

    def ramp(label, x, y, field, stops):
        n = node("ValToRGB", label, x, y, field)
        curve = n.color_ramp
        curve.elements.remove(curve.elements[-1])
        for i, (pos, value) in enumerate(stops):
            e = curve.elements.new(pos) if i else curve.elements[0]
            e.position = pos
            e.color = (value, value, value, 1)
        return n.outputs[0]

    grain = node("TexNoise", "Striation", -1730, -600, comb)
    grain.inputs["Scale"].default_value = 0.62
    grain.inputs["Detail"].default_value = 1.0
    along = node("SeparateXYZ", "Lock distance", -1730, -380, comb).outputs["Z"]
    offset = node(
        "Math",
        "Break the ribbon",
        -1510,
        -660,
        grain.outputs["Fac"],
        0.42,
        -0.21,
        operation="MULTIPLY_ADD",
    )
    u = node("Math", "Reflected distance", -1280, -400, along, offset.outputs[0], operation="ADD")
    # Blender clamps colour ramp stops to [0, 1]. Fit both peaks in that interval.
    normalized = node(
        "Math", "Band coordinate", -1210, -720, u.outputs[0], 0.5, operation="MULTIPLY"
    )
    band = ramp(
        "Silk band",
        -1050,
        -410,
        normalized.outputs[0],
        [
            (0.209, 0.0),
            (0.245, 0.16),
            (0.266, 0.02),
            (0.307, 1.0),
            (0.326, 0.84),
            (0.375, 0.0),
            (0.71, 0.0),
            (0.78, 0.15),
            (0.84, 0.0),
        ],
    )
    edge = node("LayerWeight", "Face of lock", -1490, -1040).outputs["Facing"]
    mask = ramp(
        "Silk contour", -1280, -930, edge, [(0.0, 1.0), (0.47, 0.88), (0.74, 0.52), (0.95, 0.18)]
    )
    shadow = node("MixRGB", "Contour tint", -962, -909, 1.0, base, mask, blend_type="MULTIPLY")
    spec = node("Math", "Glint mask", -697, -494, band, mask, operation="MULTIPLY")
    gain = node(
        "Math", "Highlight strength", -487, -506, spec.outputs[0], strength, operation="MULTIPLY"
    )
    result = node(
        "MixRGB",
        "Soft reflection",
        -236,
        -497,
        gain.outputs[0],
        shadow.outputs[0],
        (0.975, 0.907, 0.95, 1.0),
    )
    return result.outputs[0]


def store_locks(locks: list[Lock], rig, unit: float) -> None:
    """Keep the original sparse control polygons with their baked surface.

    They are deliberately separate from Scalp (the dense hair curves).
    Artists can edit this non-rendering object and refit another actor with
    read_locks. The baked portrait mesh itself is independent of these edits.
    """
    import json

    import bpy

    curves = bpy.data.curves.new("Swept locks", "CURVE")
    curves.dimensions = "3D"
    obj = bpy.data.objects.new("Swept locks", curves)
    bpy.context.collection.objects.link(obj)
    obj.parent = rig
    obj.parent_type = "BONE"
    obj.parent_bone = "head"
    bone = rig.data.bones["head"]
    world = bone.matrix_local.copy()
    world.translation = bone.tail_local
    obj.matrix_parent_inverse = world.inverted()
    obj.hide_render = True
    obj.hide_set(True)
    curves["portrait_unit"] = unit
    profiles = []
    for lock in locks:
        spline = curves.splines.new("POLY")
        spline.points.add(len(lock.path) - 1)
        for p, (x, y, z, w) in zip(spline.points, portrait_path(lock), strict=True):
            p.co = (x * unit, y * unit, z * unit, 1.0)
            p.radius = w * unit
        profiles.append((lock.name, lock.value, lock.depth, lock.sheen, lock.side))
    curves["profiles"] = json.dumps(profiles, ensure_ascii=False)


def read_locks(curves) -> list[Lock]:
    """Read normalized paths from an appended Blender curve data-block."""
    import json

    unit = curves["portrait_unit"]
    result = []
    for sp, profile in zip(curves.splines, json.loads(curves["profiles"]), strict=True):
        path = [
            (
                (p.co.x / unit) / 12.86,
                (p.co.y / unit + 0.24) / 10.48,
                (p.co.z / unit - 86) / 13.0,
                p.radius / unit / 12.88,
            )
            for p in sp.points
        ]
        result.append(Lock(profile[0], path, *profile[1:]))
    return result
