"""Match CPU mask math to Cycles and edit saved Painter mask actions."""
from pathlib import Path
import sys
import json
import bpy
import numpy as np

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph, projection, snapshot, exporter, slot_tools

addon.register()
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version=0
bpy.ops.mesh.primitive_plane_add()
obj=bpy.context.object
mat=bpy.data.materials.new("Test")
obj.data.materials.append(mat)
graph.initialize(mat,{},(.5,.5,.5))
mat.spp_size="256"
def outputs(material):
    with exporter.baker(bpy.context,material,256) as read:
        return {key:read(key) for key,*_ in graph.CHANNEL_INFO}

def check(material,expected):
    after=outputs(material)
    for key in after:
        delta=np.abs(after[key]-expected[key])
        limit=.0005 if key in {"normal","height"} else .003
        assert delta.max()<limit,(key,delta.mean(),delta.max())
    assert all(graph.get_image(material,flag).packed_file for _,_,flag,*_ in graph.CHANNEL_INFO)

holder=mat.copy()
slot_tools.bind(obj,holder)
a=np.ones((256,256,4),np.float32)
a[:,:96,:3]=.15
a[:,96:128,:3]=0.
layer=graph.add_layer(holder,"Seam",mask=graph.packed("Trim",a))
for key,*_ in graph.CHANNEL_INFO:
    setattr(layer,"use_"+key,True)
layer.color=(.7,.25,.1)
layer.metal=.9
layer.height=-.35
layer.normal=(.5,.9,.8)
layer.rough=.15
layer.glow=(.02,.015,.1)
layer.alpha=.6
layer.ao=.4
holder.spp_preview=True
holder.spp_display_ao=True
before=outputs(holder)
assert bpy.ops.spp.bake_snapshot(size="256",margin=0)=={"FINISHED"}
result=obj.active_material
assert result!=holder and result.get("spp_snapshot") and result.spp_display_ao
assert result.spp_ready and not result.spp_layers and not result.spp_source
assert len(obj.spp_bindings)==2
check(result,before)
file=str(root/"work"/"snapshot.blend")
bpy.ops.wm.save_as_mainfile(filepath=file,check_existing=False)
bpy.ops.wm.open_mainfile(filepath=file)
obj=bpy.context.object
result=obj.active_material
check(result,before)
assert bpy.ops.spp.edit(action="FILL")=={"FINISHED"}
result.spp_layers[0].color=(.5,.2,.3)
assert bpy.ops.spp.compare_slot(choice=1)=={"FINISHED"}
assert obj.active_material.spp_layers[0].name=="Seam"
assert bpy.ops.spp.compare_slot(choice=0)=={"FINISHED"}
assert not obj.active_material.spp_layers and obj.material_slots[0].link=="DATA"
assert bpy.ops.spp.compare_slot(choice=0)=={"FINISHED"}
assert bpy.ops.spp.compare_slot(choice=1)=={"FINISHED"} and obj.active_material==result
assert np.allclose(result.spp_layers[0].color,(.5,.2,.3))
assert bpy.ops.spp.bake_snapshot(size="256",margin=4)=={"FINISHED"}
assert obj.active_material!=result
addon.unregister()
print("PASS Eight-channel snapshot, signed height, three comparison states, UV padding and .blend reload")
