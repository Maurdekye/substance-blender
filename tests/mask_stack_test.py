"""Mask effects should keep the live shader, editable brush target and flattened values aligned."""
from pathlib import Path
import sys
import json

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import (exporter, graph, mask_stack, mask_tools, projection, sheet,
                          stack_tools, targets, workspace)

addon.register()
bpy.ops.wm.read_factory_settings(use_empty=True)
ctx = bpy.context
ctx.preferences.filepaths.save_version = 0
bpy.ops.mesh.primitive_plane_add()
obj = ctx.object
mat = bpy.data.materials.new("Material")
obj.data.materials.append(mat)
graph.initialize(mat,{},(.25,.5,.7))
mat.spp_size = "256"
graph.add_layer(mat,"Lower",mask=graph.make_image("White",128,1.))
layer = graph.add_layer(mat,"Upper",mask=graph.make_image("Black",256,0.))
mat.spp_target = "MASK"
items = layer.masks
assert mask_tools.first_blend(layer)=="ADD" and mask_tools.first_blend(mat.spp_layers[1])=="MULTIPLY"
nodes = mat.node_tree.nodes
other = nodes["SPP 1 mask"].as_pointer()


def action(name,**params):
    assert bpy.ops.spp.effect(action=name,**params)=={"FINISHED"},name


def aligned():
    image, suffix, gray = targets.current(mat)
    if image:
        assert gray and targets.session(ctx,mat) and ctx.mode=="PAINT_TEXTURE"
        assert ctx.tool_settings.image_paint.canvas==image and workspace.canvas(ctx)==(image,True)
        assert nodes.active==nodes["SPP "+str(mat.spp_index)+" "+suffix]
        assert nodes.active.image==image
    else:
        assert ctx.mode=="OBJECT" and workspace.canvas(ctx)==(graph.selected(mat).mask,False)
    return image


def bake():
    value = mask_tools.coverage(layer)
    assert ctx.mode=="OBJECT"
    with exporter.baker(ctx,mat,256) as read:
        rendered = read("mask")
    error = float(np.abs(rendered-value).max())
    assert error < .007,error
    return value


action("PAINT")
first = aligned()
assert mask_tools.first_blend(layer)=="MULTIPLY"
assert first.packed_file and first.colorspace_settings.name=="Non-Color"
assert items[0].use_alpha and items[0].blend=="MIX" and not projection.rgba(first).any()
data = np.ones((256,256,4),np.float32)
data[:,:,3] = np.linspace(0,1,256)
first.pixels.foreach_set(data.ravel())
first.update()
gradient = mask_tools.coverage(layer)
assert np.allclose(gradient,data[:,:,3],atol=.002)
mat.spp_preview = True
action("FILL")
assert not aligned() and items[1].solid and mat.spp_preview
items[1].value = .28
items[1].opacity = .63
items[1].blend = "SCREEN"
assert nodes["SPP 1 mask"].as_pointer()==other
assert np.isclose(nodes["SPP 0 item 1 fill"].outputs[0].default_value,.28)
assert np.allclose(mask_tools.coverage(layer),gradient+.63*.28*(1-gradient),atol=.002)
field = sheet.Stack(mat).mask(0)
assert field.mode=="SCREEN" and np.allclose(field.inputs[1],(.28,.28,.28,1.))
action("LEVELS")
items[2].black = .22
items[2].white = .83
items[2].floor = .15
items[2].ceiling = .74
items[2].gamma = 1.4
action("INVERT")
assert mat.spp_preview and items[2].invert
mat.spp_preview = False
before = bake()
action("DOWN")
assert items[1].live and layer.mask_index==1 and items[2].solid
assert np.abs(bake()-before).mean()>.03
action("UP")
assert np.allclose(before,mask_tools.coverage(layer))
action("VISIBLE",index=0)
assert not items[0].visible and np.ptp(mask_tools.coverage(layer))==0.
action("VISIBLE",index=0)
action("DUPLICATE")
assert items[3].live and items[3].invert
action("RESET")
assert items[3].gamma==1 and items[3].black==0 and items[3].ceiling==1
action("DELETE")
action("FREEZE")
assert aligned() and not items[2].live and items[2].invert
assert np.allclose(before,mask_tools.coverage(layer),atol=.003)
action("SELECT",index=0)
assert aligned()==first
items[0].blend = "HARD_LIGHT"
assert aligned()==first and nodes["SPP 1 mask"].as_pointer()==other
items[0].blend = "MIX"
action("DUPLICATE")
copied = aligned()
assert copied!=first and copied.packed_file and items[1].use_alpha
assert np.allclose(projection.rgba(copied),projection.rgba(first),atol=.002)
action("MOVE",destination=3)
assert aligned()==copied and items[3].image==copied
action("CUT")
assert aligned() and len(items)==3
action("BASE")
assert aligned()==layer.mask
action("BACKGROUND")
assert layer.mask_index==0 and items[0].live and items[0].invert and not aligned()
action("DELETE")
assert aligned()==first
targets.select(ctx,mat,1,"MASK",paint=True)
action("PASTE")
smaller = aligned()
assert tuple(smaller.size)==(128,128) and smaller.packed_file
assert np.allclose(projection.rgba(smaller)[:,:,3],np.linspace(0,1,128),atol=.008)
action("LINK",destination=0)
assert not aligned() and mat.spp_layers[1].masks[1].anchor==layer.anchor_id
action("COPY")
action("GO")
assert aligned()==layer.mask
assert bpy.ops.spp.effect(action="LINK",destination=1)=={"CANCELLED"}
assert aligned()==layer.mask
action("PASTE")
assert aligned() and not items[-1].anchor and tuple(items[-1].image.size)==(256,256)
action("DELETE")
action("SELECT",index=1)
assert not aligned()
action("FREEZE")
assert aligned() and not items[1].solid
assert np.allclose(before,mask_tools.coverage(layer),atol=.005)
action("FILL")
items[2].value = .7
items[2].opacity = .4
items[2].blend = "HARD_LIGHT"
action("LEVELS")
items[3].gamma = .75
expected = bake()
assert len(items)==5
file = str(root/"work"/"mask_stack.blend")
bpy.ops.wm.save_as_mainfile(filepath=file,check_existing=False)
bpy.ops.wm.open_mainfile(filepath=file)
assert not stack_tools._clipboard
mat = ctx.object.active_material
layer = graph.selected(mat)
nodes = mat.node_tree.nodes
items = layer.masks
assert len(items)==5 and items[2].solid and items[3].live and items[3].gamma==.75
assert np.allclose(expected,bake(),atol=.005)
assert np.allclose(projection.rgba(mat.spp_layers[1].masks[0].image)[:,:,3],np.linspace(0,1,128),atol=.008)

# A reconstructed mask can be opened directly from a live paint session.
row = mat.spp_source.add()
row.initial = False
row.mask_plan = json.dumps([["uniform",.6,1.,0],["levels",[.1,.9,1.1,.1,.9],1.,0]])
layer.original_index = 0
action("BASE")
original = aligned()
action("UNPACK")
assert layer.unpacked and layer.mask_index==1 and items[1].live and not aligned()
assert not items[2].visible and items[2].image==original
assert items[0].solid and not items[0].image and np.isclose(items[0].value,.6)
assert bpy.ops.spp.make_mask(kind="STRIPES",select_result=True)=={"FINISHED"}
assert aligned()==items[-1].image and items[-1].recipe
action("LEVELS")
count = len(items)
from io_scene_spp import tools
tools.ensure_canvas(ctx,mat)
assert len(items)==count+1 and len(mat.spp_layers)==2 and aligned()==items[-1].image
bpy.ops.spp.edit(action="EXIT")
assert bpy.ops.spp.edit(action="DUPLICATE")=={"FINISHED"}
dup = graph.selected(mat)
src = mat.spp_layers[mat.spp_index+1]
assert all(getattr(a,k)==getattr(b,k) for a,b in zip(dup.masks,src.masks)
           for k in ("solid","value","live","blend","opacity","gamma","invert","name","visible"))
assert np.allclose(mask_tools.coverage(dup),mask_tools.coverage(src))
# The classic popup must not leave an invalid effect selected after flattening or removal.
action("SELECT",index=0,paint=False)
assert bpy.ops.spp.mask_item(action="MERGE")=={"FINISHED"}
assert mat.spp_target=="MASK" and not dup.masks and targets.current(mat)[0]==dup.mask
action("LEVELS")
assert bpy.ops.spp.mask_item(action="DELETE")=={"FINISHED"}
assert mat.spp_target=="MASK" and not dup.masks
action("LEVELS")
assert bpy.ops.spp.mask_item(action="REMOVE")=={"FINISHED"}
assert mat.spp_target=="CONTENT" and not dup.mask
addon.unregister()
print("PASS inline paint, fill, Levels, links, reorder, clipboard, resampling, cycles, persistence and unpack")
