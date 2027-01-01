"""Project in a finite slab. Test hidden faces, blockers and stored Painter boxes."""
import sys
from pathlib import Path
import numpy as np
import bpy
from mathutils import Vector

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import projection,graph,library,replay,projectors

addon.register()
bpy.ops.wm.read_factory_settings(use_empty=True)
mesh=bpy.data.meshes.new("Two sheets")
xyz=[(x,y,z) for z in (0.,.1) for x,y in [(-1,-1),(1,-1),(1,1),(-1,1)]]
mesh.from_pydata(xyz,[],[(0,1,2,3),(4,5,6,7)])
uv=mesh.uv_layers.new()
uv.uv.foreach_set("vector",np.array([0,0,.5,0,.5,1,0,1, .5,0,1,0,1,1,.5,1],np.float32))
mesh.update()
obj=bpy.data.objects.new("Two sheets",mesh)
bpy.context.collection.objects.link(obj)
bpy.context.view_layer.objects.active=obj
obj.select_set(True)
mat=bpy.data.materials.new("Stamp")
mesh.materials.append(mat)
mesh.materials.append(bpy.data.materials.new("Blocker"))
graph.initialize(mat,{},(.25,.25,.25))
mat.spp_size="256"
frame=projection.frame_at((0,0,0),(0,0,1),(0,1,0),2,2,1,0)
stamp=np.ones((32,32,4),np.float32)
stamp[:16,:,0]=.5
stamp[:,16:,1]=0
mat.spp_stamp=graph.packed("Stamp",stamp,True,alpha=True)
both=projection.rasterize(mesh,0,128,stamp,frame,"DECAL","FRONT")
assert both[:,:,3].min()>.99
for mode in ("DECAL","LUMA","ALPHA"):
    visible=projection.rasterize(mesh,0,128,stamp,frame,mode,"VISIBLE")
    channel=3 if mode=="DECAL" else 0
    assert visible[:,:64,channel].max()<.01
    assert visible[:,64:,channel].max()>.95
mesh.polygons[1].material_index=1
mesh.update()
try:
    projection.rasterize(mesh,0,128,stamp,frame,"DECAL","VISIBLE")
    assert False,"A blocker in a different slot was ignored"
except ValueError as exc:
    assert "Nothing projected" in str(exc)
frame=projection.frame_at((0,0,0),(0,0,1),(0,1,0),2,2,.1,0)
visible=projection.rasterize(mesh,0,128,stamp,frame,"DECAL","VISIBLE")
assert visible[:,:64,3].min()>.99
# The projected color input on a reconstructed layer retains a movable box.
row=mat.spp_source.add()
row.name="Projected"
ref=row.inputs.add()
ref.image=mat.spp_stamp
ref.role="Color"
ref.projection=7
ref.opacity=.7
ref.span=(.65,.5,.6)
ref.center=(.1,0,.2)
ref.euler=(1.57079632679,0,0)
ref.depth=.8
mat.spp_rebuild_size="256"
assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
mat.spp_index=1
layer=mat.spp_layers[1]
assert layer.stamp==ref.image and layer.project_faces=="BOTH"
pixels=projection.rgba(layer.paint)
assert .68<pixels[:,:,3].max()<.72
assert bpy.ops.spp.projector(action="EDIT")=={"FINISHED"}
bpy.context.view_layer.update()
assert bpy.ops.spp.projector(action="APPLY")=={"FINISHED"}
after=projection.rgba(mat.spp_layers[1].paint)
assert np.max(abs(after-pixels))<.005,np.max(abs(after-pixels))
assert not mat.spp_layers[2].visible
addon.unregister()
print("PASS first surface, cross-slot blockers, depth limits and imported projection transforms")
