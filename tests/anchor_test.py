"""Live mask links must survive reordering, copies and removal of the source."""
from pathlib import Path
import sys
import bpy
import numpy as np
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph,mask_tools,anchors,exporter
addon.register()
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version=0
bpy.ops.mesh.primitive_plane_add()
obj=bpy.context.object
mat=bpy.data.materials.new("Links")
obj.data.materials.append(mat)
graph.initialize(mat,{},(0.,0.,0.))
mat.spp_size="256"
edit=bpy.ops.spp.edit
link=bpy.ops.spp.mask_link
a=graph.add_layer(mat,"Source",mask=graph.make_image("Base",256,0))
a.visible=False
b=graph.add_layer(mat,"Destination")
b.color=(1,1,1)
assert link(index=1)=={"FINISHED"}
b,a=mat.spp_layers
assert b.masks[0].anchor and b.masks[0].anchor==a.anchor_id
assert not mask_tools.coverage(b).any()
a.invert=True
assert np.allclose(mask_tools.coverage(b),1)
nodes=mat.node_tree.nodes
assert nodes["SPP 0 item 0 invert"].inputs["Color"].links[0].from_node==nodes["SPP 1 invert"]
with exporter.baker(bpy.context,mat,256) as read:
    assert read("color").min()>.99
mat.spp_index=1
assert link(index=0)=={"CANCELLED"}
edit(action="UP")
a,b=mat.spp_layers
a.invert=False
assert bpy.ops.spp.make_mask(kind="GRADIENT",scale=1,blend="ADD")=={"FINISHED"}
assert .48<mask_tools.coverage(b).mean()<.52
graph.add_layer(mat,"Folder",folder=True)
mat.spp_index=1
edit(action="INDENT")
mat.spp_index=2
edit(action="INDENT")
mat.spp_index=0
edit(action="DUPLICATE")
copy,src2,dst2,old,src1,dst1=mat.spp_layers
assert dst2.masks[0].anchor==src2.anchor_id and src1.anchor_id!=src2.anchor_id
assert dst1.masks[0].anchor==src1.anchor_id
src2.masks[0].visible=False
assert not mask_tools.coverage(dst2).any() and mask_tools.coverage(dst1).mean()>.48
mat.spp_index=5
assert link(action="GO")=={"FINISHED"} and mat.spp_index==4
expected=mask_tools.coverage(dst1)
fp=str(root/"work"/"links.blend")
bpy.ops.wm.save_as_mainfile(filepath=fp,check_existing=False)
bpy.ops.wm.open_mainfile(filepath=fp)
mat=bpy.context.object.active_material
assert mat.spp_index==4
assert np.allclose(mask_tools.coverage(mat.spp_layers[5]),expected)
assert edit(action="DELETE")=={"FINISHED"}
item=mat.spp_layers[4].masks[0]
assert not item.anchor and item.image.packed_file
assert np.allclose(mask_tools.coverage(mat.spp_layers[4]),expected,atol=.005)
mat.spp_index=2
assert link(action="FREEZE")=={"FINISHED"}
assert mat.spp_layers[2].masks[0].image.packed_file
addon.unregister()
print("PASS live links, Cycles, cycle prevention, moves, duplicate remap, persistence and detach")
