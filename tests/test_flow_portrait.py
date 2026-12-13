"""Regression coverage for the opt-in layered, flow-shaded portrait."""

import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from hamr import Spec, SpecValidationError
from hamr.blender_bridge.runner import run_inline_script
from hamr.scripts.flow import layered_locks, section_grid

SPEC = Path(__file__).resolve().parents[1] / "examples/moonrelay-flow.yaml"


def test_directional_requires_layered_and_round_trips(tmp_path):
    spec = Spec.from_yaml(SPEC)
    hair = spec.character.hair
    assert (hair.fringe, hair.finish, hair.bloom) == ("layered", "directional", 0.14)
    assert Spec.from_yaml(spec.to_yaml(tmp_path / "test.yaml")).to_dict() == spec.to_dict()
    for old in ("classic", "swept"):
        h = Spec.from_dict({"hair": {"fringe": old}}).character.hair
        assert (h.finish, h.bloom) == ("standard", 0.0)
    for invalid in [
        {"finish": "directional"},
        {"finish": "glow"},
        {"bloom": 0.1},
        *[
            dict(fringe="layered", finish="directional", bloom=x)
            for x in (True, -0.1, 1.1, "0.5", float("nan"))
        ],
    ]:
        with pytest.raises(SpecValidationError, match="hair"):
            Spec.from_dict({"hair": invalid})


def test_sections_twist_without_moving_the_ends():
    low, high = layered_locks(0), layered_locks(1)
    assert len(low) == len(high) == 30
    for a, b in zip(low, high, strict=True):
        for p, q in zip(a.path, b.path, strict=True):
            assert p[:3] == q[:3] and 0 < p[3] < q[3]
        assert b.path[-1][3] < 0.25 * max(p[3] for p in b.path)
    path = np.zeros((9, 3))
    path[:, 2] = np.arange(len(path))
    angle = 2 * np.pi * np.arange(10) / 10
    grid = path[:, None] + np.stack((np.cos(angle), np.sin(angle), 0 * angle), axis=-1)
    shape = section_grid(path, grid, 0.86)
    assert np.allclose(shape[[0, -1], 0, 1], 0)
    assert abs(shape[4, 0, 1]) > 0.01
    assert np.allclose(shape.mean(1), path)


@pytest.mark.blender
def test_flow_through_cli_and_evaluated_tangents(tmp_path):
    spec = Spec.from_yaml(SPEC)
    paths = []
    for fringe, finish, bloom in [
        ("swept", "standard", 0),
        ("layered", "standard", 0),
        ("layered", "directional", 0),
        ("layered", "directional", 0.14),
    ]:
        hair = spec.character.hair
        hair.fringe, hair.finish, hair.bloom = fringe, finish, bloom
        out = tmp_path / f"case{len(paths)}"
        yaml = spec.to_yaml(out.with_suffix(".yaml"))
        build = subprocess.run(
            [
                sys.executable,
                "-m",
                "hamr.cli",
                "build",
                str(yaml),
                "--base",
                "portrait",
                "-f",
                "blend",
                "-o",
                str(out),
            ],
            capture_output=True,
            text=True,
            timeout=90,
        )
        assert build.returncode == 0, build.stdout + build.stderr
        paths.append(str(out / "tsubaki.blend"))
    result = run_inline_script(f"""
import bpy as b, numpy as np
from mathutils import Quaternion as Q
from hamr.scripts.swept import read_locks
from hamr.scripts.flow import layered_locks

def values(data,attr,n):
    a=np.empty((len(data),n),np.float32)
    data.foreach_get(attr,a.ravel())
    assert np.isfinite(a).all()
    return a

def load(path,case):
    b.ops.wm.open_mainfile(filepath=path,load_ui=False,use_scripts=False)
    s=b.context.scene
    g=s.objects['Scalp']
    assert g.parent_bone=='head' and len(g.data.curves)==320
    fibres=b.data.materials["Hair fibres"].node_tree
    assert any(n.bl_idname=="ShaderNodeBsdfHairPrincipled" and n.model=="HUANG"
               for n in fibres.nodes)
    pts=values(g.data.position_data,'vector',3)
    obj=s.objects['Tsubaki']
    m=obj.data
    xyz=values(m.vertices,'co',3)
    tree=m.materials["Hair"].node_tree
    assert ('Posed tangent' in tree.nodes)==(case>=2)
    assert bool(s.view_layers[0].aovs)==(case==3)
    if case==0:
        assert 'AlongLock' not in m.uv_layers
        return xyz,pts
    paths=read_locks(s.objects["Swept locks"].data)
    for a,c in zip(paths,layered_locks(.68),strict=True):
        assert a.name==c.name and np.allclose(a.path,c.path,atol=1e-6), a.name
    uv=values(m.uv_layers['AlongLock'].uv,'vector',2).reshape(-1,4,2)
    mapped=(uv[:,:,1].max(1)>0)
    assert mapped.sum()>5000
    q=uv[mapped]
    assert np.all(q[:,2,0]>q[:,0,0]) and np.all(q[:,1,1]>q[:,0,1])
    assert np.all(q[:,1,1]-q[:,0,1]<=.25)
    assert np.allclose(q.min((0,1)),0) and np.allclose(q.max((0,1)),1)
    if case>=2:
        assert tree.nodes["Posed tangent"].uv_map=="AlongLock"
        assert tree.nodes["Principled BSDF"].inputs["Tangent"].is_linked
        assert tree.nodes["Filter at distance"].inputs[1].is_linked
        s.render.resolution_x=500
        s.render.resolution_percentage=100
        for scale in (.25,.8):
            s.camera.data.ortho_scale=scale
            s.frame_set(1)
            assert abs(tree.nodes["Projection scale"].outputs[0].default_value-500/scale)<.01
        def tangents():
            b.context.view_layer.update()
            geom=obj.evaluated_get(b.context.evaluated_depsgraph_get()).data
            geom.calc_tangents(uvmap="AlongLock")
            return values(geom.loops,'tangent',3)[np.repeat(mapped,4)]
        before=tangents()
        bone=obj.parent.pose.bones["head"]
        rest=bone.bone.matrix_local.to_quaternion()
        rotation=Q((0,0,1),np.pi/4)
        bone.rotation_mode="QUATERNION"
        bone.rotation_quaternion=rest.inverted()@rotation@rest
        after=tangents()
        expected=before@np.array(rotation.to_matrix()).T
        error=np.linalg.norm(after-expected,axis=1)
        assert np.quantile(error,.99)<.003, np.quantile(error,[.5,.99,1])
        assert np.mean(np.linalg.norm(after-before,axis=1))>.1
    if case==3:
        # Projected occlusion is intentional. A true intersection with the
        # extended outer lash fan on the flower side is a regression.
        from mathutils.bvhtree import BVHTree
        for strength in (0,.25,.5,.75,1):
            for side in ('Left','Right'):
                m.shape_keys.key_blocks['blink'+side].value=strength
            b.context.view_layer.update()
            geom=obj.evaluated_get(b.context.evaluated_depsgraph_get()).data
            vertices=[v.co[:] for v in geom.vertices]
            def surface(label):
                idx=geom.materials.find(label)
                assert idx>=0
                faces=[tuple(p.vertices) for p in geom.polygons if p.material_index==idx]
                assert faces
                return BVHTree.FromPolygons(vertices,faces)
            locks=surface("Hair")
            for name in ("Lashes","Iris"):
                assert not locks.overlap(surface(name)), (name,strength)
        effects=getattr(s,"compositor_effects",None)
        group=effects[0].node_group if effects is not None else s.compositing_node_group
        nodes=group.nodes
        assert any(o.is_linked for o in nodes["Only visible hair"].outputs)
        assert nodes["Combined"].inputs[0].is_linked
        assert tree.nodes["Lock light"].inputs["Color"].is_linked
        assert tuple(tree.nodes["Lock coverage"].inputs["Color"].default_value)==(1,1,1,1)
    return xyz,pts
old,layered,directional,glow=[load(p,i) for i,p in enumerate({paths!r})]
assert not np.array_equal(old[1],layered[1]), 'guide paths unchanged'
for i in (0,1):
    assert np.array_equal(layered[i],directional[i]) and np.array_equal(directional[i],glow[i])
print("FLOW_OK")
""")
    assert result.success and "FLOW_OK" in result.stdout, result.stdout + result.stderr
