"""Assign mismatched named slots without replacing shared data, shape keys or rigs."""
from pathlib import Path
import sys
import bpy
import numpy as np

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph, projection, slot_tools, replay
addon.register()
ctx=bpy.context
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_plane_add()
src=ctx.object
mat=bpy.data.materials.new("Original set")
src.data.materials.append(mat)
mat.spp_set="Body"
saved=graph.make_image("Cache",256,1)
graph.initialize(mat,{1:saved},(.6,.6,.6))
mat.spp_size="256"
row=mat.spp_source.add()
row.name="Body mask"
row.masked=True
paint=graph.make_image("Color",256)
l=graph.add_layer(mat,"Artwork",paint=paint,mask=graph.make_image("Mask",256,.3))
l.coverage=graph.make_image("Strokes",256,.7)
l.map_rough=graph.make_image("Roughness",256,.5)
l.use_rough=True
l.fill_image=paint
l.masks.add().image=graph.make_image("Add",256,.2)
mat.spp_display_channel="rough"
graph.build(mat)
bpy.ops.mesh.primitive_plane_add()
obj=ctx.object
obj.name="Existing avatar"
old=bpy.data.materials.new("Avatar main.002")
obj.data.materials.append(old)
other=obj.copy()
other.data=obj.data
ctx.collection.objects.link(other)
rig=bpy.data.objects.new("Rig",bpy.data.armatures.new("Rig"))
ctx.collection.objects.link(rig)
obj.modifiers.new("Rig","ARMATURE").object=rig
obj.shape_key_add(name="Basis")
obj.shape_key_add(name="Smile")
for v in obj.data.vertices:
    v.co.x+=3
mesh=obj.data
key=next(k for k,o,i,m in slot_tools.sources(ctx.scene) if o==src)
assert bpy.ops.spp.bind_set(source=key)=={"FINISHED"}
assigned=obj.active_material
assert assigned!=mat and assigned.spp_ready
assert graph.get_image(assigned,1)==saved
assert obj.material_slots[0].link=="OBJECT" and other.active_material==old
assert obj.data==mesh and len(mesh.shape_keys.key_blocks)==2
assert obj.modifiers[0].object==rig
assert assigned.spp_display_channel=="LIT" and mat.spp_display_channel=="rough"
copy=graph.selected(assigned)
for im,orig in ((copy.mask,l.mask),(copy.paint,l.paint),(copy.masks[0].image,l.masks[0].image),
                (copy.coverage,l.coverage),(copy.map_rough,l.map_rough)):
    assert im!=orig and im.packed_file and np.allclose(projection.rgba(im),projection.rgba(orig))
assert copy.fill_image==copy.paint
copy.mask.pixels[0]=1
assert l.mask.pixels[0]<.5
assert np.allclose(replay.Target(obj,recorded=True).co,replay.Target(src).co)
assert not np.allclose(replay.Target(obj).co,replay.Target(src).co)
assert bpy.ops.spp.compare_slot()=={"FINISHED"}
assert obj.active_material==old and obj.material_slots[0].link=="DATA"
assert bpy.ops.spp.compare_slot()=={"FINISHED"}
assert obj.active_material==assigned
src_name=src.name
path=str(root/"work"/"slot-test.blend")
bpy.ops.wm.save_as_mainfile(filepath=path,check_existing=False)
bpy.ops.wm.open_mainfile(filepath=path)
obj=ctx.object
assert obj.active_material.spp_recording and obj.active_material.spp_ready
assert bpy.ops.spp.compare_slot()=={"FINISHED"} and obj.active_material.name=="Avatar main.002"
assert len(obj.data.shape_keys.key_blocks)==2 and obj.modifiers[0].object.name=="Rig"
obj.material_slots[0].link="OBJECT"
prior=bpy.data.materials.new("Object override")
obj.active_material=prior
src=bpy.data.objects[src_name]
key=next(k for k,o,i,m in slot_tools.sources(ctx.scene) if o==src)
assert bpy.ops.spp.bind_set(source=key,shared=True)=={"FINISHED"}
assert obj.active_material==src.active_material
assert bpy.ops.spp.compare_slot()=={"FINISHED"} and obj.active_material==prior
assert obj.material_slots[0].link=="OBJECT"
assert bpy.ops.spp.compare_slot()=={"FINISHED"} and obj.active_material==src.active_material
addon.unregister()
print("PASS sharing and copying Painter sets, rig, shape keys, recorded pose and original slot after reopen")
