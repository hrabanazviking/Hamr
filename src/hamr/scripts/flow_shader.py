"""Directional mesh treatment for Blender portrait builds. No edits to fibre BSDFs."""

import bpy

from hamr.scripts.flow import UV

LIGHT = "Lock light"
COVER = "Lock coverage"


def link(tree, value, dest):
    if isinstance(value, bpy.types.NodeSocket):
        tree.links.new(value, dest)
    else:
        dest.default_value = value


def node(tree, kind, label, x, y, *values, **props):
    n = tree.nodes.new(kind)
    n.label = n.name = label
    n.location = (x * 214, y * 256)
    for k, v in props.items():
        setattr(n, k, v)
    for dest, value in zip((i for i in n.inputs if i.enabled), values, strict=False):
        link(tree, value, dest)
    return n


def footprint(tree, scene):
    """Track the active camera and image width, including orthographic zoom."""
    value = node(tree, "ShaderNodeValue", "Projection scale", -10, -4)
    driver = value.outputs[0].driver_add("default_value").driver
    for key, path in (
        ("res", "render.resolution_x"),
        ("pct", "render.resolution_percentage"),
        ("ortho", "camera.data.ortho_scale"),
        ("kind", "camera.data.type"),
        ("lens", "camera.data.lens"),
        ("sensor", "camera.data.sensor_width"),
    ):
        var = driver.variables.new()
        var.name = key
        t = var.targets[0]
        t.id_type = "SCENE"
        t.id = scene
        t.data_path = path
    driver.expression = "res*pct*0.01*(1/max(ortho,0.001) if kind==1 else lens/max(sensor,0.001))"
    camera = node(tree, "ShaderNodeCameraData", "Projection", -10, -5)
    ortho = node(tree, "ShaderNodeValue", "Orthographic", -10, -6)
    drv = ortho.outputs[0].driver_add("default_value").driver
    var = drv.variables.new()
    var.name = "kind"
    target = var.targets[0]
    target.id_type = "SCENE"
    target.id = scene
    target.data_path = "camera.data.type"
    drv.expression = "1 if kind==1 else 0"
    depth = node(
        tree,
        "ShaderNodeMix",
        "Effective depth",
        -9,
        -5,
        ortho.outputs[0],
        camera.outputs["View Z Depth"],
        1.0,
        data_type="FLOAT",
    )
    return node(
        tree,
        "ShaderNodeMath",
        "Pixels per metre",
        -8,
        -4,
        value.outputs[0],
        depth.outputs[0],
        operation="DIVIDE",
    ).outputs[0]


def finish(scene, material, hair, stroke_contrast=1, ribbon_light=0):
    """Shape broad values before adding two directional streaks and narrow rim light."""
    satin = hair.get("finish") == "satin"
    tree = material.node_tree
    tree.nodes.clear()

    def make(kind, *args, **kwargs):
        return node(tree, "ShaderNode" + kind, *args, **kwargs)

    def scalar(name, x, y, op, *args, clamp=False):
        return make("Math", name, x, y, *args, operation=op, use_clamp=clamp).outputs[0]

    def dot(name, x, y, a, b):
        return make("VectorMath", name, x, y, a, b, operation="DOT_PRODUCT").outputs["Value"]

    def combine(name, x, y, f, a, b, mode="MULTIPLY"):
        return make("MixRGB", name, x, y, f, a, b, blend_type=mode).outputs[0]

    def ramp(name, x, y, source, stops):
        r = make("ValToRGB", name, x, y, source)
        curve = r.color_ramp
        curve.elements.remove(curve.elements[-1])
        for i, (pos, v) in enumerate(stops):
            stop = curve.elements.new(pos) if i else curve.elements[0]
            stop.position = pos
            stop.color = (v, v, v, 1.0)
        return r.outputs[0]

    # A UV tangent is evaluated *after* armature deformation. Object-space
    # vector attributes alone can leave the highlight pinned in the bind pose.
    tangent = make("Tangent", "Posed tangent", -10, 5, direction_type="UV_MAP", uv_map=UV).outputs[
        0
    ]
    geom = make("NewGeometry", "Shaded face", -10, 4)
    view = geom.outputs["Incoming"]
    normal = geom.outputs["Normal"]
    facing = dot("Facing", -9, 3, normal, view)
    key = (-0.46, -0.62, 0.635)
    half = make("VectorMath", "Eye plus key", -9, 5, view, key, operation="ADD").outputs[0]
    light = make("VectorMath", "Half vector", -8, 5, half, operation="NORMALIZE").outputs[0]
    angle = dot("Silk angle", -7, 5, tangent, light)
    tilt = scalar("Shift across section", -6, 5, "MULTIPLY", angle, 0.053)
    edge = ramp("Ink edge", -8, 3, facing, [(0.0, 0.19), (0.22, 0.39), (0.51, 0.77), (0.86, 1.0)])
    uv = make("UVMap", "Lock arc length", -10, 0, uv_map=UV).outputs[0]
    coords = make("SeparateXYZ", "Along and around", -9, 0, uv)
    profile = make("Attribute", "Section profile", -10, -2, attribute_name="LockProfile").outputs[
        "Vector"
    ]
    w = make("SeparateXYZ", "Width taper phase", -9, -2, profile)
    width = scalar("Local thickness", -8, -2, "MULTIPLY", w.outputs[0], w.outputs[1])
    pixels = scalar("Projected width", -7, -3, "MULTIPLY", footprint(tree, scene), width)
    fade = scalar(
        "Resolve fine strands", -6, -3, "MULTIPLY_ADD", pixels, 0.00128, -0.53, clamp=True
    )

    # Wrap the angular dimension on a circle so there is no seam through a bang.
    rad = scalar("Azimuth", -8, 0, "MULTIPLY", coords.outputs[1], 6.2831853)
    sx = scalar("Around X", -7, 1, "COSINE", rad)
    sy = scalar("Around Y", -7, 0, "SINE", rad)
    z = scalar("Drift", -7, -1, "MULTIPLY_ADD", coords.outputs[0], 0.18, w.outputs[2])
    arc = make("CombineXYZ", "Closed comb", -6, 0, sx, sy, z).outputs[0]
    span = scalar("Lock width", -7, -2, "MULTIPLY_ADD", w.outputs[0], 0.84, 0.16)
    arc = make("VectorMath", "Fibre density", -5, 0, arc, span, operation="SCALE").outputs[0]

    def grain(name, x, y, scale):
        n = make("TexNoise", name, x, y, arc)
        n.inputs["Scale"].default_value = scale
        n.inputs["Detail"].default_value = 0.3
        n.inputs["Roughness"].default_value = 0.32
        return n.outputs["Fac"]

    broad = grain("Clumps", -4, 1, 2.8)
    fine = grain("Individual fibres", -4, -1, 13.7)
    micro = scalar("Fine contrast", -3, -1, "MULTIPLY_ADD", fine, 1.08, -0.54)
    detail = scalar("Filter at distance", -2, -1, "MULTIPLY", micro, fade)
    streaks = scalar("Silk striations", -1, 0, "MULTIPLY_ADD", broad, 0.94, detail)
    # Use the precomputed crown arc as an art-directed centre. Vary the
    # glints with the view while leaving the clumps fixed on the surface.
    comb = make("Attribute", "Reflection field", -5, 4, attribute_name="Comb").outputs["Vector"]
    dist = make("SeparateXYZ", "Band distance", -4, 4, comb).outputs[2]
    broken = scalar("Fragment the band", -1, 2, "MULTIPLY_ADD", streaks, 0.13, -0.061)
    shift = scalar("Optical shift", 0, 3, "ADD", tilt, broken)
    band = scalar("Crossing", 1, 3, "MULTIPLY_ADD", dist, 0.5, shift)
    if satin:
        # Offset the centrelines of neighbouring glints without disturbing the silhouette.
        stagger = scalar("Clump stagger", 0, 6, "MULTIPLY_ADD", w.outputs[2], 0.066, -0.033)
        at = scalar("Staggered arc", 1, 6, "ADD", band, stagger)
        cross = ramp(
            "Satin ribbons",
            2,
            6,
            at,
            [
                (0, 0.0),
                (0.200, 0.0),
                (0.237, 0.28),
                (0.25, 0.09),
                (0.271, 0.06),
                (0.297, 0.95),
                (0.322, 1),
                (0.341, 0.39),
                (0.357, 0.0),
                (0.390, 0.03),
                (0.419, 0.105),
                (0.444, 0),
                (0.686, 0),
                (0.746, 0.17),
                (0.822, 0),
            ],
        )
        lines = ramp(
            "Satin striae",
            0,
            -4,
            streaks,
            [(0.14, 0.37), (0.35, 0.72), (0.42, 0.91), (0.53, 1.05), (0.68, 1.21), (0.76, 1.27)],
        )
        # A few broader paint strokes give the reflection an irregular cut edge.
        broad_stroke = ramp(
            "Clump facets",
            -3,
            1,
            broad,
            [(0.21, 0.47), (0.39, 0.6), (0.418, 0.97), (0.56, 1.0), (0.59, 1.32), (0.76, 1.48)],
        )
        lines = scalar("Layered paint", 1, -4, "MULTIPLY", lines, broad_stroke)
        cutoff = ramp(
            "Broken light",
            1,
            8,
            broad,
            [(0.17, 0.03), (0.34, 0.16), (0.435, 0.46), (0.47, 1.0), (0.62, 1.0), (0.67, 0.65)],
        )
        cross = scalar("Reflected strokes", 3, 6, "MULTIPLY", cross, cutoff)
    else:
        lines = ramp(
            "Strand ink",
            0,
            0,
            streaks,
            [(0.16, 0.4), (0.35, 0.71), (0.465, 0.94), (0.58, 1.14), (0.78, 1.32)],
        )

        cross = ramp(
            "Crest and echo",
            2,
            3,
            band,
            [
                (0.0, 0.0),
                (0.188, 0.0),
                (0.231, 0.23),
                (0.26, 0.035),
                (0.299, 0.89),
                (0.322, 1.0),
                (0.348, 0.19),
                (0.38, 0.0),
                (0.425, 0.08),
                (0.452, 0.0),
                (0.697, 0.0),
                (0.759, 0.17),
                (0.836, 0.0),
            ],
        )
    if ribbon_light:
        # A continuous broad cut across the group. Low-frequency phase follows
        # the actual ribbon section and the highlight field of each lock.
        wave = scalar("Broad scallop", -1, 10, "MULTIPLY_ADD", broad, 0.052, -0.026)
        arc = scalar("Lock light field", 0, 10, "MULTIPLY_ADD", dist, 0.5, wave)
        painted = ramp(
            "Cut silk",
            1,
            10,
            arc,
            [
                (0, 0),
                (0.236, 0),
                (0.25, 0.07),
                (0.264, 0.03),
                (0.27, 0.76),
                (0.295, 1),
                (0.334, 0.85),
                (0.348, 0.018),
                (0.39, 0),
                (0.67, 0),
                (0.71, 0.14),
                (0.746, 0),
            ],
        )
        stroke = scalar("Preserve strokes", 2, 8, "MULTIPLY", cross, 1 - ribbon_light)
        cross = scalar("Ribbon with strokes", 3, 9, "MULTIPLY_ADD", painted, ribbon_light, stroke)
    power = scalar("Band strength", 3, 3, "MULTIPLY", cross, hair["highlight_strength"])
    shine = scalar("Silk sheen", 4, 3, "MULTIPLY", power, edge)
    side = dot("Side light", -7, 4, normal, (0.76, 0.39, 0.52))
    sunset = scalar("Facing the rim", -6, 4, "MULTIPLY_ADD", side, 1.57, -0.44, clamp=True)
    rim = ramp("Rim width", -5, 3, facing, [(0.0, 0.16), (0.12, 0.58), (0.29, 0.16), (0.47, 0.0)])
    glint = scalar("Selective rim", 3, 4, "MULTIPLY", rim, sunset)
    spec = scalar("Reflection", 5, 3, "ADD", glint, shine, clamp=True)

    paint = make("VertexColor", "Authored dye", 0, -2, layer_name="Paint").outputs[0]
    dye = combine("Hair palette", 1, -1, 1.0, paint, tuple(material.diffuse_color))
    shade = combine("Directional ink", 2, -1, 0.98 * stroke_contrast, dye, lines)
    shaped = combine("Lock contour", 3, 0, 0.95, shade, edge)
    violet = combine("Cool reflected shadow", 4, 0, 0.36, shaped, (0.78, 0.65, 0.92, 1.0))
    if satin:
        # A darker base under the lit ridges reads across a wider shot.
        value = ramp(
            "Layer depth",
            3,
            -4,
            make("RGBToBW", "Local value", 2, -4, paint).outputs[0],
            [(0.0, 0.39), (0.26, 0.42), (0.36, 0.63), (0.44, 1), (0.58, 1.19), (0.85, 1.27)],
        )
        violet = combine("Satin depth", 5, -2, 0.36 + 0.52 * stroke_contrast, violet, value)
        violet = combine("Satin dye", 5, -3, 0.47, violet, (1.0, 0.89, 0.88, 1.0))
    reflected = combine(
        "Crest colour",
        6,
        1,
        spec,
        violet,
        (1.95, 1.56, 1.55, 1.0) if satin else (1.04, 0.91, 0.94, 1.0),
        "MIX",
    )
    bsdf = make("BsdfPrincipled", "Principled BSDF", 7, 1)
    for key_name, color in (
        ("Base Color", reflected),
        ("Emission Color", reflected),
        ("Tangent", tangent),
    ):
        link(tree, color, bsdf.inputs[key_name])
    bsdf.inputs["Anisotropic"].default_value = 0.72
    bsdf.inputs["Anisotropic Rotation"].default_value = 0.25
    bsdf.inputs["Roughness"].default_value = 0.44
    bsdf.inputs["Specular IOR Level"].default_value = 0.093 if satin else 0.17
    bsdf.inputs["Emission Strength"].default_value = 0.185
    make("OutputMaterial", "Material Output", 9, 1, bsdf.outputs[0])
    if hair["bloom"] > 0:
        high = scalar("Glint threshold", 6, 4, "MULTIPLY_ADD", spec, 2.25, -0.51, clamp=True)
        bright = combine("Glow colour", 7, 4, 1.0, high, (1.0, 0.84, 0.92, 1.0))
        for name, output, y in [(LIGHT, bright, 4), (COVER, (1.0, 1.0, 1.0, 1.0), 3)]:
            aov = scene.view_layers[0].aovs.add()
            aov.name = name
            aov.type = "COLOR"
            write = make("OutputAOV", name, 8, y, aov_name=name)
            link(tree, output, write.inputs["Color"])
        glow(scene, hair["bloom"])


def glow(scene, strength):
    """Two scales of hair AOV bloom, clipped to visible lock coverage."""
    effects = getattr(scene, "compositor_effects", None)
    if effects is None and not hasattr(scene, "compositing_node_group"):
        raise RuntimeError(
            "Isolated bloom requires Blender 5. Set hair.bloom to 0 for older versions."
        )
    tree = bpy.data.node_groups.new("Hair reflections", "CompositorNodeTree")
    if effects is not None:
        effects.new("Hair reflections").node_group = tree
    else:
        scene.compositing_node_group = tree
    scene.render.compositor_device = "CPU"
    scene.render.use_compositing = True
    tree.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    layer = node(tree, "CompositorNodeRLayers", "Portrait", 0, 1, scene=scene)
    radiance = layer.outputs[LIGHT]

    def rgb(label, x, y, operation, gain, a, b):
        n = node(
            tree, "ShaderNodeMix", label, x, y, gain, a, b, data_type="RGBA", blend_type=operation
        )
        return next(o for o in n.outputs if o.enabled)

    def soften(radius, y):
        n = node(tree, "CompositorNodeBlur", f"Spread {radius} px", 1, y, radiance)
        n.inputs["Size"].default_value = (radius, radius)
        return n.outputs[0]

    blurred = rgb("Near and far", 2, 0, "MIX", 0.28, soften(4, 0), soften(16, -1))
    restricted = rgb("Only visible hair", 3, 0, "MULTIPLY", 1.0, blurred, layer.outputs[COVER])
    output = rgb("Bloom exposure", 4, 1, "ADD", strength, layer.outputs["Image"], restricted)
    node(tree, "NodeGroupOutput", "Combined", 5, 1, output)
