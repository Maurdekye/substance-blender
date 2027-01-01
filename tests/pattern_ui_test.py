"""Generated-mask controls across dock sizes, and pivot-preserving UV transforms."""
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

from io_scene_spp import interaction, pattern_edit as edit, pattern_transform as trans, mask_presets
import math
import numpy as np
state = interaction.state(ctx)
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

with workspace.override(ctx,area):
    assert bpy.ops.spp.make_mask(kind="DOTS",scale=5,scale_y=3)=={"FINISHED"}
    mat.spp_target = "MASK"
    assert edit.owner(mat)==layer
    assert trans.binding(ctx,mat)
    assert bpy.ops.spp.make_mask(kind="DOTS",scale=12,scale_y=10)=={"FINISHED"}
    mat.spp_target = "EFFECT"
    assert edit.owner(mat)==layer.masks[0]
    for target in ("MASK","EFFECT"):
        mat.spp_target = target
        for w in (180,209,222,223,254,276,315,333,353,405):
            for h in (377,418,472,510,550,592,630,714,716,770,880,1050):
                for page in ("SHAPE","UV","TONE"):
                    state[("pattern_page",mat.session_uid,mat.spp_index,"DOTS")] = page
                    buttons = controls(deck.DOCK,w,h,1.25)
                    if h>715 and w>223:
                        assert ("TUNE_PAGE",page) in buttons,(w,h,page)
                        assert all(("TUNE",k) in buttons for k in edit.fields("DOTS",page)),(w,h,page)
                        assert (("POSITION",) in buttons)==(page=="UV")

for key,dial in edit.DIALS.items():
    for f in (0,.25,.5,.999,1):
        x = dial.slide(dial.lo,f)
        assert isclose(dial.fraction(x),f,abs_tol=1e-7)
        assert isclose(dial.parse(dial.display(x)),x,abs_tol=1e-7)
assert not edit.decode("{}") and not edit.decode('{"kind":"BLUR","radius":1e999}')
assert edit.decode('{"kind":"LEVELS"}')["balance"]==.5
for data in mask_presets.STOCK.values():
    for row in data["rows"]:
        if row["type"]!="pattern":
            continue
        d = row["recipe"]
        for page in ("SHAPE","TONE","UV"):
            for key in edit.fields(d["kind"],page):
                assert key in edit.DIALS
                assert math.isfinite(edit.read(d,key))

src = mask_presets.STOCK["DOTS"]["rows"][1]["recipe"].copy()
src.update(angle=math.pi/3,scale=8,scale_y=3,offset_x=-.07,offset_y=.21)
for pivot in ((.5,.5),(.43,.71),(.8,.85),(-2.,-2.)):
    expected = trans.anchor(src,pivot)
    def pos(u,v):
        x,y = trans.rotated(u,v,src["angle"])
        return pivot[0]+x,pivot[1]+y
    for mode in ("ROTATE","U","V","SIZE"):
        end = pos(-.2,.2) if mode=="ROTATE" else pos(.4,.4)
        d = trans.change(src,mode,pivot,pos(.2,.2),end)
        assert np.allclose(expected,trans.anchor(d,pivot)),(expected,d)
        assert np.isclose(d["scale"],4 if mode in {"U","SIZE"} else 8)
        assert np.isclose(d["scale_y"],1.5 if mode in {"V","SIZE"} else 3)
        assert np.isclose(d["angle"],math.radians(150 if mode=="ROTATE" else 60))
    d = trans.change(src,"MOVE",pivot,pos(.01,.03),pos(.21,.17))
    assert np.allclose(trans.anchor(d,pos(.21,.17)),trans.anchor(src,pos(.01,.03)))
    d = trans.change(src,"MOVE",pivot,pos(.01,.03),pos(.21,.17),True)
    assert (d["offset_x"]*16).is_integer() and (d["offset_y"]*16).is_integer()
    d = trans.change(src,"ROTATE",pivot,pos(.2,.2),pos(.15,.01),True)
    assert np.isclose(d["angle"],math.radians(15))
    view = trans.View(-200,1220,1512,1512)
    assert np.allclose(view.coord(view.point(pivot)),pivot)
    p,r = view.gizmo(427,730,d,65)
    assert 65<view.point(p)[0]<427 and 90<view.point(p)[1]<675 and r>35
addon.unregister()
print("PASS pattern pages, bounds, dials, nonuniform scaling, rotation, pivot and snapping")
