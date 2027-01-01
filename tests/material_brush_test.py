"""Run Blender's native paint stroke operator on the layer selected by the panel."""
from pathlib import Path
import sys,bpy,numpy as np
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph,projection,exporter
addon.register()
obj=bpy.context.object
mat=bpy.data.materials.new("Canvas")
obj.data.materials.clear()
obj.data.materials.append(mat)
graph.initialize(mat,{},(.1,.1,.1))
mat.spp_size="256"

settings=bpy.context.tool_settings.image_paint
prefs=settings.unified_paint_settings
if not addon.unified.per_brush():
    prefs.use_unified_color=False
prefs.color=(.2,.5,.7)
prefs.secondary_color=(.4,.3,.6)
assert bpy.ops.spp.material_strokes(mode="NEW")=={"FINISHED"}
layer=graph.selected(mat)
assert layer.use_color and layer.use_rough and not layer.mask and layer.coverage
assert settings.canvas==layer.coverage and addon.unified.shared(settings,'color') and min(prefs.color)>.99
assert bpy.ops.spp.material_strokes(mode="BLACK")=={"FINISHED"} and max(prefs.color)<.01
assert bpy.ops.spp.material_strokes(mode="WHITE")=={"FINISHED"}
area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D')
region=next(r for r in area.regions if r.type=='WINDOW')
with bpy.context.temp_override(area=area,region=region):
    print('mode',bpy.context.mode,area.type,region.width,region.height,bpy.ops.paint.image_paint.poll(),flush=True)
    bpy.ops.ed.undo_push(message='Begin tests')
    bpy.context.view_layer.update()

    stroke=[dict(name='test',mouse=(region.width/2+i,region.height/2),
                 mouse_event=(region.width/2+i,region.height/2),
                 pressure=1.0,size=24,location=(0,0,0),x_tilt=0,y_tilt=0,
                 time=i/60.0,is_start=i==0) for i in range(0,40,2)]

    assert bpy.ops.paint.image_paint(stroke=stroke)=={"FINISHED"}
pixels=projection.rgba(layer.coverage)
ink=pixels[:,:,0]
assert ink.max()>.3 and ink.min()==0
bpy.ops.spp.edit(action="EXIT")
if not addon.unified.per_brush():
    assert not prefs.use_unified_color
else:
    # With a private brush, toggling mask ink must restore both the switch
    # and the original private color, including a change of paint target.
    brush = settings.brush
    brush.use_unified_color = False
    original = tuple(brush.color)
    assert bpy.ops.spp.material_strokes(mode="PAINT")=={"FINISHED"}
    assert settings.brush==brush and brush.use_unified_color
    bpy.ops.spp.edit(action="EXIT")
    assert not brush.use_unified_color and tuple(brush.color)==original
assert np.allclose(prefs.color,(.2,.5,.7))
assert np.allclose(prefs.secondary_color,(.4,.3,.6))
layer.color=(1.,.1,.1)
layer.use_metal=True
layer.metal=1.
layer.rough=0.
layer.use_height=True
layer.height=.24
def check_maps(expected):
    with exporter.baker(bpy.context,mat,256) as read:
        for key,values in [("metal",expected),("rough",.5*(1-expected)),("height",.24*expected)]:
            difference=np.abs(values-read(key))
            assert difference.max()<.015,(key,difference.max())
        diff=np.abs(read("color")[:,:,0]-(1.055*(.1+.9*expected)**(1/2.4)-.055))
        assert diff.max()<.025,diff.max()
check_maps(ink)
assert bpy.ops.spp.edit(action="MASK_BLACK")=={"FINISHED"}
check_maps(ink*0)
layer.invert=True
check_maps(ink)
assert bpy.ops.spp.edit(action="DUPLICATE")=={"FINISHED"}
assert mat.spp_layers[0].coverage!=mat.spp_layers[1].coverage
assert mat.spp_layers[0].mask!=mat.spp_layers[1].mask
mat.spp_layers[0].visible=False
assert bpy.ops.wm.save_as_mainfile(filepath=str(root/"work"/"brush-layer.blend"),check_existing=False)=={"FINISHED"}
bpy.ops.wm.open_mainfile(filepath=str(root/"work"/"brush-layer.blend"))
mat=bpy.context.active_object.active_material
assert np.allclose(projection.rgba(mat.spp_layers[1].coverage),pixels,atol=.005)
mat.spp_layers[1].use_coverage=False
check_maps(np.ones_like(ink))
mat.spp_layers[1].use_coverage=True
check_maps(ink)
for mode,initial in (("HIDE",1.),("REVEAL",0.)):
    assert bpy.ops.spp.edit(action="FILL")=={"FINISHED"}
    assert bpy.ops.spp.edit(action="MASK_WHITE")=={"FINISHED"}
    mask=graph.selected(mat).mask
    assert bpy.ops.spp.material_strokes(mode=mode)=={"FINISHED"}
    layer=graph.selected(mat)
    assert layer.mask==mask and layer.coverage!=mask
    assert np.allclose(projection.rgba(layer.coverage)[:,:,0], initial)
    settings=bpy.context.tool_settings.image_paint
    assert np.allclose(settings.unified_paint_settings.color,1-initial)
    assert settings.canvas==layer.coverage
    bpy.ops.spp.edit(action="EXIT")
addon.unregister()
print("PASS Native material strokes, four Cycles outputs, independent mask, colors, duplicate, save and reopen")
