"""Dragging must move whole branches and leave every retained image and link intact."""
from pathlib import Path
import sys
import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
import io_scene_spp as addon
from io_scene_spp import graph, stack_tools, order, mask_tools, targets, workspace

addon.register()
ctx = bpy.context
obj = ctx.active_object
assert bpy.ops.spp.new_material() == {"FINISHED"}
mat = obj.active_material
mat.spp_size = "256"
layers = mat.spp_layers
layout = [("A",0,True),("B",1,False),("C",1,True),("D",2,False),
          ("E",0,False),("F",0,True),("G",1,False),("H",0,False),("J",0,False)]
mat.spp_ready = False
for i,(name,depth,folder) in enumerate(layout):
    entry = layers.add()
    entry.name = name
    entry.depth = depth
    entry.folder = folder
    if not folder:
        entry.paint = graph.make_image(name,256)
        entry.mask = graph.make_image(name+" mask",256,.1*i)
mat.spp_ready = True
graph.build(mat)
images = {l.name:(l.paint,l.mask) for l in layers}


def index(name):
    return next(i for i,l in enumerate(layers) if l.name == name)


def check(expected):
    assert [(l.name,l.depth) for l in layers] == [(a[0],int(a[1:])) for a in expected.split()]
    assert all((l.paint,l.mask) == images[l.name] for l in layers)


def arrange(source,target,zone):
    assert bpy.ops.spp.reorder(source=index(source),target=index(target),zone=zone) == {"FINISHED"}
    assert graph.selected(mat).name == source


def reject(source,target,zone):
    before = [(l.name,l.depth) for l in layers]
    assert bpy.ops.spp.reorder(source=index(source),target=index(target),zone=zone) == {"CANCELLED"}
    assert before == [(l.name,l.depth) for l in layers]


reject("A","D","AFTER")
reject("B","G","INSIDE")
reject("G","G","BEFORE")
mat.spp_index = index("E")
assert bpy.ops.spp.mask_link(index=index("B")) == {"FINISHED"}
wanted = mask_tools.coverage(graph.selected(mat))
layers[index("F")].folded = True
arrange("A","F","INSIDE")
check("E0 F0 A1 B2 C2 D3 G1 H0 J0")
assert not layers[index("F")].folded
arrange("C","F","AFTER")
check("E0 F0 A1 B2 G1 C0 D1 H0 J0")
assert np.array_equal(mask_tools.coverage(layers[index("E")]),wanted)
mat.spp_index = index("E")
stack_tools.mark(mat,index("C"))
arrange("C","A","BEFORE")
check("F0 E1 C1 D2 A1 B2 G1 H0 J0")
assert stack_tools.roots(mat) == [1,2]
stack_tools.clear_marks(mat)
layers[index("J")].source = "REBUILD"
layers[index("J")].folder = True
reject("J","E","BEFORE")
reject("A","J","AFTER")
with workspace.override(ctx,workspace.viewport(ctx)):
    assert bpy.ops.spp.target(index=index("E"),part="MASK",paint=True) == {"FINISHED"}
    canvas = ctx.tool_settings.image_paint.canvas
    arrange("E","F","BEFORE")
    assert ctx.mode=="PAINT_TEXTURE" and targets.session(ctx,mat)
    assert ctx.tool_settings.image_paint.canvas == canvas
    assert bpy.ops.spp.edit(action="EXIT") == {"FINISHED"}
check("E0 F0 C1 D2 A1 B2 G1 H0 J0")
mat.spp_index = index("G")
stack_tools.copy(mat,"MASK")
copied = stack_tools._clipboard["MASK"]
with workspace.override(ctx,workspace.viewport(ctx)):
    assert bpy.ops.spp.target(index=index("E"),part="MASK",paint=True) == {"FINISHED"}
    source = layers[index("E")].mask
    assert bpy.ops.spp.copy_mask_to(source=index("E"),target=index("F")) == {"FINISHED"}
    dest = graph.selected(mat)
    assert dest.name=="F" and dest.mask and dest.mask!=source
    assert ctx.mode=="PAINT_TEXTURE" and ctx.tool_settings.image_paint.canvas==dest.mask
    assert np.allclose(mask_tools.coverage(dest),wanted,atol=.004)
    assert not dest.masks[0].anchor
    assert stack_tools._clipboard["MASK"] is copied
    assert bpy.ops.spp.copy_mask_to(source=index("E"),target=index("F")) == {"CANCELLED"}
    assert bpy.ops.spp.copy_mask_to(source=index("A"),target=index("E")) == {"CANCELLED"}
    assert ctx.tool_settings.image_paint.canvas==dest.mask
    assert bpy.ops.spp.edit(action="EXIT")=={"FINISHED"}
addon.unregister()
print("PASS layer order, nested moves, multi-selection, mask identity and protected stack")
