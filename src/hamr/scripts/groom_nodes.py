"""Editable, render-density hair and blink modifiers for the portrait groom."""

from pathlib import Path

import bpy


class Modifier:
    def __init__(self, obj, name):
        tree = self.tree = bpy.data.node_groups.new(name, "GeometryNodeTree")
        tree.is_modifier = True
        for direction in ("INPUT", "OUTPUT"):
            tree.interface.new_socket(
                name="Geometry", in_out=direction, socket_type="NodeSocketGeometry"
            )
        self.geometry = self.node("NodeGroupInput", 0, 0).outputs[0]
        obj.modifiers.new(name, "NODES").node_group = tree

    def node(self, kind, x, y, **settings):
        node = self.tree.nodes.new(kind)
        node.location = (x * 215, y * 180)
        for key, value in settings.items():
            setattr(node, key, value)
        return node

    def link(self, output, node, socket=0):
        self.tree.links.new(output, node.inputs[socket])

    def attribute(self, name, dtype, x, y):
        node = self.node("GeometryNodeInputNamedAttribute", x, y, data_type=dtype)
        node.inputs["Name"].default_value = name
        return node.outputs["Attribute"]

    def finish(self, geometry, x):
        self.link(geometry, self.node("NodeGroupOutput", x, 0))


def blink(obj, portrait, side):
    """Sample the posed lid edge for roots. The blink key controls only the curl."""
    keys = portrait.data.shape_keys
    graph = Modifier(obj, "Follow " + side + " lid")
    delta = graph.attribute("closed_delta", "FLOAT_VECTOR", 0, -1)
    scale = graph.node("ShaderNodeVectorMath", 1, -1, operation="SCALE")
    graph.link(delta, scale)
    driver = scale.inputs["Scale"].driver_add("default_value").driver
    driver.type = "AVERAGE"
    target = driver.variables.new().targets[0]
    target.id_type = "KEY"
    target.id = keys
    target.data_path = keys.key_blocks["blink" + side.title()].path_from_id("value")

    node, link = graph.node, graph.link
    surface = node("GeometryNodeObjectInfo", -2, 2, transform_space="RELATIVE")
    surface.inputs["Object"].default_value = portrait
    position = node("GeometryNodeInputPosition", -2, 0)
    index = graph.attribute("lid_vertex", "INT", -2, -1)
    next_index = node("FunctionNodeIntegerMath", -1, -1, operation="ADD")
    link(index, next_index)
    next_index.inputs[1].default_value = 1
    mix = node("ShaderNodeMix", 2, 2, data_type="VECTOR")
    link(graph.attribute("lid_fraction", "FLOAT", 1, 3), mix, "Factor")
    for i, vertex in enumerate((index, next_index.outputs[0])):
        sample = node("GeometryNodeSampleIndex", i, 2, domain="POINT", data_type="FLOAT_VECTOR")
        link(surface.outputs["Geometry"], sample, "Geometry")
        link(position.outputs["Position"], sample, "Value")
        link(vertex, sample, "Index")
        link(sample.outputs["Value"], mix, "A" if i == 0 else "B")
    shift = node("ShaderNodeVectorMath", 3, 2, operation="SUBTRACT")
    link(mix.outputs["Result"], shift)
    link(graph.attribute("open_root", "FLOAT_VECTOR", 2, 0), shift, 1)
    total = node("ShaderNodeVectorMath", 4, 1, operation="ADD")
    link(shift.outputs[0], total)
    link(scale.outputs[0], total, 1)
    move = node("GeometryNodeSetPosition", 5, 0)
    link(graph.geometry, move)
    link(total.outputs[0], move, "Offset")
    graph.finish(move.outputs[0], 6)


def dynamics(obj):
    """Run Blender's bundled solver on the guides before interpolation."""
    path = (
        Path(bpy.utils.system_resource("DATAFILES"))
        / "assets/nodes/geometry_nodes_dynamics_assets.blend"
    )
    if not path.exists():
        raise RuntimeError("Hair Dynamics requires Blender's geometry nodes dynamics assets")
    with bpy.data.libraries.load(str(path), recursive=True) as (source, loaded):
        if "Hair Dynamics" not in source.node_groups:
            raise RuntimeError("Blender installation lacks Hair Dynamics")
        loaded.node_groups = ["Hair Dynamics"]
    group = loaded.node_groups[0]
    for socket in group.interface.items_tree:
        if socket.item_type == "SOCKET" and socket.name == "Mode":
            socket.default_value = "Physics (Experimental)"
    obj.modifiers.new("Hair Dynamics", "NODES").node_group = group


def interpolate(obj, options, count, material):
    """Create a fixed number of children around roots, restricted to the same lock."""
    graph = Modifier(obj, "Interpolate hair by lock")
    node, link = graph.node, graph.link
    index = node("GeometryNodeInputIndex", 0, -3).outputs[0]
    guide = node("FunctionNodeIntegerMath", 1, -3, operation="MODULO")
    link(index, guide)
    guide.inputs[1].default_value = options["guide_count"]
    root = node("FunctionNodeIntegerMath", 2, -2, operation="MULTIPLY")
    link(guide.outputs[0], root)
    root.inputs[1].default_value = options["points"]
    sample = node("GeometryNodeSampleIndex", 3, -1, domain="POINT", data_type="FLOAT_VECTOR")
    link(graph.geometry, sample, "Geometry")
    link(node("GeometryNodeInputPosition", 2, -1).outputs[0], sample, "Value")
    link(root.outputs[0], sample, "Index")

    # Generate only the requested preview density. Keep the first N seeds identical.
    viewport = node("GeometryNodeIsViewport", 3, 2)
    amount = node("GeometryNodeSwitch", 4, 2, input_type="INT")
    link(viewport.outputs[0], amount, "Switch")
    amount.inputs["False"].default_value = count
    amount.inputs["True"].default_value = max(1, round(count * options["viewport_ratio"]))
    jitter = node("FunctionNodeRandomValue", 3, -3, data_type="FLOAT_VECTOR")
    spread = 0.00084 * (1 - 0.7 * options["clump_factor"])
    jitter.inputs["Min"].default_value = (-spread,) * 3
    jitter.inputs["Max"].default_value = (spread,) * 3
    jitter.inputs["Seed"].default_value = options["seed"]
    link(index, jitter, "ID")
    offset = node("ShaderNodeVectorMath", 4, -1, operation="ADD")
    link(sample.outputs["Value"], offset)
    link(jitter.outputs["Value"], offset, 1)
    points = node("GeometryNodePoints", 5, 0)
    link(amount.outputs[0], points, "Count")
    link(offset.outputs[0], points, "Position")
    points.inputs["Radius"].default_value = options["root_radius"]

    lock = graph.attribute("lock", "INT", 3, -5)
    group = node("GeometryNodeSampleIndex", 5, -3, domain="CURVE", data_type="INT")
    link(graph.geometry, group, "Geometry")
    link(lock, group, "Value")
    link(guide.outputs[0], group, "Index")
    hair = node("GeometryNodeInterpolateCurves", 6, 0)
    link(graph.geometry, hair, "Guide Curves")
    link(lock, hair, "Guide Group ID")
    link(points.outputs[0], hair, "Points")
    link(group.outputs["Value"], hair, "Point Group ID")
    hair.inputs["Max Neighbors"].default_value = 2
    taper = node("ShaderNodeMapRange", 7, -2)
    link(node("GeometryNodeSplineParameter", 6, -2).outputs["Factor"], taper, "Value")
    taper.inputs["To Min"].default_value = options["root_radius"]
    taper.inputs["To Max"].default_value = options["tip_radius"]
    profile = node("GeometryNodeSetCurveRadius", 8, 0)
    link(hair.outputs[0], profile)
    link(taper.outputs[0], profile, "Radius")
    assign = node("GeometryNodeSetMaterial", 9, 0)
    link(profile.outputs[0], assign)
    assign.inputs["Material"].default_value = material
    graph.finish(assign.outputs[0], 10)
