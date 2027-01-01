"""Real Texture Paint selection, set isolation, UV warnings and save/reload."""
from pathlib import Path
import sys
import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
import io_scene_spp as addon
from io_scene_spp import graph, sets, targets, workspace, thumbs

addon.register()
c = bpy.context
ob = c.active_object
ob.data.materials.clear()
original = graph.make_image("Outside canvas", 64)
paint = c.tool_settings.image_paint
paint.mode = "IMAGE"
paint.canvas = original
original_colors = tuple(paint.unified_paint_settings.color)
for i in range(2):
    mat = bpy.data.materials.new(f"Set {i}")
    mat.spp_set = mat.name
    ob.data.materials.append(mat)
    graph.initialize(mat, {}, (.4, .6, .2))
    mat.spp_size = "256"
    graph.add_layer(mat, "Solid")
    graph.add_layer(mat, "First", paint=graph.make_image("P", 256), mask=graph.make_image("M", 256, 1))
    graph.add_layer(mat, "Second", paint=graph.make_image("Q", 256), mask=graph.make_image("N", 256, 0))
    assert thumbs._store in mat.spp_layers[0].paint
for p in ob.data.polygons:
    p.material_index = int(p.index >= 2)
    p.select = p.index in {1, 4}
old = [(f.material_index, f.select) for f in ob.data.polygons]
assert not sets.uv_audit(ob)
uv = ob.data.uv_layers.active
for face in ob.data.polygons:
    if face.material_index == 1:
        for i in face.loop_indices:
            uv.uv[i].vector = (0, 0)
assert sets.uv_audit(ob) == {1} and list(ob["_spp_bad_uv"]) == [1]
ob.active_material_index = 0
a, b = ob.data.materials
assert bpy.ops.spp.target(index=0, part="CONTENT") == {"FINISHED"}
assert c.mode == "PAINT_TEXTURE" and paint.canvas == a.spp_layers[0].paint
assert all(f.select == (f.material_index == 0) for f in ob.data.polygons)
a.spp_index = 1
assert paint.canvas == a.spp_layers[1].paint
assert bpy.ops.spp.target(index=1, part="MASK") == {"FINISHED"}
assert paint.canvas == a.spp_layers[1].mask and a.spp_target == "MASK"
assert max(paint.unified_paint_settings.color) < .01
a.spp_index = 0
assert paint.canvas == a.spp_layers[0].mask
assert min(paint.unified_paint_settings.color) > .99
assert bpy.ops.spp.target(index=0, part="MASK", toggle=True) == {"FINISHED"}
assert not a.spp_layers[0].use_mask
assert bpy.ops.spp.target(index=0, part="MASK", toggle=True) == {"FINISHED"}
assert bpy.ops.spp.target(index=0, part="MASK", preview=True) == {"FINISHED"}
assert a.spp_preview and a.node_tree.nodes.get("SPP mask preview")
assert bpy.ops.spp.target(index=0, part="MASK", preview=True) == {"FINISHED"}
assert not a.spp_preview
a.spp_index = 2
assert paint.canvas is None, "A fill with no image must not leave a previous canvas active"
a.spp_index = 0
assert paint.canvas == a.spp_layers[0].paint and workspace.canvas(c)[1]
assert bpy.ops.spp.texture_set(action="SELECT", slot=1) == {"FINISHED"}
assert ob.active_material == b and paint.canvas == b.spp_layers[0].paint
assert all(f.select == (f.material_index == 1) for f in ob.data.polygons)
ob.spp_set_index = 0
assert ob.active_material == a and paint.canvas == a.spp_layers[0].paint
assert bpy.ops.spp.edit(action="EXIT") == {"FINISHED"}
assert [(f.material_index, f.select) for f in ob.data.polygons] == old
assert not ob.data.use_paint_mask and paint.canvas == original
assert np.allclose(paint.unified_paint_settings.color, original_colors)
def check(n, expected):
    c.view_layer.update()
    geometry = ob.evaluated_get(c.evaluated_depsgraph_get()).data
    assert len(geometry.polygons) == n, len(geometry.polygons)
    assert set(f.material_index for f in geometry.polygons) == expected
    assert [(f.material_index, f.select) for f in ob.data.polygons] == old
    if sets.modifier(ob):
        assert not sets.modifier(ob).show_render
assert bpy.ops.spp.texture_set(action="SOLO") == {"FINISHED"}
check(2, {0})
assert bpy.ops.spp.texture_set(action="SELECT", slot=1) == {"FINISHED"}
check(4, {1})
assert bpy.ops.spp.texture_set(action="SOLO") == {"FINISHED"}
check(6, {0, 1})
assert bpy.ops.spp.texture_set(action="VISIBLE", slot=1) == {"FINISHED"}
check(2, {0})
assert bpy.ops.spp.texture_set(action="SOLO", slot=0) == {"FINISHED"}
check(2, {0})
assert bpy.ops.spp.texture_set(action="SOLO", slot=0) == {"FINISHED"}
check(2, {0})
assert bpy.ops.spp.texture_set(action="ALL") == {"FINISHED"}
check(6, {0, 1})
assert not ob.modifiers and not any(g.get(sets._TAG) for g in bpy.data.node_groups)
assert bpy.ops.spp.target(index=1, part="MASK") == {"FINISHED"}
saved = root / "work" / "target.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(saved), check_existing=False)
bpy.ops.wm.open_mainfile(filepath=str(saved))
ob = c.active_object
assert c.scene.spp_paint.owner == ob
assert c.tool_settings.image_paint.canvas == graph.selected(ob.active_material).mask
assert bpy.ops.spp.edit(action="EXIT") == {"FINISHED"}
assert c.tool_settings.image_paint.canvas and c.tool_settings.image_paint.canvas.name == "Outside canvas"
check(6, {0, 1})
addon.unregister()
print("PASS layer and mask switching, no stale fill target, active faces, texture set solo, UV audit, save/reopen")
