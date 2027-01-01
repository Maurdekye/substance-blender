"""Check mask row geometry, level mapping, hit regions and scroll boundaries."""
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
        if role==deck.DOCK and hit.action and not (hit.action[0]=="POP" and hit.action[1] in {"VIEW","MAPS","SOURCE"}):
            assert y+height<=h-39,(w,h,hit)
        assert -1 <= x and -1 <= y and x+width <= w+1 and y+height <= h+1, (w, h, hit)
    return {hit.action for hit in page.hits}



from io_scene_spp import effect_ui, drag, mask_stack
from math import isclose

ob = ctx.active_object
ob.data.materials.clear()
mat = bpy.data.materials.new("Patterns")
ob.data.materials.append(mat)
graph.initialize(mat,{},(.3,.2,.1))
mat.spp_size = "256"
for i in range(10):
    graph.add_layer(mat,"Row "+str(i))
mat.spp_index = 6
layer = graph.selected(mat)
layer.mask = graph.make_image("White",256,1.)
mat.spp_target = "MASK"
for i in range(8):
    mask_stack.apply(ctx,layer,"LEVELS" if i%2==0 else "FILL")
mat.spp_target = "EFFECT"
layer.mask_index = 2
item = layer.masks[2]
item.black,item.white = .23,.81
for gamma in (.15,.5,1,1.7,3.75):
    item.gamma = gamma
    knobs = dict(effect_ui.ramp_positions(item,"INPUT"))
    assert isclose(effect_ui.ramp_value(item,"gamma",knobs["gamma"]),gamma,abs_tol=.0001)
    assert effect_ui.ramp_value(item,"black",.9)<item.white
    assert effect_ui.ramp_value(item,"white",.05)>item.black
expected = list(range(7))+[(6,-1)]+[(6,j) for j in reversed(range(8))]+list(range(7,10))
assert effect_ui.rows(mat)==expected
for w in (180,216,242,277,302,328,353,400):
    for height in (377,428,495,540,575,625,710,776,970,1210):
        for j in (2,7):
            layer.mask_index = j
            buttons = controls(deck.DOCK,w,height,1.25)
            assert ("EFFECT",j) in buttons,(w,height,j)
            assert ("STACK","DELETE") not in buttons and ("STACK","DUPLICATE") not in buttons
            if height>=710:
                assert ("SLIDE","fx_opacity") in buttons
                assert (("RAMP","INPUT") if j==2 else ("SLIDE","fx_value")) in buttons
mat.spp_target = "MASK"
state["layers"] = 0
buttons = controls(deck.DOCK,350,800)
assert {("TARGET",6,"MASK"),("FX","FILL"),("FX","PAINT"),("FX","LEVELS"),("EFFECT",7)}<=buttons
layer.mask_index = 7
mat.spp_target = "EFFECT"
page = drawkit.Page(350,1540)
interface.render(page,ctx,state,deck.DOCK)
rows = [hit for hit in page.hits if hit.action and hit.action[0]=="EFFECT"]
assert [r.action[1] for r in rows]==list(reversed(range(8)))
# Dropping on either half of a row inserts at that edge, in bottom-up storage.
for source in range(8):
    for row in rows:
        target = row.action[1]
        for after in (True,False):
            y = row.box[1]+row.box[3]*(.8 if after else .2)
            line = drag.effect_landing(rows,y,source)
            order = list(reversed(range(8)))
            slot = order.index(target)+int(after)
            order.insert(slot,"new")
            order.remove(source)
            dest = 7-order.index("new")
            assert line==((target,after,dest) if dest!=source else None),(source,target,after,line,dest)
assert not drag.effect_landing(rows,0,3)
addon.unregister()
print("PASS effect handles, dock bounds, focus and effect insertions")
