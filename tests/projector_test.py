"""Check transforming a projector object, retaining a backup and editing after reload."""
import sys
from pathlib import Path
import bpy
import numpy as np

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph,projection,projectors
addon.register()
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version=0
bpy.ops.mesh.primitive_plane_add(size=2)
obj=bpy.context.object
obj.location=(1,2,3)
obj.rotation_euler=(.3,.4,.5)
obj.scale=(2,2,2)
mat=bpy.data.materials.new("Jacket")
obj.data.materials.append(mat)
graph.initialize(mat,{},(.1,.1,.1))
mat.spp_size="256"
mat.spp_stamp=graph.packed("Logo",np.ones((16,32,4),np.float32),color=True,alpha=True)
control=bpy.ops.spp.projector
for mode in ("DECAL","ALPHA","LUMA"):
    frame=projection.frame_at((0,0,0),(0,0,1),(0,1,0),.5,.25,.1,.0)
    layer=projection.place(obj,obj.data,frame,mode)
    layer.opacity=.8
    stamp=layer.stamp
    original=layer.paint if mode=="DECAL" else layer.mask
    before=projection.rgba(original)
    context=bpy.context
    context.view_layer.update()
    assert control(action="EDIT")=={"FINISHED"}
    handle=context.active_object
    assert handle.type=="EMPTY" and handle.parent==obj and projectors.find(handle)
    assert np.allclose(handle.scale,(.5,.25,.1))
    handle.location.x=.45
    assert control(action="RESET")=={"FINISHED"} and abs(handle.location.x)<1e-6
    handle.location.x=.5
    handle.scale.x=.25
    handle.rotation_euler.z=np.pi/2
    context.view_layer.update()
    assert control(action="APPLY")=={"FINISHED"}
    assert context.active_object==obj and handle.hide_get()
    layer,old=mat.spp_layers[:2]
    assert old.projector is None and not old.visible and layer.projector==handle
    assert layer.visible and abs(layer.opacity-.8)<1e-5 and layer.stamp==stamp
    copy=layer.paint if mode=="DECAL" else layer.mask
    component=3 if mode=="DECAL" else 0
    pixels=projection.rgba(copy)[:,:,component]
    assert original!=copy and np.array_equal(projection.rgba(original),before)
    assert pixels[128,192]>.98 and pixels[128,128]<.01 and pixels[128,170]<.01
    assert control(action="EDIT")=={"FINISHED"} and context.active_object==handle
    assert control(action="EXIT")=={"FINISHED"} and context.active_object==obj

fp=str(root/"work"/"projector.blend")
bpy.ops.wm.save_as_mainfile(filepath=fp,check_existing=False)
bpy.ops.wm.open_mainfile(filepath=fp)
obj=bpy.context.active_object
mat=obj.active_material
assert mat.spp_layers[0].stamp.packed_file and len(mat.spp_layers)==6
assert control(action="EDIT")=={"FINISHED"}
handle=bpy.context.active_object
assert projectors.find(handle)[0]==obj
assert control(action="RESET")=={"FINISHED"}
assert np.allclose(handle.location,(.5,0,0),atol=1e-5)
assert control(action="EXIT")=={"FINISHED"}
addon.unregister()
print("PASS transform, reset, independent projection, original pixels, persistence")
