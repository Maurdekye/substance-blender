"""Browse source folders without allocating images, then select the requested original row."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import detail, graph, projection, source_view as source, spp_plan

addon.register()
assert source.working_size(4096,1)==4096
assert source.working_size(4096,100)==1024
assert source.working_size(1024,300)==512
assert source.working_size(256,500)==256
try:
    source.working_size(256,501)
except ValueError:
    pass
else:
    raise AssertionError("Oversized stack accepted")


def prepare():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.mesh.primitive_plane_add()
    assert bpy.ops.spp.new_material()=={"FINISHED"}
    mat = bpy.context.active_object.active_material
    mat.spp_ready = False
    mat.spp_rebuild_size = "256"
    mat.spp_layers.clear()
    mat.spp_source.clear()
    top = mat.spp_layers.add()
    top.name = "New paint"
    top.paint = graph.make_image("Overlay",256)
    for name,depth,folder,mask in [
        ("Jacket",0,True,False),("Patch",1,False,True),("Seams",1,True,False),
        ("Thread",2,False,False),("Lining",0,False,False)]:
        row = mat.spp_source.add()
        row.name,row.depth,row.folder,row.masked = name,depth,folder,mask
        row.enabled = True
        row.initial = True
        row.fill = not folder
        if name=="Seams":
            row["collapsed"] = True
        if not folder:
            row["color"] = (.26,.045,.12)
    mat.spp_ready = True
    graph.build(mat)
    return mat


for part,index in (("CONTENT",4),("EYE",1),("MASK",1)):
    mat = prepare()
    state = {}
    n = len(bpy.data.images)
    assert source.entries(state,mat)==[-1,-2,-3,-4,-6]
    state["source_folds"] = {(mat.session_uid,2)}
    assert source.entries(state,mat)==[-1,-2,-3,-4,-5,-6]
    state["source_folds"] = {(mat.session_uid,0)}
    assert source.entries(state,mat)==[-1,-2,-6]
    state["source_folds"] = {(mat.session_uid,-1)}
    assert source.entries(state,mat)==[-1]
    assert len(mat.spp_layers)==1 and len(bpy.data.images)==n
    assert bpy.ops.spp.open_original(index=17,part=part)=={"CANCELLED"}
    assert len(mat.spp_layers)==1
    assert bpy.ops.spp.open_original(index=index,part=part,match=False)=={"FINISHED"}
    assert not source.entries({},mat)
    assert not bpy.ops.spp.open_original.poll()
    assert mat.spp_layers[0].name=="New paint" and mat.spp_layers[1].source=="REBUILD"
    assert mat.spp_layers[4].folded
    assert mat.spp_index==2+index and graph.selected(mat).original_index==index
    if part=="EYE":
        assert not graph.selected(mat).visible
    if part=="MASK":
        assert mat.spp_target=="MASK" and graph.selected(mat).mask
        with TemporaryDirectory() as folder:
            path = str(Path(folder)/"source-edit.blend")
            bpy.ops.wm.save_as_mainfile(filepath=path)
            bpy.ops.wm.open_mainfile(filepath=path)
            mat = bpy.context.active_object.active_material
            assert mat.spp_layers[4].folded and graph.selected(mat).name=="Patch"
            assert graph.selected(mat).mask


def open_mask(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert bpy.ops.import_scene.painter_spp(filepath=str(path),size="256")=={"FINISHED"}
    mat = bpy.context.active_object.active_material
    mat.spp_rebuild_size = mat.spp_size = "256"
    i = next(i for i,row in enumerate(mat.spp_source) if row.masked)
    assert bpy.ops.spp.open_original(index=i,part="MASK")=={"FINISHED"}
    if bpy.context.mode=="PAINT_TEXTURE":
        addon.ui.end_paint(bpy.context)
    assert graph.selected(mat).name=="Patch" and mat.spp_target=="MASK"
    return mat


# Construct an actual project without an external fixture. Reload the .blend
# before editing to exercise packed baselines and the source association.
with TemporaryDirectory() as directory:
    base = Path(directory)
    src = base/"Starter.spp"
    blend = base/"Editable.blend"
    dest = base/"Edited.spp"
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.mesh.primitive_plane_add()
    assert bpy.ops.spp.new_material()=={"FINISHED"}
    mat = bpy.context.active_object.active_material
    mat.spp_size = "256"
    assert bpy.ops.spp.edit(action="FILL")=={"FINISHED"}
    layer = graph.selected(mat)
    layer.name = "Patch"
    layer.color = (.86,.27,.04)
    assert bpy.ops.spp.edit(action="MASK_WHITE")=={"FINISHED"}
    assert bpy.ops.export_scene.painter_model(filepath=str(src),size="256",mode="LAYERS")=={"FINISHED"}
    original = src.read_bytes()
    mat = open_mask(src)
    uid = graph.selected(mat)["spp_origin"]
    assert spp_plan.check([mat]).preview
    assert bpy.ops.wm.save_as_mainfile(filepath=str(blend))=={"FINISHED"}
    assert bpy.ops.wm.open_mainfile(filepath=str(blend))=={"FINISHED"}
    mat = bpy.context.active_object.active_material
    group = next(l for l in mat.spp_layers if l.source=="REBUILD")
    assert detail.preview_mode(group,True)=="AUTO"
    assert spp_plan.check([mat]).preview and not spp_plan.check([mat]).combined
    layer = graph.selected(mat)
    assert layer["spp_origin"]==uid
    mask = projection.rgba(layer.mask)
    assert mask.shape==(256,256,4) and mask[:,:,0].min()>.99
    mask[11:120,90:182,:3] = 0
    mask[40:50,100:128,:3] = 97/255
    layer.mask.pixels.foreach_set(mask.ravel())
    layer.mask.update()
    assert bpy.ops.export_scene.painter_spp(filepath=str(dest),size="256")=={"FINISHED"}
    mat = open_mask(dest)
    assert graph.selected(mat)["spp_origin"]==uid
    data = projection.rgba(graph.selected(mat).mask)
    assert np.max(np.abs(mask-data))<.004
    assert src.read_bytes()==original
    bpy.ops.wm.read_factory_settings(use_empty=True)

addon.unregister()
print("PASS source preview, hierarchy, visibility, mask selection, original indices, reload and a mask edit through .blend and .spp")
