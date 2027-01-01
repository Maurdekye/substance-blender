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
    previous=graph.make_image("User stencil",256,1)
    settings.stencil_image=previous
    settings.invert_stencil=False
    settings.use_stencil_layer=False
    clip=bpy.ops.spp.clip_strokes
    def paint():
        bpy.context.view_layer.update()
        assert bpy.ops.paint.image_paint(stroke=stroke)=={"FINISHED"}
        return projection.rgba(canvas)[:,:,3]
    assert clip(mode="MASK")=={"FINISHED"}
    assert settings.invert_stencil and settings.use_stencil_layer
    assert paint().max()==0
    layer.invert=True
    assert clip(mode="MASK")=={"FINISHED"}
    assert paint().max()>.9
    assert clip(mode="OFF")=={"FINISHED"}
    assert settings.stencil_image==previous and not settings.use_stencil_layer
    assert not settings.invert_stencil
    a=np.ones((256,256,4),np.float32)
    a[:,:,3]=.5
    mat.spp_stamp=graph.packed("Soft",a,color=True,alpha=True)
    bpy.ops.spp.edit(action='PAINT')
    bpy.ops.spp.edit(action='BRUSH')
    canvas=graph.selected(mat).paint
    assert clip(mode="ALPHA")=={"FINISHED"}
    assert .45<paint().max()<.55
    bpy.ops.spp.edit(action="EXIT")
    assert settings.stencil_image==previous and not settings.use_stencil_layer
    assert not settings.invert_stencil and not bpy.context.scene.spp_clip.active
    assert not any(im.get("spp_frozen_mask") for im in bpy.data.images)
addon.unregister()
print("PASS native stroke limits, mask inversion, image alpha and prior stencil restoration")
