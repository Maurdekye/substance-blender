"""Run Blender's native paint stroke operator on the layer selected by the panel."""
from pathlib import Path
import sys,bpy,numpy as np
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph,projection
addon.register()
obj=bpy.context.object
mat=bpy.data.materials.new("Canvas")
obj.data.materials.clear()
obj.data.materials.append(mat)
graph.initialize(mat,{},(.1,.1,.1))
mat.spp_size="256"
bpy.ops.spp.edit(action='PAINT')
bpy.ops.spp.edit(action='BRUSH')
canvas=mat.spp_layers[0].paint
area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D')
region=next(r for r in area.regions if r.type=='WINDOW')
with bpy.context.temp_override(area=area,region=region):
    print('mode',bpy.context.mode,area.type,region.width,region.height,bpy.ops.paint.image_paint.poll(),flush=True)
    bpy.ops.ed.undo_push(message='Begin tests')
    bpy.context.view_layer.update()
    prefs=bpy.context.tool_settings.image_paint.unified_paint_settings
    prefs.use_unified_color=True
    prefs.color=(1,0,0)
    brush=bpy.context.tool_settings.image_paint.brush
    brush.color=(1,0,0)
    stroke=[dict(name='test',mouse=(region.width/2+i,region.height/2),
                 mouse_event=(region.width/2+i,region.height/2),
                 pressure=1.0,size=24,location=(0,0,0),x_tilt=0,y_tilt=0,
                 time=i/60.0,is_start=i==0) for i in range(0,40,2)]
    print(bpy.ops.paint.image_paint(stroke=stroke))
    px=projection.rgba(canvas)
    print('coverage',np.count_nonzero(px[:,:,3]),px.max((0,1)))
    assert px[:,:,3].max()>.3 and px[:,:,0].max()>.3
    bpy.ops.spp.edit(action='EXIT')
    bpy.ops.spp.edit(action='MASK_BLACK')
    bpy.ops.spp.edit(action='MASK')
    mask=mat.spp_layers[0].mask
    prefs.color=(1,1,1)
    assert bpy.ops.paint.image_paint(stroke=stroke)=={'FINISHED'}
    values=projection.rgba(mask)
    assert values[:,:,0].max()>.3 and values[:,:,0].min()==0
    assert np.array_equal(projection.rgba(canvas),px)
    print('mask coverage',np.count_nonzero(values[:,:,0]))
bpy.ops.spp.edit(action='EXIT')
bpy.ops.spp.edit(action='SAVE')
bpy.ops.wm.save_as_mainfile(filepath=str(root/'work'/'stroke.blend'),check_existing=False)
bpy.ops.wm.open_mainfile(filepath=str(root/'work'/'stroke.blend'))
layer=bpy.context.active_object.active_material.spp_layers[0]
assert np.allclose(projection.rgba(layer.paint),px,atol=.005)
assert np.allclose(projection.rgba(layer.mask),values,atol=.005)
addon.unregister()
print("PASS native paint and mask strokes, independent canvas, pack and reload")
