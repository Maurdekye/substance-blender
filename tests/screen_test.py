"""Paint with native brush assets and check a recorded pressure curve."""
from pathlib import Path
import sys,bpy,numpy as np
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph,projection,tips,replay
import json
addon.register()
obj=bpy.context.object
mat=bpy.data.materials.new("Canvas")
obj.data.materials.clear()
obj.data.materials.append(mat)
graph.initialize(mat,{},(.1,.1,.1))
mat.spp_size="256"
bpy.ops.spp.edit(action='PAINT')
bpy.ops.spp.edit(action='MASK_BLACK')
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

    settings=bpy.context.tool_settings.image_paint
    layer=mat.spp_layers[0]
    original=settings.brush
    op=bpy.ops.spp.brush_tip
    def dab():
        bpy.context.view_layer.update()
        assert bpy.ops.paint.image_paint(stroke=stroke)=={"FINISHED"}
        rgba=projection.rgba(canvas)
        return rgba[:,:,3].max()
    stamp=np.ones((64,128,4),np.float32)
    stamp[:,:,:3]=0
    stamp[:,:,3]=.85
    mat.spp_stamp=graph.packed("Stencil",stamp,color=True,alpha=True)
    assert op(mode="SCREEN_LUMA")=={"FINISHED"}
    assert dab()==0.
    assert op(mode="SCREEN_ALPHA")=={"FINISHED"}
    screen=settings.brush
    assert screen!=original and not original.mask_texture
    assert screen.mask_texture_slot.mask_map_mode=="STENCIL" and screen.use_secondary_overlay
    assert np.allclose(screen.mask_stencil_pos,[region.width/2,region.height/2])
    assert np.isclose(screen.mask_stencil_dimension[0]/screen.mask_stencil_dimension[1],2.)
    screen.mask_stencil_pos=(36,36)
    screen.mask_stencil_dimension=(32,16)
    screen.mask_texture_slot.angle=.7
    off=dab()
    print("Off",off,flush=True)
    assert off==0.
    assert op(mode="FIT")=={"FINISHED"}
    assert screen.mask_texture_slot.angle==0.
    center=dab()
    print("Center",center,flush=True)
    assert center>.7
    screen.mask_texture_slot.angle=.35
    screen.mask_overlay_alpha=20
    name=screen.name
    assert op(mode="RESTORE")=={"FINISHED"} and settings.brush==original
    bpy.ops.spp.edit(action="EXIT")
path=str(root/"work"/"screen-stencil.blend")
bpy.ops.wm.save_as_mainfile(filepath=path,check_existing=False)
bpy.ops.wm.open_mainfile(filepath=path)
screen=bpy.data.brushes[name]
assert screen.mask_texture.image.packed_file
assert screen.mask_texture_slot.mask_map_mode=="STENCIL" and screen.mask_overlay_alpha==20
assert np.isclose(screen.mask_texture_slot.angle,.35)
addon.unregister()
print("PASS Native screen alpha and brightness, displaced, centered, restored and packed")
