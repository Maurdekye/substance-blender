"""Build the studio's actual controls in Blender without requiring GPU drawing."""
from pathlib import Path
import sys
import bpy

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
import io_scene_spp as addon
from io_scene_spp import deck, drawkit, graph, interface, workspace

addon.register()
ctx = bpy.context
wm = ctx.window_manager
area = next(a for a in ctx.screen.areas if a.type == "VIEW_3D")
assert not deck.active(ctx)
old_keys = wm.spp_keys
ctx.workspace[workspace.MARK] = True
ctx.workspace[deck.MARK] = True
assert deck.active(ctx) and wm.spp_keys
wm.spp_keys = False
assert not ctx.workspace["_spp_keys"]
wm.spp_keys = True
assert ctx.workspace["_spp_keys"]

state = {}
def controls(role, w, h, scale=1.):
    page = drawkit.Page(round(w * scale), round(h * scale), scale)
    interface.render(page, ctx, state, role)
    for hit in page.hits:
        x, y, width, height = hit.box
        assert width > 0 and height > 0, hit
        assert -1 <= x and -1 <= y and x+width <= w+1 and y+height <= h+1, (w, h, hit)
    return {hit.action for hit in page.hits}


with workspace.override(ctx, area):
    assert {("OPEN",), ("NEW",)} <= controls(deck.DOCK, 350, 800)
    assert bpy.ops.spp.new_material() == {"FINISHED"}
    ob = ctx.active_object
    mat = ob.active_material
    mat.spp_size = "256"
    for i in range(6):
        ob.data.materials.append(mat)
    mat.spp_ready = False
    for i in range(28):
        layer = mat.spp_layers.add()
        layer.name = "Layer " + str(i)
    mat.spp_index = 0
    mat.spp_layers[0].mask = graph.make_image("Mask", 256, 0.)
    mat.spp_target = "MASK"
    mat.spp_ready = True
    for w, h, scale in [(350,920,1.), (350,705,1.), (305,610,1.5), (280,528,2.)]:
        buttons = controls(deck.DOCK,w,h,scale)
        assert {("TARGET",0,"MASK"), ("TARGET",0,"CONTENT"), ("ADD","PAINT"),
                ("ADD","FILL"), ("MENU","mask"), ("SET","SELECT",0)} <= buttons, (w, h, buttons)
    mat.spp_index = 27
    assert ("ROW",27) in controls(deck.DOCK,350,705)
    state["layers"] = 0
    assert ("ROW",0) in controls(deck.DOCK,350,705)
    ob.active_material_index = 6
    assert ("SET","SELECT",6) in controls(deck.DOCK,350,705)
    for w,h in [(1223,750), (843,534), (436,534), (318,371)]:
        buttons = controls("VIEW_3D",w,h)
        assert ("TOOL","PAINT") in buttons and ("TOOL","PROJECT") in buttons
    for tab in ("SURFACE","BRUSH","MASK","STENCIL","IMAGE"):
        state["tab"] = tab
        for w,h in [(1223,168), (843,168), (776,145), (642,135), (552,128), (500,128), (318,100), (228,75)]:
            buttons = controls(deck.SHELF,w,h)
            assert ("TAB",tab) in buttons and any(a and a[0] in {"FINISH","ASSET"} for a in buttons)
    state["tab"] = "SURFACE"
    assert bpy.ops.spp.tool(action="PROJECT") == {"FINISHED"}
    from io_scene_spp import interaction
    assert interaction.state(ctx)["tab"] == "IMAGE"

for key in (deck.MARK,workspace.MARK,"_spp_keys"):
    del ctx.workspace[key]
assert not deck.active(ctx) and wm.spp_keys == old_keys
addon.unregister()
print("PASS studio controls, small layouts, workspace shortcuts and scroll selection")
