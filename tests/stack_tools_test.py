"""Keep layer branches, images and mask dependencies consistent through library operations."""
from pathlib import Path
import sys
import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
import io_scene_spp as addon
from io_scene_spp import graph, stack_tools, anchors, mask_tools, projection, folders

addon.register()
c = bpy.context
obj = c.active_object
obj.data.materials.clear()
for name in ["Shirt", "Sleeve"]:
    mat = bpy.data.materials.new(name)
    obj.data.materials.append(mat)
    graph.initialize(mat, {}, (.6, .3, .2))
    mat.spp_set = name
    mat.spp_size = "256"
a, b = obj.data.materials
for name in reversed(["Patch", "Seam", "Wear", "Bottom"]):
    graph.add_layer(a, name, paint=graph.make_image(name, 256), mask=graph.make_image(name+" mask", 256, .3))
a.spp_layers[2].use_rough = True
a.spp_layers[2].rough = .25
a.spp_layers[2].color = (.2, .6, .85)
a.spp_layers[0].opacity = .75
a.spp_layers[0].mask = graph.make_image("White", 256, 1)
a.spp_index = 2
assert bpy.ops.spp.mask_link(index=0) == {"FINISHED"}
assert bpy.ops.spp.mask_link(index=3) == {"FINISHED"}
assert bpy.ops.spp.mask_item(action="LEVELS") == {"FINISHED"}
a.spp_layers[2].masks[2].gamma = 1.5
wanted = mask_tools.coverage(a.spp_layers[2])
a.spp_index = 0
stack_tools.mark(a, 2, interval=True)
assert stack_tools.roots(a) == [0, 1, 2]
stack_tools.clear_marks(a)
stack_tools.mark(a, 2)
assert stack_tools.roots(a) == [0, 2]
op = bpy.ops.spp.stack
assert op(action="GROUP") == {"FINISHED"}
assert [(l.name, l.depth) for l in a.spp_layers] == [
    ("Group", 0), ("Patch", 1), ("Wear", 1), ("Seam", 0), ("Bottom", 0)]
assert op(action="SOLO", index=1) == {"FINISHED"}
assert [round(a.node_tree.nodes[f"SPP {i} opacity"].inputs[1].default_value,2)
        for i in range(5)] == [1, .75, 0, 0, 0]
assert all(l.visible for l in a.spp_layers)
assert op(action="SOLO", index=1) == {"FINISHED"}
assert not a.spp_solo
assert op(action="COPY") == {"FINISHED"}
a.spp_index = 2
assert op(action="COPY_MASK") == {"FINISHED"}
assert op(action="COPY_CONTENT") == {"FINISHED"}
a.spp_layers[2].rough = .98
a.spp_layers[4].invert = True
assert not np.allclose(mask_tools.coverage(a.spp_layers[2]), wanted)
obj.active_material_index = 1
assert op(action="PASTE") == {"FINISHED"}
assert len(b.spp_layers) == 3
group, patch, wear = b.spp_layers
assert group.name == "Group copy" and patch.name == "Patch" and wear.name == "Wear"
assert group.folder and patch.depth == 1 and wear.depth == 1 and folders.end(b.spp_layers, 0) == 3
assert patch.mask != a.spp_layers[1].mask and patch.paint != a.spp_layers[1].paint
assert wear.mask != a.spp_layers[2].mask and wear.paint != a.spp_layers[2].paint
assert abs(wear.rough-.25)<1e-6 and np.allclose(wear.color,(.2,.6,.85))
assert len(wear.masks)==3 and wear.masks[0].anchor == patch.anchor_id
assert patch.anchor_id != a.spp_layers[1].anchor_id
assert not wear.masks[1].anchor and wear.masks[1].image
assert wear.masks[2].live and abs(wear.masks[2].gamma-1.5)<1e-5
assert np.allclose(mask_tools.coverage(wear), wanted, atol=.005)
patch.invert=True
assert mask_tools.coverage(wear).max() == 0
b.spp_index = 1
paint = patch.paint
assert op(action="PASTE_MASK") == {"FINISHED"}
assert patch.paint==paint and np.allclose(mask_tools.coverage(patch), wanted, atol=.005)
assert not any(s.anchor for s in patch.masks)
mask = patch.mask
assert op(action="PASTE_CONTENT") == {"FINISHED"}
assert patch.name=="Patch" and patch.mask==mask and patch.paint!=paint and abs(patch.opacity-.75)<1e-6
assert abs(patch.rough-.25)<1e-6 and patch.depth==1
assert op(action="CUT") == {"FINISHED"}
assert len(b.spp_layers)==2 and not b.spp_layers[1].masks[0].anchor
assert op(action="PASTE") == {"FINISHED"}
assert len(b.spp_layers)==3 and b.spp_layers[1].name == "Patch copy"
stack_tools.mark(b,2)
assert op(action="DUPLICATE")=={"FINISHED"}
assert len(b.spp_layers)==5 and b.spp_layers[2].name == "Wear copy"
assert all(l.depth==1 for l in b.spp_layers[1:])
assert not any(l.marked for l in b.spp_layers)
assert "LAYER" in stack_tools._clipboard
saved=root/"work"/"stack_tools.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(saved),check_existing=False)
bpy.ops.wm.open_mainfile(filepath=str(saved))
assert not stack_tools._clipboard
b=c.active_object.active_material
assert len(b.spp_layers)==5 and b.spp_layers[1].paint.packed_file
addon.unregister()
print("PASS multi-selection, grouping, solo, cutting, independent mask and layer copies, anchored branches, persistence")
