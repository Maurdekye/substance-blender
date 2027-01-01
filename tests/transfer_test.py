"""Verify material routing for a stored UV fill. A miss must not switch slots."""
import json
from pathlib import Path
import sys
import bpy
import numpy as np

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph,projection
addon.register()
bpy.ops.wm.read_factory_settings(use_empty=True)
mesh=bpy.data.meshes.new("Split")
mesh.from_pydata([(0,0,0),(1,0,0),(1,1,0),(0,1,0),(2,0,0),(2,1,0)],[],
                 [(0,1,2,3),(1,4,5,2)])
uv=mesh.uv_layers.new()
uv.uv.foreach_set("vector",np.array([0,0,.5,0,.5,1,0,1,.5,0,1,0,1,1,.5,1],np.float32))
obj=bpy.data.objects.new("Test",mesh)
bpy.context.collection.objects.link(obj)
obj.select_set(True)
bpy.context.view_layer.objects.active=obj
for name in ("Left","Right"):
    mat=bpy.data.materials.new(name)
    mesh.materials.append(mat)
    graph.initialize(mat,{},(.2,.2,.2))
    mat.spp_set=name
    mat.spp_size="256"
mesh.polygons[1].material_index=1
mesh.update()
src,dst=mesh.materials
row=src.spp_source.add()
row.name="Patch"
row.paint_ops=json.dumps([[3,[1.,0.,0.],None,None,[[.25,.6]],0,1]])
assert bpy.ops.spp.transfer_marks(slot=1)=={"CANCELLED"}
assert obj.active_material_index==0 and not dst.spp_layers
row.paint_ops=json.dumps([[3,[1.,0.,0.],None,None,[[.75,.6]],0,1]])
assert bpy.ops.spp.transfer_marks(slot=1)=={"FINISHED"}
assert obj.active_material_index==1 and not src.spp_layers
layer=graph.selected(dst)
a=projection.rgba(layer.paint)
assert a[:,:128,3].max()==0 and a[:,128:,3].min()==1
assert layer.paint.packed_file and src.spp_set in layer.note
addon.unregister()
print("PASS explicit replay on a different material, miss handling and independent artwork")
