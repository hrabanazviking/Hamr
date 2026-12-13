"""Hybrid Tsubaki groom. Sample the same surfaces used by the lightweight avatar."""

import bpy
import numpy as np

from hamr.scripts import groom_nodes


def hair_material(name, options, color, pigment):
    mat = bpy.data.materials.new(name)
    if bpy.app.version < (5, 0, 0):
        mat.use_nodes = True
    tree = mat.node_tree
    tree.nodes.remove(tree.nodes["Principled BSDF"])
    hair = tree.nodes.new("ShaderNodeBsdfHairPrincipled")
    hair.model = "HUANG"
    hair.parametrization = "MELANIN"
    hair.inputs["Melanin"].default_value = pigment
    hair.inputs["Melanin Redness"].default_value = 0.25
    hair.inputs["Roughness"].default_value = options["roughness"]
    hair.inputs["IOR"].default_value = options["ior"]
    hair.inputs["Aspect Ratio"].default_value = 0.92
    hair.inputs["Random Color"].default_value = 0.1
    if np.ndim(color) == 2:
        info = tree.nodes.new("ShaderNodeHairInfo")
        info.location = (-560, 0)
        ramp = tree.nodes.new("ShaderNodeValToRGB")
        ramp.location = (-340, 0)
        ramp.color_ramp.elements.new(0.5)
        for stop, rgb in zip(ramp.color_ramp.elements, color, strict=True):
            stop.color = (*rgb, 1)
        tree.links.new(info.outputs["Intercept"], ramp.inputs[0])
        tree.links.new(ramp.outputs[0], hair.inputs["Tint"])
        mat.diffuse_color = (*color[1], 1)
    else:
        mat.diffuse_color = (*color, 1)
        hair.inputs["Tint"].default_value = mat.diffuse_color
    tree.links.new(hair.outputs[0], tree.nodes["Material Output"].inputs["Surface"])
    return mat


def attribute(data, name, kind, domain, values):
    attr = data.attributes.get(name) or data.attributes.new(name, kind, domain)
    dtype = np.int32 if kind == "INT" else np.float32
    field = "vector" if kind == "FLOAT_VECTOR" else "value"
    attr.data.foreach_set(field, np.ascontiguousarray(values, dtype=dtype).ravel())


def sample_grid(grid, row, column):
    """Sample the two triangles of each wrapped surface quad in one NumPy batch."""
    i = np.minimum(row.astype(int), len(grid) - 2)
    j = column.astype(int)
    k = (j + 1) % grid.shape[1]
    u, v = (row - i)[..., None], (column - j)[..., None]
    return (
        grid[i, j] * (1 - np.maximum(u, v))
        + grid[i + 1, k] * np.minimum(u, v)
        + grid[i + 1, j] * np.maximum(u - v, 0)
        + grid[i, k] * np.maximum(v - u, 0)
    )


class PortraitGroom:
    def __init__(self, options, unit):
        self.options = options
        self.unit = unit
        self.rng = np.random.default_rng(options["seed"])
        self.locks = []
        self.lash_style = None
        self.lids = {}
        self.sampled_eyes = set()
        self.lid_starts = {}
        self.brows = {}

    def curves(self, name, xyz, material, root, tip, bone="head"):
        """One allocation and one contiguous write per attribute, independent of count."""
        count, steps, _ = xyz.shape
        data = bpy.data.hair_curves.new(name)
        data.add_curves([steps] * count)
        data.position_data.foreach_set("vector", np.ascontiguousarray(xyz, np.float32).ravel())
        radii = np.broadcast_to(np.linspace(root, tip, steps), (count, steps))
        attribute(data, "radius", "FLOAT", "POINT", radii)
        data.materials.append(material)
        obj = bpy.data.objects.new(name, data)
        self.collection.objects.link(obj)
        obj.parent = self.rig
        obj.parent_type = "BONE"
        obj.parent_bone = bone
        parent = self.rig.data.bones[bone]
        transform = parent.matrix_local.copy()
        transform.translation = parent.tail_local
        obj.matrix_parent_inverse = transform.inverted()
        return obj

    def guides(self, count, loose=False):
        """Follow lock contours, clustering adjacent strands toward shared tips."""
        rng = self.rng
        opt = self.options
        weights = np.array([width for _, width in self.locks])
        minimum = 0 if loose else 1
        edges = np.rint(weights.cumsum() / weights.sum() * (count - minimum * len(weights)))
        sizes = np.diff(edges.astype(int), prepend=0) + minimum
        u = np.linspace(0, 1, opt["points"])
        guides = np.empty((count, len(u), 3), np.float32)
        ids = np.repeat(np.arange(len(sizes)), sizes)
        start = 0
        for (grid, _), n in zip(self.locks, sizes, strict=True):
            if not n:
                continue
            sides = grid.shape[1]
            # Stratify roots around the section so sparse guides leave no bald bands.
            angle = (np.arange(n)[:, None] + rng.uniform(0.1, 0.9, (n, 1))) * (sides / n)
            phase = rng.uniform(0, 2 * np.pi, (n, 1))
            clump = (np.round(angle) - angle) * opt["clump_factor"]
            columns = (angle + clump * u + 0.055 * u * np.sin(phase + 9 * u)) % sides
            rows = (len(grid) - 1) * u * rng.uniform(0.91, 1.0, (n, 1))
            shell = sample_grid(grid, rows, columns)
            axis = grid.mean(axis=1)
            i = rows.astype(int)
            center = axis[i] + np.diff(axis, axis=0)[i] * (rows - i)[..., None]
            normal = shell - center
            normal /= np.maximum(np.linalg.norm(normal, axis=-1, keepdims=True), 1e-8)
            wave = np.sin(np.pi * u) * (1 + 0.25 * np.sin(phase + 12 * u))
            gap = rng.uniform(0.00035, 0.0012, (n, 1)) * wave
            if loose:
                gap += rng.uniform(0.001, 0.004, (n, 1)) * (wave + u**3 * 0.4)
            guides[start : start + n] = shell * self.unit + normal * gap[..., None]
            start += n
        order = rng.permutation(count)
        return guides[order], ids[order]

    def scalp(self, material):
        opt = self.options
        loose = round(opt["strand_count"] * opt["flyaway_ratio"])
        xyz, ids = self.guides(opt["guide_count"])
        obj = self.curves("Scalp", xyz, material, opt["root_radius"], opt["tip_radius"])
        attribute(obj.data, "lock", "INT", "CURVE", ids)
        if opt["dynamics"]:
            groom_nodes.dynamics(obj)
        groom_nodes.interpolate(obj, opt, opt["strand_count"] - loose, material)
        if loose:
            xyz, _ = self.guides(loose, loose=True)
            self.curves("Flyaways", xyz, material, opt["root_radius"] * 0.65, opt["tip_radius"])

        # Short curls roll back from the actual lower edge of the cap.
        col = self.rng.normal(0, 3.2, (650, 1)).clip(-6, 6) % self.cap.shape[1]
        u = np.linspace(0, 1, 12)
        row = self.rng.uniform(0.4, 1.6, col.shape) * u
        curl = np.sign(np.sin(col * np.pi / 20)) * (0.7 * u**2 - 0.17 * u)
        hairline = sample_grid(self.cap, row, (col + curl) % self.cap.shape[1])
        hairline[..., 1] -= 0.06 * np.sin(np.pi * u)
        self.curves("Baby hair", hairline * self.unit, material, 0.000021, 0.000003)

    def lashes(self, side, material, portrait):
        sign, t, upper, lower = self.lids[side]
        u = np.linspace(0, 1, 12)
        poses, indices, fractions = [], [], []
        for lid, kind in ((upper, "upper"), (lower, "lower")):
            n = self.options[kind + "_count_per_eye"]
            limit = self.options["max_" + kind + "_length"]
            if self.lash_style:
                n = max(1, round(n * self.lash_style["density"]))
                limit *= self.lash_style["length"]
            # Neighbouring lashes converge into small fans before the tips split.
            fans = 12 if kind == "upper" else 9
            v = (np.arange(n)[:, None] + self.rng.random((n, 1))) * (fans / n)
            local = (v % 1) - 0.5
            start = -0.62 if kind == "upper" else 0.06
            a = start + (0.96 - start) * (v - 0.61 * local) / fans
            idx = np.searchsorted(t, a)
            f = (a - t[idx - 1]) / (t[idx] - t[idx - 1])
            mat = "Lashes" if kind == "upper" else "Brow"
            indices.append(self.lid_starts[side, mat] + idx - 1)
            fractions.append(f)
            row = lid[0][1]
            roots = row[idx - 1] * (1 - f[..., None]) + row[idx] * f[..., None]
            fullness = 1 - 0.47 * (a - 0.64) ** 2 if kind == "upper" else 0.23 + 0.39 * a
            length = limit * fullness * self.rng.uniform(0.8, 1, a.shape)
            fan = 0.51 + 0.63 * a + self.rng.normal(0, 0.04, a.shape)
            if self.lash_style:
                fan *= self.lash_style["direction"]
            lift = self.rng.uniform(0.54, 0.82, a.shape) * u**2 + 0.19 * u
            dz = np.stack(
                (-lift, -0.8 * lift) if kind == "lower" else (lift, 0.64 * lift - 0.9 * u)
            )
            dx = sign * (fan * (0.42 * u + 0.58 * u**2) + local * (0.33 * u**2 - 0.4 * u))
            dy = -(1.25 * u - 0.65 * u**2)
            offset = np.stack(np.broadcast_arrays(dx, dy, dz), axis=-1)
            arc = np.linalg.norm(np.diff(offset, axis=2), axis=-1).sum(axis=2)
            poses.append(roots * self.unit + offset * (length.ravel() / arc)[..., None, None])
        opened, closed = np.concatenate(poses, axis=1)
        obj = self.curves("Lashes." + side, opened, material, 0.00006, 0.000007, side + "Eye")
        if self.lash_style:
            radius = 0.00006 * (0.02 + 0.98 * (1 - u) ** self.lash_style["taper"])
            attribute(obj.data, "radius", "FLOAT", "POINT", np.tile(radius, len(opened)))
        attribute(obj.data, "closed_delta", "FLOAT_VECTOR", "POINT", closed - opened)
        attribute(obj.data, "lid_vertex", "INT", "CURVE", np.concatenate(indices))
        attribute(obj.data, "lid_fraction", "FLOAT", "CURVE", np.concatenate(fractions))
        attribute(obj.data, "open_root", "FLOAT_VECTOR", "CURVE", opened[:, 0])
        groom_nodes.blink(obj, portrait, side)

    def facial_hair(self, portrait):
        opt = self.options
        lashes = hair_material("Lash fibres", opt, (0.22, 0.08, 0.12), 0.74)
        brow = hair_material("Brow fibres", opt, (0.45, 0.21, 0.29), 0.36)
        u = np.linspace(0, 1, 10)
        for side, grid in self.brows.items():
            if side not in self.sampled_eyes:
                self.lashes(side, lashes, portrait)
            r = self.rng.uniform(0.0, 11.5, (280, 1))
            row = r + (0.45 + r * 0.1) * u
            column = (self.rng.uniform(-1.95, 0.3, r.shape) + (2 - r * 0.1) * u) % 8
            xyz = sample_grid(grid, row, column) * self.unit
            xyz[..., 1] -= 0.00048 * np.sin(2.3 * u)
            self.curves("Brow." + side, xyz, brow, 0.00004, 0.000004)

        fuzz = hair_material("Vellus", opt, (0.97, 0.85, 0.74), 0.01)
        row = self.rng.uniform(3, 48, 12000)
        col = self.rng.uniform(3, 33, row.shape)
        roots = sample_grid(self.skin, row, col)
        x, _, z = roots.T
        mask = ((z < 91.25) | (z > 93.9)) & ((abs(x) > 1.6) | (z < 87.7) | (z > 93.9))
        roots = roots[mask]
        direction = roots - (0, 0.2, 93)
        direction /= np.linalg.norm(direction, axis=1, keepdims=True)
        u = np.linspace(0, 1, 5)[None, :, None]
        length = self.rng.uniform(0.0003, 0.0012, (len(roots), 1, 1))
        growth = direction[:, None] * (u - 0.45 * u**2) + (0, 0, -0.55) * u**2
        self.curves(
            "Peach fuzz", roots[:, None] * self.unit + length * growth, fuzz, 0.000009, 0.000001
        )

    def build(self, portrait, colors, scene):
        self.rig = portrait.parent
        self.collection = bpy.data.collections.new("Groom")
        scene.collection.children.link(self.collection)
        opt = self.options
        self.scalp(hair_material("Hair fibres", opt, colors, opt["melanin"]))
        self.facial_hair(portrait)
        scene.cycles_curves.shape = "THICK"
        scene.cycles.use_adaptive_sampling = True
        scene.cycles.adaptive_threshold = 0.008
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
        scene.cycles.max_bounces = 12
        scene.cycles.samples = opt["samples"]
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
        scene.view_settings.exposure = 0.82
        scene.render.resolution_x = 1920
        scene.render.resolution_y = 1080
        scene.camera.data.ortho_scale *= 1920 / 1080
        scene.render.use_motion_blur = opt["dynamics"]
