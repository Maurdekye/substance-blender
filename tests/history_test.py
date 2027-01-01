"""Match CPU mask math to Cycles and edit saved Painter mask actions."""
from pathlib import Path
import sys
import json
import bpy
import numpy as np

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph, projection, mask_tools, effects, exporter, replay

addon.register()
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version=0
bpy.ops.mesh.primitive_plane_add()
obj=bpy.context.object
mat=bpy.data.materials.new("Test")
obj.data.materials.append(mat)
graph.initialize(mat,{},(.5,.5,.5))
mat.spp_size="256"
row=mat.spp_source.add()
row.masked=True
row.initial=False
row.name="Material"
row.fill=True
row["color"]=[1.,.2,.1]
shape=dict(kind="GRADIENT",scale=[1,1],angle=.0,offset=[0,0],width=.6,
           seed=0,balance=.5,contrast=0.,invert=False)
cmd=[-1,[.0,.0,.0],None,None,[[.5,.5]],1.,.5]
row.mask_ops=json.dumps([cmd])
row.mask_plan=json.dumps([["pattern",shape,1.,0],["stroke",1,1.,0],["levels",[.1,.9,1.6,.1,.9],1.,0],
                          ["filter",dict(kind="INVERT",radius=0),1.,0]])
mat.spp_rebuild_size="256"
assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
mat.spp_index=1
layer=graph.selected(mat)
prior=layer.mask
before=mask_tools.coverage(layer)
make=bpy.ops.spp.make_mask
edit=bpy.ops.spp.mask_item
assert make(kind="WHITE",blend="MULTIPLY")=={"FINISHED"}
extra=layer.masks[0].image
existing=mat.node_tree.nodes["SPP 1 color"]
marker=existing.as_pointer()
assert bpy.ops.spp.unpack_mask()=={"FINISHED"}
assert not bpy.ops.spp.unpack_mask.poll()
assert mat.node_tree.nodes["SPP 1 color"].as_pointer()==marker
assert len(layer.masks)==6 and layer.masks[-1].image==extra
assert layer.masks[-2].image==prior and not layer.masks[-2].visible
assert layer.masks[2].live and layer.masks[3].live and layer.masks[3].invert
assert layer.masks[1].use_alpha and layer.masks[0].recipe
assert np.allclose(before,mask_tools.coverage(layer),atol=.012)


def check():
    with exporter.baker(bpy.context,mat,256) as read:
        rendered=read("mask")
    value=mask_tools.coverage(layer)
    err=np.max(np.abs(rendered-value))
    assert err<.01,err
    return value


check()
layer.masks[2].gamma=.5
layer.masks[2].ceiling=.64
layer.masks[2].floor=.25
layer.masks[2].opacity=.8
assert np.abs(check()-before).mean()>.04
layer.masks[-2].visible=True
assert np.allclose(before,check(),atol=.005)
layer.masks[-2].visible=False
layer.mask_index=0
old=layer.masks[0].image
assert make(target="ITEM",kind="CHECKER",scale=5.,scale_y=4.,blend="MIX")=={"FINISHED"}
assert layer.masks[0].image==old and not layer.masks[0].visible
assert layer.masks[1].recipe and layer.masks[1].visible
assert np.abs(check()-before).mean()>.05
assert edit(action="LEVELS")=={"FINISHED"}
last=layer.masks[-1]
last.gamma=1.75
last.white=.9
last.black=.15
captured=check()
assert edit(action="FREEZE")=={"FINISHED"}
assert not layer.masks[-1].live and layer.masks[-1].image.packed_file
assert np.allclose(captured,check(),atol=.005)
assert bpy.ops.spp.edit(action="DUPLICATE")=={"FINISHED"}
layer=graph.selected(mat)
assert layer.masks[3].live and layer.masks[3].gamma==.5
assert np.allclose(captured,check(),atol=.005)
assert bpy.ops.spp.edit(action="FILL")=={"FINISHED"}
layer=graph.selected(mat)
assert make(kind="STRIPES",offset_x=.1,angle=.8)=={"FINISHED"}
origin=layer.mask
assert layer.mask_recipe
assert make(target="BASE",kind="RADIAL",scale=2.,scale_y=2.)=={"FINISHED"}
assert layer.masks[0].image==origin and not layer.masks[0].visible
assert layer.mask!=origin and layer.mask_recipe
assert make(kind="BLUR",radius=3)=={"FINISHED"}
assert make(target="ITEM",kind="BLUR",radius=5)=={"FINISHED"}
assert not layer.masks[1].visible and layer.masks[2].visible
filename=str(root/"work"/"live-masks.blend")
bpy.ops.wm.save_as_mainfile(filepath=filename,check_existing=False)
bpy.ops.wm.open_mainfile(filepath=filename)
mat=bpy.context.object.active_material
assert graph.selected(mat).mask_recipe
layer=next(l for l in mat.spp_layers if l.unpacked)
mat.spp_index=next(i for i,l in enumerate(mat.spp_layers) if l==layer)
assert np.allclose(captured,check(),atol=.005)
mat.spp_index=1
layer=graph.add_layer(mat,"Split",mask=graph.make_image("Old base",256,0))
layer.original_index=0
row=mat.spp_source[0]
marks=[[-1,[1.,1.,1.],None,None,[[.25,.5]],.8,1.],
       [-1,[1.,1.,1.],None,None,[[.75,.5]],.8,1.],
       [-1,None,None,None,[[.75,.5]],.4,1.]]
row.mask_ops=json.dumps(marks)
row.mask_breaks=json.dumps([[1,"Paint"],[2,"Paint"],[3,"Eraser"]])
row.mask_plan=json.dumps([["stroke",3,1.,0]])
assert bpy.ops.spp.unpack_mask(individual=True)=={"FINISHED"}
assert len(layer.masks)==4 and "Eraser" in layer.masks[2].name
field=check()
assert field[128,64]>.99 and field[128,192]<.01
layer.masks[2].visible=False
assert check()[128,192]>.99
layer.masks[0].visible=False
assert check()[128,64]<.01
addon.unregister()
print("PASS editable source mask actions, alpha, live levels, recipe copies, backup and save/reopen")
