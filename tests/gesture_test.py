"""Real Blender line strokes, angle snapping and independent local brush falloff."""
from pathlib import Path
import sys
import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
import io_scene_spp as addon
from io_scene_spp import gestures, graph, projection

addon.register()
c = bpy.context
ob = c.active_object
assert bpy.ops.spp.new_material() == {"FINISHED"}
mat = ob.active_material
mat.spp_size = "256"
area = next(a for a in c.screen.areas if a.type == "VIEW_3D")
region = next(r for r in area.regions if r.type == "WINDOW")
with c.temp_override(area=area, region=region):
    assert bpy.ops.spp.add(kind="PAINT") == {"FINISHED"}
    s = c.tool_settings.image_paint
    prefs = s.unified_paint_settings
    prefs.use_unified_size = True
    prefs.size = 11
    prefs.use_unified_strength = True
    prefs.strength = 1.
    prefs.use_unified_color = True
    prefs.color = (1, 0, .2)
    c.view_layer.update()
    bpy.ops.ed.undo_push(message="Begin test")
    a = (region.width/2-40, region.height/2)
    b = (region.width/2+40, region.height/2+4)
    assert not gestures.line_click(c, a)
    assert gestures.line_click(c, b, True)
    p = gestures._last[gestures.anchor_key(c)]
    assert abs(p[1]-a[1]) < .0001 and np.linalg.norm(np.subtract(p,b)) < 6
    ink = projection.rgba(s.canvas)[:, :, 3]
    assert np.count_nonzero(ink) > 8
    assert gestures.line_click(c, (p[0], p[1]+35))
    assert (projection.rgba(s.canvas)[:, :, 3] > ink).any()
    old = s.brush
    old_curve = gestures.curve_state(old)
    copy = gestures.owned(c, old)
    assert copy != old and not copy.library
    gestures.hardness(copy, .55)
    assert abs(gestures.curve_state(copy)[1][1][0][0]-.55) < 1e-5
    assert gestures.curve_state(old) == old_curve
    gestures.set_curve(copy, *old_curve)
    assert gestures.curve_state(copy) == old_curve
    assert bpy.ops.spp.add(kind="BLACK") == {"FINISHED"}
    assert not gestures.line_click(c, b)
    assert projection.rgba(s.canvas)[:, :, 0].max() == 0
    bpy.ops.spp.edit(action="EXIT")
addon.unregister()
assert not gestures._last
print("PASS line strokes, snapping, anchor reset and independent brush falloff")
