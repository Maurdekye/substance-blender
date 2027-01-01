"""Check mask reuse and deterministic ray and surface maps on a UV mesh."""
from pathlib import Path
import sys
import bpy
import numpy as np

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph,mesh_bake,mesh_maps,projection
addon.register()
bpy.ops.wm.read_factory_settings(use_empty=True)
mesh=bpy.data.meshes.new("Plane")
mesh.from_pydata([(x,y,z) for z in (0,.1,-.25) for x,y in [(-1,-1),(1,-1),(1,1),(-1,1)]],
                 [],[(0,1,2,3),(4,5,6,7),(8,11,10,9)])
uv=mesh.uv_layers.new(name="UVMap")
uv.uv.foreach_set("vector",np.tile(np.array([0,0,1,0,1,1,0,1],np.float32),3))
mesh.update()
obj=bpy.data.objects.new("Object",mesh)
bpy.context.collection.objects.link(obj)
bpy.context.view_layer.objects.active=obj
obj.select_set(True)
mat=bpy.data.materials.new("Active")
mesh.materials.append(mat)
mesh.materials.append(bpy.data.materials.new("Other"))
for poly in mesh.polygons[1:]:
    poly.material_index=1
mesh.update()
graph.initialize(mat,{},(.5,.5,.5))
mat.spp_size="256"
maps=mesh_bake.bake(mesh,0,32,{1,2,3,4,5},16,.5)
assert maps[1][16,16,0]<.15,maps[1][16,16]
assert np.allclose(maps[5][16,16,:3],.25,atol=.001)
assert np.allclose(maps[3][16,16,:3],(.5,1,.5))
assert np.allclose(maps[2][:,:,:3],.5)
assert maps[4][2,2,0]<.1 and maps[4][30,30,0]>.9
assert bpy.ops.spp.bake_mesh(size="256",ao=True,thickness=True,samples=4,reach=.5)=={"FINISHED"}
assert len(mat.spp_mesh_maps)==5
for entry in mat.spp_mesh_maps:
    assert entry.image and entry.image.packed_file
use=bpy.ops.spp.use_mesh_map
mat.spp_mesh_index=3
assert use(mode="MASK",field="R")=={"FINISHED"}
layer=graph.selected(mat)
a=projection.rgba(layer.mask)
assert a[10,2,0]<.03 and a[10,253,0]>.97
mat.spp_mesh_index=4
assert use(mode="MASK",field="LUMA",blend="ADD")=={"FINISHED"}
assert layer.masks[0].blend=="ADD"
mat.spp_mesh_index=0
assert use(mode="LAYER")=={"FINISHED"}
assert graph.selected(mat).map_ao!=mat.spp_mesh_maps[0].image
assert graph.selected(mat).map_ao.packed_file and graph.selected(mat).use_ao
a=np.ones((256,256,4),np.float32)
a[:,:128,1:3]=0
mesh_maps.add(mat,0,a,"Test")
assert use(mode="MASK",field="ID",key=(1,0,0),tolerance=.1)=={"FINISHED"}
mask=projection.rgba(graph.selected(mat).mask)
assert mask[0,0,0]>.99 and mask[0,255,0]<.01
assert use(mode="REMOVE")=={"FINISHED"}
fp=str(root/"work"/"map_test.blend")
bpy.ops.wm.save_as_mainfile(filepath=fp,check_existing=False)
bpy.ops.wm.open_mainfile(filepath=fp)
mat=bpy.context.object.active_material
assert len(mat.spp_mesh_maps)==5 and all(item.image.packed_file for item in mat.spp_mesh_maps)
assert np.array_equal(projection.rgba(graph.selected(mat).mask),mask)
addon.unregister()
print("PASS object normals, curvature, AO, thickness, position, channel and ID masks")
