"""Numerically check projection, alpha, face selection, saved masks and painting."""
import sys
from pathlib import Path
import bpy
import numpy as np
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph, projection
addon.register()
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_plane_add(size=2)
obj=bpy.context.object
mat=bpy.data.materials.new("Test")
obj.data.materials.append(mat)
graph.initialize(mat,{},(.1,.1,.1))
mat.spp_size="256"
data=np.zeros((32,64,4),np.float32)
data[:,:32]=(1,0,0,1)
data[:,32:]=(0,1,0,.5)
image=graph.packed("Test badge",data,color=True,alpha=True)
mat.spp_stamp=image
assert np.allclose(projection.rgba(image)[2,2],[1,0,0,1])
frame=projection.frame_at((0,0,0),(0,0,1),(0,1,0),1,.5,.25,0)
decal=projection.place(obj,obj.data,frame,"DECAL")
px=projection.rgba(decal.paint)
print("decal samples",px[128,80],px[128,160],px[20,100])
assert np.allclose(px[128,80],[1,0,0,1])
assert np.allclose(px[128,160],[0,1,0,.5],atol=.005)
assert np.count_nonzero(px[:,:,3])==128*64
assert bpy.ops.spp.edit(action="MASK_WHITE")=={"FINISHED"}
stencil=projection.place(obj,obj.data,frame,"LUMA")
mask=projection.rgba(stencil.mask)
assert abs(mask[128,80,0]-.2126)<.005 and abs(mask[128,160,0]-.3576)<.005
assert np.count_nonzero(mask[:,:,0])==128*64
assert bpy.ops.spp.edit(action="BRUSH")=={"FINISHED"}
assert bpy.context.tool_settings.image_paint.canvas==stencil.paint
bpy.ops.spp.edit(action="EXIT")
frame=projection.frame_at((0,0,0),(0,0,1),(0,1,0),1,.5,.25,np.pi/2)
alpha=projection.place(obj,obj.data,frame,"ALPHA")
mask=projection.rgba(alpha.mask)
assert abs(mask[80,128,0]-1)<.005 and abs(mask[160,128,0]-.5)<.005
for center,n in [((0,0,2),(0,0,1)),((0,0,0),(0,0,-1))]:
    frame=projection.frame_at(center,n,(0,1,0),1,.5,.25,0)
    try:
        projection.place(obj,obj.data,frame,"DECAL")
    except ValueError as exc:
        assert "Nothing projected" in str(exc)
    else:
        raise AssertionError("Projector reached a hidden face")
graph.add_layer(mat,"Face mask")
assert bpy.ops.spp.mask_selection()=={"FINISHED"}
assert np.all(projection.rgba(graph.selected(mat).mask)[:,:,0]>.99)
bpy.ops.wm.save_as_mainfile(filepath=str(root/"work"/"projection.blend"),check_existing=False)
bpy.ops.wm.open_mainfile(filepath=str(root/"work"/"projection.blend"))
mat=bpy.context.active_object.active_material
assert len(mat.spp_layers)==4
assert np.array_equal(projection.rgba(mat.spp_layers[3].paint),px)
assert np.array_equal(projection.rgba(mat.spp_layers[1].mask),mask)
addon.unregister()
print("PASS decal, stencil, orientation, depth, face selection, save and reopen")
