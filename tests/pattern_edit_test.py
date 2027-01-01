"""Preview edits must leave no temporary image or broken active target."""
from pathlib import Path
from types import SimpleNamespace
import json
import sys
import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import (graph, mask_presets, mask_tools, pattern_edit as edit, patterns,
                          projection, sheet, smart_masks, targets, workspace)

addon.register()
ctx = bpy.context
ctx.preferences.filepaths.save_version = 0
obj = ctx.active_object
obj.data.materials.clear()
mat = bpy.data.materials.new("Material")
obj.data.materials.append(mat)
mat.spp_set = mat.name
mat.spp_size = "1024"
graph.initialize(mat,{},(.24,.55,.18))
path = root/"work"/"pattern-edit.blend"


def no_preview():
    assert edit._current is None and not bpy.data.images.get("Mask preview")


def node():
    image,suffix,_ = targets.current(mat)
    found = mat.node_tree.nodes[f"SPP {mat.spp_index} "+suffix]
    assert image==found.image
    if ctx.mode=="PAINT_TEXTURE":
        assert ctx.tool_settings.image_paint.canvas==image and mat.node_tree.nodes.active==found
    return found


def apply(key,value):
    before = node().image
    assert bpy.ops.spp.pattern_value(key=key,value=value)=={"FINISHED"},(key,value)
    no_preview()
    assert node().image!=before and node().image.packed_file
    return node().image


def preview(key,value):
    plan = edit.Adjustment(ctx)
    current = node().image
    edit.assign(plan.data,key,value)
    plan.update(ctx)
    assert edit._current is plan and plan.node.image==plan.proxy and targets.current(mat)[0]==current
    assert edit.display(edit.owner(mat))==plan.data
    assert plan.preview_size<=512 and plan.proxy.size[0]==plan.preview_size
    return plan


with workspace.override(ctx,workspace.viewport(ctx)):
    assert bpy.ops.spp.drop(tab="MASK",key="STITCH")=={"FINISHED"}
    layer = graph.selected(mat)
    assert len(layer.masks)==1
    old = layer.masks[0].image
    initial = projection.rgba(old)
    total = len(bpy.data.images)
    plan = preview("inset",35)
    assert sheet.Stack(mat).mask(0).inputs[1]==plan.proxy
    px = projection.rgba(plan.proxy)
    edit.assign(plan.data,"inset",12)
    plan.update(ctx)
    assert not np.array_equal(px,projection.rgba(plan.proxy))
    plan.close()
    no_preview()
    assert len(bpy.data.images)==total and node().image==old
    assert np.array_equal(initial,projection.rgba(old))
    plan = preview("inset",23.)
    assert not plan.commit(ctx)
    assert len(layer.masks)==1 and len(bpy.data.images)==total
    # Existing .blend projects or hand-authored generators have no stamp.
    old = layer.masks[0].image
    del old["_spp_tuned"]
    plan = preview("inset",24.)
    assert plan.commit(ctx)
    assert len(layer.masks)==2 and not layer.masks[0].visible and layer.masks[0].image==old
    assert json.loads(layer.masks[1].recipe)["radius"]==24.
    first = node().image
    assert first.get("_spp_tuned")
    total = len(bpy.data.images)
    second = apply("thread",30.)
    assert len(layer.masks)==2 and len(bpy.data.images)==total
    d = edit.config(edit.owner(mat))
    assert np.isclose(d["width"],.3)
    expected = mask_presets.generate(d,1024,smart_masks.target(obj,0))
    assert np.allclose(expected,mask_tools.coverage(layer),atol=.0021)
    targets.select(ctx,mat,0,"EFFECT",paint=True,item=1)
    third = apply("dashes",38.)
    assert len(layer.masks)==2 and ctx.mode=="PAINT_TEXTURE"
    # Hand edits are retained even if the user packed the image manually.
    data = projection.rgba(third)
    data[45:74,28:51,:3] = .42
    third.pixels.foreach_set(data.ravel())
    third.update()
    third.pack()
    fourth = apply("dashes",57.)
    assert len(layer.masks)==3 and layer.masks[1].image==third and not layer.masks[1].visible
    assert abs(projection.rgba(third)[47,32,0]-.42)<.003
    assert bpy.ops.spp.edit(action="EXIT")=={"FINISHED"}
    mask = graph.add_layer(mat,"Base pattern")
    assert bpy.ops.spp.make_mask(kind="STRIPES",scale=4,scale_y=8,width=.3)=={"FINISHED"}
    targets.select(ctx,mat,0,"MASK",paint=False)
    base = mask.mask
    del base["_spp_tuned"]
    plan = preview("size",3.)
    assert sheet.Stack(mat).mask(0)==plan.proxy
    plan.commit(ctx)
    assert mask.mask!=base and len(mask.masks)==1 and mask.masks[0].image==base
    assert not mask.masks[0].visible
    assert json.loads(mask.mask_recipe)["scale_y"]==6.
    apply("angle",-23.)
    apply("offset_x",14.)
    apply("scale_y",8.)
    d = edit.config(mask)
    assert np.isclose(d["angle"],np.deg2rad(-23)) and d["offset_x"]==.14 and d["scale_y"]==8.
    assert len(mask.masks)==1
    assert bpy.ops.spp.make_mask(kind="BLUR",radius=4,select_result=True)=={"FINISHED"}
    assert ctx.mode=="PAINT_TEXTURE"
    data = mask_tools.coverage(mask,stop=mask.mask_index)
    plan = preview("radius",7.)
    plan.commit(ctx)
    assert np.allclose(projection.rgba(node().image)[:,:,0],patterns.blur(data,7.),atol=.0021)
    assert len(mask.masks)==2
    apply("radius",1.6)
    assert len(mask.masks)==2
    assert bpy.ops.spp.edit(action="EXIT")=={"FINISHED"}
    current = node().image
    expected = mask_tools.coverage(mask)
    plan = preview("radius",4.)
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path),check_existing=False)=={"FINISHED"}
    no_preview()
    assert plan.closed and node().image==current

assert bpy.ops.wm.open_mainfile(filepath=str(path))=={"FINISHED"}
no_preview()
mat = ctx.active_object.active_material
layer = graph.selected(mat)
assert np.array_equal(expected,mask_tools.coverage(layer))
assert len(layer.masks)==2 and layer.masks[-1].image==node().image
with workspace.override(ctx,workspace.viewport(ctx)):
    apply("radius",3.)
    assert len(layer.masks)==2
    assert bpy.ops.spp.drop(tab="MASK",key="HEM",masked=True)=={"FINISHED"}
    targets.select(ctx,mat,0,"EFFECT",paint=False,item=1)
    plan = preview("seed",5)
    assert edit._current and plan.preview_size==320
    mat.spp_index = 1
    assert not plan.valid(ctx)
    edit.restore()
    no_preview()

addon.unregister()
assert edit.restore not in bpy.app.handlers.save_pre
print("PASS mask previews, reuse, painted backups, UV parameters, filters, canvas, save during drag and reopen")
