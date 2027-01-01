"""Check flat UV placement, clipping, rotation, backup masks and packed data."""
from pathlib import Path
import sys

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from types import SimpleNamespace
from io_scene_spp import graph, projection, projectors, uv_stamps

addon.register()
c = bpy.context
obj = c.active_object
assert bpy.ops.spp.new_material()=={"FINISHED"}
mat = obj.active_material
mat.spp_size = "256"
image = np.ones((32,64,4),np.float32)
image[:,:32,0] = 0.
image[:,32:,1] = 0.
image[:,:,2] = .3
mat.spp_stamp = graph.packed("Badge",image,color=True,alpha=True)
region = SimpleNamespace(view2d=SimpleNamespace(region_to_view=lambda x,y:(x/256,y/256)))
def draw(x,y,width=.5,angle=0):
    box = uv_stamps.frame(region,(x,y),mat.spp_stamp.size,width,angle)
    return box,uv_stamps.rasterize(image,256,box)

rgba = np.array([[[1.,.2,.8,1.],[0.,1.,0.,0.]]],np.float32)
alpha_sample = projection.sample(rgba,np.array([[.50,.50]]),alpha=True)
assert np.allclose(alpha_sample,(1.,.2,.8,.5)) and rgba[0,1,1]==1
box,data = draw(128,128)
assert data[:,:,3].sum()==128*64 and data[128,80,0]==0 and data[128,167,1]==0
layer = projection.commit(mat,mat.spp_stamp,data,box,"UV_DECAL")
assert layer.stamp==mat.spp_stamp and layer.source=="UV_DECAL" and not layer.mask
layer.mask = graph.make_image("Mask",256,1.)
original = layer.paint
mask = layer.mask
layer.opacity = .68
box2,data2 = draw(65,130,.4,np.pi/2)
assert data2[100,65,0]==0 and data2[157,65,1]==0 and data2[130,94,3]==0
uv_stamps.reposition(mat,0,box2,data2)
a,b = mat.spp_layers
assert a.visible and not b.visible and b.paint==original and a.paint!=original and b.mask==mask
assert np.allclose(projection.rgba(b.paint),data,atol=.0021)
assert a.mask!=mask and np.array_equal(projection.rgba(a.mask),projection.rgba(mask))
assert abs(a.opacity-.68)<.001 and abs(b.opacity-.68)<.001 and a.stamp==b.stamp
assert not bpy.ops.spp.projector.poll()
assert draw(0,0)[1][:,:,3].sum()==64*32
try:
    draw(-1,0)
    raise AssertionError("Placement outside the first tile")
except ValueError:
    pass
c.preferences.filepaths.save_version=0
path = str(root/"work"/"uv_stamp.blend")
bpy.ops.wm.save_as_mainfile(filepath=path,check_existing=False)
bpy.ops.wm.open_mainfile(filepath=path)
mat = c.active_object.active_material
a,b = mat.spp_layers
assert all(image.packed_file for image in (a.stamp,a.paint,b.paint,a.mask,b.mask))
assert a.source==b.source=="UV_DECAL" and a.visible and not b.visible
assert all(np.allclose(x,y) for x,y in zip(projectors.stored(a),box2))
assert np.allclose(projection.rgba(a.paint),data2,atol=.0021)
assert np.allclose(projection.rgba(b.paint),data,atol=.0021)
addon.unregister()
print("PASS clipped, rotated, masked UV decals, independent paint backup, source and transforms on reload")
