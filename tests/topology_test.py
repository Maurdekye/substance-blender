"""Original polygon selection remains useful even on a triangulated mesh."""
from pathlib import Path
from io import StringIO
import sys

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
import io_scene_spp as addon
from io_scene_spp import graph, importer, topology, slot_tools, pick, replay, scene


def part(x, y):
    vertices = np.array([[0, 0, 0], [.5, 0, 0], [.5, .5, 0], [0, .5, 0],
                         [.5, 1., 0], [0, 1., 0]], dtype=np.float32)
    vertices[:, 0] += x
    vertices[:, 1] += y
    triangles = np.asarray([[0, 1, 2], [0, 2, 3], [2, 4, 5], [2, 5, 3]], np.int32)
    return scene.Surface("Part", 0, vertices, None, [vertices[:, :2], 1. - vertices[:, :2]],
                         triangles, np.array([1, 0, 1, 0]))


a = part(0., 0.)
b = part(.5, 0.)
tri = a.triangles
assert list(topology.polygon_ids(tri, np.array([1, 0, 1, 0]))) == [1, 1, 2, 2]
for flags in (None, [0, 0, 1, 0], [2, 1, 1, 1], [0x900, 0], [1, 1, 1, 1]):
    assert list(topology.polygon_ids(tri, np.asarray(flags) if flags else None)) == [1, 2, 3, 4]
# Winding conflicts and disjoint pairs remain separate.
assert list(topology.polygon_ids(np.array([[0,1,2], [2,0,3], [9,10,11], [12,13,14]]),
                                 np.array([1,0,1,0]))) == [1, 2, 3, 4]
assert topology.boundary(np.array([[0,1,2], [0,2,3], [0,3,4]])) == [0,1,2,3,4]
assert topology.boundary(np.array([[0,1,2], [0,2,3], [5,6,7]])) is None
addon.register()
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version = 0
c = bpy.context
m = bpy.data.materials.new("Mask test")
graph.initialize(m, {}, (.4, .4, .4))
ref = None
for restore in (False, True):
    mesh, slots = importer.geometry_data("Original", [a,b], [m], StringIO(), restore)
    assert len(mesh.polygons) == (4 if restore else 8)
    assert len(mesh.uv_layers) == 2 and len(mesh.loop_triangles) == 8
    assert len(slots) == len(mesh.polygons)
    assert mesh.attributes.get(topology.POLYGON) and mesh.attributes.get(topology.PART)
    ob = bpy.data.objects.new("Original", mesh)
    c.collection.objects.link(ob)
    c.view_layer.objects.active = ob
    masks = {k: pick.mask_for_face(ob, 0, 256, k) for k in ("FACE", "POLYGON", "PART", "OBJECT")}
    assert masks["FACE"].sum() == (16384 if restore else 8256)
    for key, value in (("POLYGON", 16384), ("PART", 32768), ("OBJECT", 65536)):
        assert masks[key].sum() == value, (key, masks[key].sum())
    if ref is None:
        ref = masks["POLYGON"]
    assert np.array_equal(ref, masks["POLYGON"])
    m.spp_recording = slot_tools.snapshot(mesh, 0, "Snapshot")
    target = replay.Target(ob, recorded=True)
    assert len(target.connected(0, 0)) == 2
    assert len(target.connected(0, 1)) == 1
    assert len(target.connected(0, 4)) == 4
    assert len(target.connected(0, 2)) == 8
    saved = replay.replay(target, [[0, [1.,1.,1.], None, None, [[.16,.2]], 0, 1]], 256, 0)
    assert np.array_equal(saved[:, :, 0], ref)
path = str(root / "work" / "topology.blend")
bpy.ops.wm.save_as_mainfile(filepath=path, check_existing=False)
bpy.ops.wm.open_mainfile(filepath=path)
obj = bpy.context.active_object
assert np.array_equal(ref, pick.mask_for_face(obj, 0, 256, "POLYGON"))
assert len(replay.Target(obj, recorded=True).connected(0, 0)) == 2
addon.unregister()
print("PASS polygon groups, quads, UVs, mesh parts, shifted replay snapshot and reload")
