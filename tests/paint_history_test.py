"""Match CPU mask math to Cycles and edit saved Painter mask actions."""
from pathlib import Path
import sys
import json
import bpy
import numpy as np

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph, projection, paint_history, exporter, folders, anchors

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
row.name="Two colors with an eraser"
row.enabled=True
row.masked=True
row.initial=True
row.mask_plan='[["uniform",1.0,1,0]]'
red=[-1,[1,0,0],None,None,[[.5,.5]],2.,1.]
erase=[-1,None,None,None,[[.5,.5]],1.,1.]
blue=[-1,[0,0,1],None,None,[[.7,.5]],1.,1.]
row.paint_ops=json.dumps([red,erase,blue])
row.paint_breaks="[1,2,3]"
mat.spp_rebuild_size="256"
assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
mat.spp_index=1
before=mat.spp_layers[1].paint
prior=mat.spp_layers[1].mask
link=anchors.key(mat.spp_layers[1])
def render():
    with exporter.baker(bpy.context,mat,256) as read:
        return read("color")
initial=render()
assert bpy.ops.spp.unpack_paint()=={"FINISHED"}
layers=mat.spp_layers
assert [it.depth for it in layers]==[0,1,2,2,3,1]
assert anchors.resolve(mat,link)[0]==1 and layers[1].mask!=prior
assert layers[5].mask==prior and not layers[5].visible and layers[5].paint==before
assert layers[2].coverage and layers[4].coverage and layers[3].mask and layers[3].invert
assert folders.end(layers,1)==5
delta=np.abs(render()-initial)
assert delta.mean()<.005,delta.mean()
layers[3].use_mask=False
assert render()[128,128,0]>.98
layers[4].color=(0,1,0)
assert render()[128,128,1]>.98
layers[3].use_mask=True
assert render()[128,128,1]<.98
layers[1].visible=False
layers[5].visible=True
assert np.allclose(render(),initial,atol=.001)
# A failed build must preserve the source and its live anchor.
mat.spp_index=5
link=anchors.key(layers[5])
real=graph.build
def fail_once(material):
    graph.build=real
    raise ValueError("Test rollback")
graph.build=fail_once
count=len(bpy.data.images)
try:
    paint_history.unpack(obj,layers[5])
except ValueError as e:
    assert "rollback" in str(e)
else:
    raise AssertionError("Expected failure")
assert mat.spp_ready and len(layers)==6 and layers[5].visible and layers[5].anchor_id==link
assert len(bpy.data.images)==count and np.allclose(render(),initial,atol=.001)
addon.unregister()
print("PASS editable colors, original backup, live link, eraser, rollback, rendered comparison")
