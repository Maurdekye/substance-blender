"""Exercise tiling, independent copies and triplanar projection in Blender."""
from pathlib import Path
import json
import sys
import bpy
import numpy as np

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph,projection,exporter
addon.register()
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version=0
bpy.ops.mesh.primitive_plane_add()
obj=bpy.context.object
mat=bpy.data.materials.new("Material")
obj.data.materials.append(mat)
graph.initialize(mat,{},(.15,.15,.15))
mat.spp_size="256"
data=np.ones((64,64,4),np.float32)
data[:,:32,0]=0
data[:,:,1]=.75
data[:,:,2]=.5
data[:,:,3]=.65
stamp=graph.packed("Source",data,color=True,alpha=True)
mat.spp_stamp=stamp
fill=bpy.ops.spp.image_fill
assert fill(channel="color",scale_u=2)=={"FINISHED"}
layer=graph.selected(mat)
assert layer.fill_image==stamp and json.loads(layer.fill_settings)["scale_u"]==2
pixels=projection.rgba(layer.paint)
assert np.allclose(pixels[128,[32,96,160,224],0],[1,0,1,0])
prior=layer.paint
assert bpy.ops.spp.make_mask(kind="WHITE")=={"FINISHED"}
assert fill(channel="color",edit=True,mapping="TRI")=={"FINISHED"}
layer,old=mat.spp_layers[:2]
assert layer.mask and old.mask and layer.mask!=old.mask
assert old.paint==prior and not old.visible
assert np.array_equal(projection.rgba(prior),pixels)
assert np.allclose(projection.rgba(layer.paint)[128,[32,96,160,224],0],[0,0,1,1])
assert fill(channel="mask",component="R",invert=True)=={"FINISHED"}
mask=projection.rgba(graph.selected(mat).mask)
assert abs(mask[100,30,0]-.65)<.01 and mask[100,224,0]<.01
assert fill(channel="rough",component="G",invert=True)=={"FINISHED"}
rough=graph.selected(mat)
assert not rough.use_color and rough.paint and rough.map_rough
assert np.allclose(projection.rgba(rough.map_rough)[:,:,0],.25,atol=.005)
assert fill(channel="alpha",component="A")=={"FINISHED"}
assert fill(channel="normal",flip_green=True)=={"FINISHED"}
n=projection.rgba(graph.selected(mat).map_normal)
assert abs(n[10,12,1]-.25)<.01
assert fill(channel="height",component="G")=={"FINISHED"}
assert abs(graph.selected(mat).map_height.pixels[0]-.5)<.01
with exporter.baker(bpy.context,mat,256) as read:
    assert abs(read("alpha")[100,100]-.65)<.01
    assert abs(read("rough")[100,100]-(.35*.5+.65*.25))<.01
row=mat.spp_source.add()
row.name="Source"
ref=row.inputs.add()
ref.image=stamp
ref.projection=0
ref.role="Color"
ref.scale=(2,1)
ref.wrap=3
mat.spp_rebuild_size="256"
assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
mat.spp_index=len(mat.spp_layers)-1
assert graph.selected(mat).fill_image==stamp
before=projection.rgba(graph.selected(mat).paint)
assert fill(edit=True,**json.loads(graph.selected(mat).fill_settings))=={"FINISHED"}
assert np.allclose(before,projection.rgba(graph.selected(mat).paint),atol=.005)
fp=str(root/"work"/"fill.blend")
bpy.ops.wm.save_as_mainfile(filepath=fp,check_existing=False)
bpy.ops.wm.open_mainfile(filepath=fp)
layer=graph.selected(bpy.context.object.active_material)
assert layer.fill_image.packed_file and layer.fill_settings and layer.paint.packed_file
addon.unregister()
print("PASS UV and triplanar fills, masks, packed channels, reproject and save/reopen")
