"""Rebuild several slots once without losing edits or changing the active slot."""
from pathlib import Path
import sys
import bpy
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph,rebuild
addon.register()
obj=bpy.context.object
mesh=obj.data
mesh.materials.clear()
for i in range(3):
    mat=bpy.data.materials.new("Slot "+str(i))
    mesh.materials.append(mat)
    mat.spp_set=mat.name
    graph.initialize(mat,{},(.2,.3,.4))
    mat.spp_rebuild_size="256"
    row=mat.spp_source.add()
    row.name="Fill "+str(i)
    row.fill=True
    row["color"]=[.2,float(i)/3,.8]
    mesh.polygons[i].material_index=i
mesh.materials.append(mesh.materials[0])
mesh.materials.append(bpy.data.materials.new("Ordinary"))
mesh.update()
obj.active_material_index=1
slots=list(mesh.materials)
assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
mat=obj.active_material
mat.spp_layers[1].name="User edits"
mat.spp_layers[1].visible=False
graph.add_layer(mat,"Keep this")
assert bpy.ops.spp.all_stacks(mode="REBUILD")=={"FINISHED"}
assert obj.active_material_index==1 and list(mesh.materials)==slots
assert mat.spp_layers[0].name=="Keep this" and mat.spp_layers[2].name=="User edits"
assert len(list(rebuild.sets_on_object(obj)))==3
assert all(len([l for l in m.spp_layers if l.source=="REBUILD"])==1 for m in slots[:3])
assert not slots[-1].spp_layers
assert bpy.ops.spp.all_stacks(mode="REBUILD")=={"CANCELLED"}
for mode in ("HIDE","SHOW"):
    assert bpy.ops.spp.all_stacks(mode=mode)=={"FINISHED"}
    assert all(root.visible==(mode=="SHOW") for _,_,root in rebuild.sets_on_object(obj))
    assert mat.spp_layers[0].visible and not mat.spp_layers[2].visible
    assert obj.active_material_index==1 and list(mesh.materials)==slots
addon.unregister()
print("PASS batch rebuild, shared slots, active material, existing edits and comparison")
