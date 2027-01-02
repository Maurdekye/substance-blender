"""Check masks, folder moves, blend routing, persistence and real paint canvases."""
import re
import sys
from pathlib import Path
import bpy
import numpy as np

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph, projection, patterns, mask_tools, replay, folders
addon.register()
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version=0
bpy.ops.mesh.primitive_plane_add(size=2)
obj=bpy.context.object
mat=bpy.data.materials.new("Test Folder")
obj.data.materials.append(mat)
graph.initialize(mat,{},(.1,.1,.1))
mat.spp_size="256"
edit=bpy.ops.spp.edit
make=bpy.ops.spp.make_mask
item=bpy.ops.spp.mask_item


def state():
    return [(layer.name,layer.depth) for layer in mat.spp_layers]


icons=set(bpy.types.UILayout.bl_rna.functions["operator"].parameters["icon"].enum_items.keys())
for path in (root/"io_scene_spp").glob("*.py"):
    bad=set(re.findall(r'icon="([A-Z_0-9]+)"',path.read_text("utf8")))-icons
    assert not bad,(path,bad)
assert "NEWFOLDER" in icons and "FILE_FOLDER" in icons
graph.add_layer(mat,"Bottom")
graph.add_layer(mat,"A")
graph.add_layer(mat,"B")
graph.add_layer(mat,"Outer",folder=True)
mat.spp_index=1
edit(action="INDENT")
mat.spp_index=2
edit(action="INDENT")
graph.add_layer(mat,"Top")
assert state()==[("Top",0),("Outer",0),("B",1),("A",1),("Bottom",0)],state()
mat.spp_index=1
edit(action="DOWN")
assert state()==[("Top",0),("Bottom",0),("Outer",0),("B",1),("A",1)],state()
edit(action="UP")
mat.spp_index=2
edit(action="OUTDENT")
assert state()==[("Top",0),("Outer",0),("A",1),("B",0),("Bottom",0)],state()
mat.spp_index=1
outer=graph.selected(mat)
outer.opacity=.5
outer.folded=True
assert list(folders.visibility(mat.spp_layers))==[True,True,False,True,True]
outer.folded=False
assert all(folders.visibility(mat.spp_layers))
nodes=mat.node_tree.nodes
assert nodes["SPP 1 color"].inputs[1].links[0].from_node==nodes["SPP 3 color"]
assert nodes["SPP 1 color"].inputs[2].links[0].from_node==nodes["SPP 2 color"]
assert nodes["SPP 1 opacity"].inputs[1].default_value==.5
for key,_,_ in graph.MODES:
    outer.blend=key
    mix=nodes["SPP 1 color"]
    if key=="BURN":
        assert mix.blend_type=="MIX"
        limit=mix.inputs[2].links[0].from_node
        assert limit.operation=="MINIMUM"
        assert limit.inputs[1].links[0].from_node.operation=="MAXIMUM"
    else:
        assert mix.blend_type==key
outer.blend="MIX"
target=replay.Target(obj)
for kind,_ in mask_tools.GENERATORS:
    if kind in {"WHITE","BLACK"}:
        continue
    a=patterns.pattern(kind,128,target,scale=(3,3),width=.05 if kind=="BORDER" else .7)
    assert a.shape==(128,128) and np.isfinite(a).all() and a.min()>=0 and a.max()<=1,(kind,a.min(),a.max())
    if kind=="BORDER":
        assert a[65,65]==0 and a[0,40]==1 and a[32,32]==0
    if kind=="X":
        assert a[40,2]<a[40,124]
a=np.zeros((128,128),np.float32)
a[64,64]=1
assert np.count_nonzero(patterns.filtered(a,"GROW",3))==49
assert abs(patterns.filtered(a,"BLUR",3).sum()-1)<1e-5
for kind,_ in mask_tools.FILTERS:
    v=patterns.filtered(a,kind)
    assert v.shape==a.shape and np.isfinite(v).all()
assert make(kind="BLACK")=={"FINISHED"}
assert make(kind="CHECKER",blend="ADD",scale=4,scale_y=4)=={"FINISHED"}
assert make(kind="STRIPES",blend="MULTIPLY",scale=4,width=.5)=={"FINISHED"}
assert len(outer.masks)==2
assert abs(mask_tools.coverage(outer).mean()-.25)<.01
outer.masks[1].visible=False
assert abs(mask_tools.coverage(outer).mean()-.5)<.01
outer.masks[1].visible=True
item(action="UP")
assert abs(mask_tools.coverage(outer).mean()-.5)<.01
item(action="DOWN")
assert abs(mask_tools.coverage(outer).mean()-.25)<.01
assert make(kind="BLUR",radius=3)=={"FINISHED"}
a=mask_tools.coverage(outer)
assert np.count_nonzero((a>.1)&(a<.8))>100
mat.spp_preview=True
assert nodes["SPP mask preview"].inputs["Color"].links[0].from_node==nodes["SPP 1 invert"]
assert nodes["SPP 1 invert"].inputs["Color"].links[0].from_node==nodes["SPP 1 item 2 mix"]
mat.spp_preview=False
assert item(action="PAINT")=={"FINISHED"}
im=outer.masks[2].image
assert bpy.context.tool_settings.image_paint.canvas==im
im.pixels[:4]=(1,1,1,1)
im.update()
edit(action="EXIT")
a=mask_tools.coverage(outer)
fp=str(root/"work"/"mask_test.blend")
bpy.ops.wm.save_as_mainfile(filepath=fp,check_existing=False)
bpy.ops.wm.open_mainfile(filepath=fp)
mat=bpy.context.active_object.active_material
outer=graph.selected(mat)
assert len(outer.masks)==3 and outer.masks[2].image.packed_file
assert np.array_equal(mask_tools.coverage(outer),a)
assert item(action="MERGE")=={"FINISHED"}
assert not outer.masks and np.allclose(mask_tools.coverage(outer),a,atol=.005)
assert item(action="REMOVE")=={"FINISHED"} and outer.mask is None
edit(action="DELETE")
assert state()==[("Top",0),("A",0),("B",0),("Bottom",0)],state()
addon.unregister()
print("PASS masks, generators, filters, folder routing and persistence")
