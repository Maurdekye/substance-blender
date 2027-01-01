"""Exercise reflected UV paint and seam padding across objects with a shared set."""
from pathlib import Path
import sys
import tempfile
import bpy
import numpy as np
import OpenImageIO as oiio

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph,projection,replay,padding

addon.register()
bpy.ops.wm.read_factory_settings(use_empty=True)
mat=bpy.data.materials.new("UV")
graph.initialize(mat,{},(.1,.1,.1))
mat.spp_size="256"
mat.spp_set="Test"
bpy.ops.mesh.primitive_plane_add()
ob=bpy.context.object
ob.data.materials.append(mat)
# In a UV view the stored 3D symmetry matrix maps between islands on the model.
matrix=np.diag([-1.,1.,1.,1.]).ravel().tolist()
target=replay.Target(ob)
tip=dict(kind="ROUND",hard=1.,axes=[1.,1.],spacing=.2,scale=1.,flow=1.,angle=0,follow=False)
cmd=[-1,[.8,.2,.5],None,matrix,[[.25,.5]],.5,1.,tip]
out=replay.replay(target,[cmd],256)
assert out[128,64,3]>.99 and out[128,192,3]>.99 and out[128,128,3]==0
# Make two islands bounding the same gap on separate objects.
for i in range(2):
    if i:
        bpy.ops.mesh.primitive_plane_add()
        bpy.context.object.data.materials.append(mat)
    mesh=bpy.context.object.data
    for loop in mesh.uv_layers.active.uv:
        loop.vector.x=loop.vector.x*.25+(.625 if i else .125)
        loop.vector.y=loop.vector.y*.5+.25
    mesh.update()
area=padding.coverage(bpy.context.scene,mat,256)
assert int(area.sum())==64*128*2
assert area[128,95] and not area[128,96] and area[128,160]
raw=np.zeros((256,256,4),np.float32)
raw[:,:,3]=1
raw[64:192,32:96,0]=1.
raw[64:192,160:224,1]=1.
source=graph.packed("Separated",raw,color=True,alpha=True)
graph.add_layer(mat,"Regions",paint=source)
where=padding.border(area,8)
out=padding.apply(raw.copy(),where)
assert np.array_equal(raw[area],out[area])
assert out[128,103,0]==1 and out[128,104,0]==0
assert out[128,152,1]==1 and out[128,151,1]==0
assert np.allclose(padding.apply(raw[:,:,0].copy(),where),out[:,:,0])
with tempfile.TemporaryDirectory(dir=root/"work") as tmp:
    assert bpy.ops.spp.export_maps(directory=tmp,size="256",mode="COLOR",margin=8)=={"FINISHED"}
    f=oiio.ImageInput.open(str(next(Path(tmp).glob("*/BaseColor.png"))))
    try:
        rgb=f.read_image(format=oiio.FLOAT)
        assert rgb[128,103,0]>.99 and rgb[128,104,0]<.01
        assert rgb[128,152,1]>.99 and rgb[128,151,1]<.01
    finally:
        f.close()
one=np.zeros((10,20),bool)
one[0,0]=True
expanded=padding.apply(one.copy(),padding.border(one,2))
assert expanded[:3,:3].all() and expanded.sum()==9
addon.unregister()
print("PASS UV symmetry, model-wide padding, no wrapping and final exported colors")
