"""Lighting belongs to the folder and stays editable on top of live children."""
from pathlib import Path
import sys
import math

import bpy
import numpy as np

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph, exporter, mesh_maps, patterns


def sample(mat):
    with exporter.baker(bpy.context,mat,256) as read:
        return read("color")[128,128].copy(),read("rough")[128,128]


addon.register()
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version=0
bpy.ops.mesh.primitive_plane_add()
ob=bpy.context.active_object
mat=bpy.data.materials.new("Lighting test")
ob.data.materials.append(mat)
graph.initialize(mat,{},(.1,.1,.1))
mat.spp_size="256"
ink=graph.add_layer(mat,"Ink")
ink.depth=1
ink.color=(0.,0.,0.)
ink.use_rough=True
ink.rough=.29
group=graph.add_layer(mat,"Folder",folder=True)
assert bpy.ops.spp.folder_light()=={"FINISHED"}
assert group.light_normals and group.light_normals.packed_file
ref,rough=sample(mat)
assert np.allclose(ref,.16,atol=.01) and abs(rough-.29)<.001
mat.spp_layers[1].color=(.42,.18,.09)
group.light_tilt=math.pi/2-.83
bright,rough=sample(mat)
assert bright[0]>bright[1]>bright[2]>.22
group.light_tilt-=math.pi
dark,_=sample(mat)
assert (dark<bright).all()
group.light_exposure=1.
exposed,_=sample(mat)
assert (exposed>dark).all()
group.light_enable=False
original,_=sample(mat)
group.light_enable=True
group.light_amount=0.
assert np.allclose(sample(mat)[0],original,atol=.001)
group.light_amount=1.
mesh_maps.add(mat,1,patterns.mask_pixels(np.full((256,256),.2,np.float32)),"test")
assert bpy.ops.spp.folder_light(action="REFRESH")=={"FINISHED"}
assert group.light_ao
dim,rough=sample(mat)
assert (dim<exposed).all() and abs(rough-.29)<.001
group.light_occlusion=0
assert np.allclose(sample(mat)[0],exposed,atol=.001)
group.adjust=True
group.saturation=0
gray,_=sample(mat)
assert gray.max()-gray.min()<.002
path=str(root/"work"/"lighting.blend")
bpy.ops.wm.save_as_mainfile(filepath=path,check_existing=False)
bpy.ops.wm.open_mainfile(filepath=path)
mat=bpy.context.active_object.active_material
group=graph.selected(mat)
assert group.light_normals and group.light_ao and group.adjust
assert np.allclose(sample(mat)[0],gray,atol=.001)
assert bpy.ops.spp.folder_light(action="REMOVE")=={"FINISHED"}
group.adjust=False
assert not group.light_normals and not group.light_ao
assert np.allclose(sample(mat)[0],original,atol=.001)
addon.unregister()
print("PASS live folder HSV, baked light, normals, AO, exposure, child edits, export isolation and .blend reload")
