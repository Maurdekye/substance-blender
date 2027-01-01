"""Painter command paths on real Blender tools, including alpha and grayscale erase."""
from pathlib import Path
import sys
import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
import io_scene_spp as addon
from io_scene_spp import graph, tools, shortcuts, workspace, projection, studio

addon.register()
c = bpy.context
ob = c.active_object
assert bpy.ops.spp.new_material() == {"FINISHED"}
mat = ob.active_material
mat.spp_size = "256"
area = next(a for a in c.screen.areas if a.type == "VIEW_3D")
region = next(r for r in area.regions if r.type == "WINDOW")
settings = c.tool_settings.image_paint
prefs = settings.unified_paint_settings

def run(key):
    assert bpy.ops.spp.tool(action=key) == {"FINISHED"}, key


def paint():
    stroke = [dict(name="stroke", mouse=(region.width/2+i, region.height/2),
                   mouse_event=(region.width/2+i, region.height/2), pressure=1., size=28, location=(0,0,0),
                   x_tilt=0, y_tilt=0, time=i/60., is_start=i==0) for i in range(0, 30, 2)]
    c.view_layer.update()
    bpy.ops.ed.undo_push(message="Begin paint test")
    assert bpy.ops.paint.image_paint(stroke=stroke) == {"FINISHED"}


with c.temp_override(area=area, region=region):
    assert shortcuts._keymaps and not bpy.ops.spp.shortcut.poll()
    c.workspace[workspace.MARK] = True
    assert not bpy.ops.spp.shortcut.poll()
    c.window_manager.spp_keys = True
    assert bpy.ops.spp.shortcut.poll()
    del c.workspace[workspace.MARK]
    assert not bpy.ops.spp.shortcut.poll()
    assert bpy.ops.spp.add(kind="PAINT") == {"FINISHED"}
    layer = graph.selected(mat)
    image = layer.paint
    prefs.use_unified_size = True
    prefs.size = 28
    prefs.use_unified_color = True
    prefs.color = (.9, .2, .1)
    prefs.use_unified_strength = True
    prefs.strength = 1
    run("PAINT")
    paint()
    before = projection.rgba(image)[:, :, 3]
    assert before.max() > .5
    run("ERASE")
    assert settings.brush.blend == "ERASE_ALPHA"
    paint()
    after = projection.rgba(image)[:, :, 3]
    assert (before - after).max() > .5
    run("PAINT")
    assert settings.brush.blend != "ERASE_ALPHA"
    for action, kind in (("SMEAR","SMEAR"),("CLONE","CLONE"),("BLUR","SOFTEN"),("BUCKET","FILL"),("PAINT","DRAW")):
        run(action)
        assert settings.brush.image_brush_type == kind, (action, settings.brush.name)
    for key, wanted in (("CHANNEL","color"),("CHANNEL","rough"),("PREVIOUS","color"),
                        ("PREVIOUS","normal"),("MATERIAL","LIT")):
        run(key)
        assert mat.spp_display_channel == wanted
    for name in ("Curvature", "Position"):
        mp = mat.spp_mesh_maps.add()
        mp.name = name
        mp.image = graph.make_image(name, 256, .2)
    run("MESH")
    assert mat.spp_display_channel == "MESH" and mat.spp_mesh_index == 0
    run("MESH_BACK")
    assert mat.node_tree.nodes["SPP mesh preview"].image == mat.spp_mesh_maps[1].image
    run("MATERIAL")
    assert not mat.node_tree.nodes.get("SPP mesh preview")
    assert bpy.ops.spp.add(kind="WHITE") == {"FINISHED"}
    assert settings.canvas == graph.selected(mat).mask
    assert max(prefs.color) < .01
    run("INVERT")
    assert min(prefs.color) > .99
    run("ERASE")
    assert max(prefs.color) < .01 and settings.brush.blend != "ERASE_ALPHA"
    paint()
    mask = projection.rgba(settings.canvas)
    assert mask[:, :, 0].min() < .2 and mask[:, :, 3].min() > .99
    run("PAINT")
    assert min(prefs.color) > .99
    paint()
    assert projection.rgba(settings.canvas)[:, :, 0].min() > mask[:, :, 0].min()
    size = prefs.size
    run("LARGER")
    assert prefs.size > size
    run("SMALLER")
    mirror = settings.use_symmetry_x
    run("MIRROR")
    assert settings.use_symmetry_x != mirror
    lazy = settings.brush.use_smooth_stroke
    run("LAZY")
    assert settings.brush.use_smooth_stroke != lazy
    mat.spp_stamp = graph.make_image("Stamp", 64, .5)
    assert bpy.ops.spp.brush_tip(mode="SCREEN_LUMA") == {"FINISHED"}
    brush = settings.brush
    source = brush.mask_texture
    run("STENCIL")
    assert not brush.mask_texture
    run("STENCIL")
    assert brush.mask_texture == source
    run("STENCIL")
    bpy.ops.spp.edit(action="EXIT")
    assert brush.mask_texture == source
    mat.spp_index = 0
    assert bpy.ops.spp.add(kind="FOLDER") == {"FINISHED"}
    assert bpy.ops.spp.add(kind="FILL") == {"FINISHED"}
    assert mat.spp_index == 1 and graph.selected(mat).depth == 1
    assert bpy.ops.spp.add(kind="MATERIAL") == {"FINISHED"}
    assert mat.spp_index == 1 and graph.selected(mat).depth == 1 and settings.canvas == graph.selected(mat).coverage
    bpy.ops.spp.edit(action="EXIT")
addon.unregister()
assert not shortcuts._keymaps
print("PASS real alpha and grayscale strokes, brushes, channel and mesh views, navigation scope, stencil and folder insertion")
