"""Shelf pins persist without a file path, datablock name or session ID."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import drawkit, favorites, interaction, interface, palette


def favorite(action):
    assert bpy.ops.spp.favorite(item=json.dumps(action))=={"FINISHED"}


def cards(tab):
    return [entry[2] for entry in palette.entries(ctx,state,tab)]


def frame(tab,w=1050,h=167,hover=None):
    p = drawkit.Page(w,h,hover=hover)
    state["tab"] = tab
    interface.shelf(p,ctx,state)
    return p


def corner(action,tab):
    p = frame(tab)
    hit = next(s for s in p.hits if s.action==action)
    p = frame(tab,hover=hit)
    tag = ("FAVORITE",*action)
    control = next(s for s in p.hits if s.action==tag)
    x,y,w,h = control.box
    assert drawkit.pick(p.hits,x+w/2,y+h/2)==control
    over = frame(tab,hover=control)
    assert drawkit.pick(over.hits,x+w/2,y+h/2)==control


addon.register()
ctx = bpy.context
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_plane_add()
assert bpy.ops.spp.new_material()=={"FINISHED"}
state = {}
wm = ctx.window_manager
expected = {}
for tab,_ in interface.SHELVES:
    actions = cards(tab)
    assert len(actions)>1
    a,b = actions[:2]
    assert all(favorites.shelf(x)==tab for x in actions)
    assert cards(tab)==actions
    corner(b,tab)
    favorite(b)
    assert cards(tab)==[b,a,*actions[2:]]
    favorites.switch(state,tab,"FAVORITES")
    assert cards(tab)==[b]
    corner(b,tab)
    favorite(b)
    assert not cards(tab)
    assert any(c.action==("SHELF_VIEW","FAVORITES") for c in frame(tab).hits)
    favorites.switch(state,tab,"FAVORITES")
    assert cards(tab)==actions
    for action in (b,a,b):
        favorites.remember(state,action)
    favorites.switch(state,tab,"RECENT")
    assert cards(tab)==[b,a]
    favorites.switch(state,tab,"RECENT")
    assert cards(tab)==actions
    favorite(b)
    expected[tab] = b
    for w in (230,304,455,1000,1700):
        for h in (77,130,255):
            page = frame(tab,w,h)
            assert sum(1 for item in page.hits if item.action and item.action[0]=="TAB")==5
            assert any(item.action==("SHELF_VIEW","FAVORITES") for item in page.hits)
            assert all(0<=s.box[0] and s.box[0]+s.box[2]<=w+1 for s in page.hits if s.action),(
                tab,w,h,[(s.action,s.box) for s in page.hits if s.action and (s.box[0]<0 or s.box[0]+s.box[2]>w+1)])

wm.spp_brush_category = "PHYSICS"
phys = cards("BRUSH")[1]
assert phys[:2]==("PHYSICS","PICK")
favorite(phys)
wm.spp_brush_category = "ALL"
favorites.switch(state,"BRUSH","FAVORITES")
assert phys in cards("BRUSH")
wm.spp_brush_search = "not_an_available_brush"
assert not cards("BRUSH")
wm.spp_brush_search = ""
favorites.switch(state,"BRUSH","FAVORITES")
favorites.remember(state,phys)
assert phys not in cards("BRUSH")
favorites.switch(state,"BRUSH","RECENT")
assert cards("BRUSH")[0]==phys
state.clear()

# Renaming and reopening must not orphan or transfer a local asset pin.
im = bpy.data.images.new("Local stamp",8,8)
im["_spp_user_stamp"] = True
im.use_fake_user = True
im.pack()
img = ("ASSET","IMAGE_FILE",str(im.session_uid))
favorite(img)
assert not favorites.marked(ctx.scene,("ASSET","STENCIL_FILE",img[-1]))
im.name = "Renamed painting"
brush = bpy.data.brushes.new("Local brush",mode="TEXTURE_PAINT")
brush["spp_local_tip"] = True
brush.use_fake_user = True
favorite(("ASSET","LOCAL",brush.name))
brush.name = "Renamed brush"
active = interaction.state(ctx)
favorites.switch(active,"BRUSH","FAVORITES")
interaction.show_asset(ctx,"BRUSH",("ASSET","LOCAL",brush.name))
assert active["tab"]=="BRUSH" and not favorites.view(active,"BRUSH")
assert palette.entries(ctx,active,"BRUSH")[active["shelf_BRUSH"]][2][-1]==brush.name
assert ("ASSET","LOCAL",brush.name) in cards("BRUSH")
with TemporaryDirectory() as temp:
    dest = str(Path(temp)/"Shelf.blend")
    assert bpy.ops.wm.save_as_mainfile(filepath=dest)=={"FINISHED"}
    assert bpy.ops.wm.open_mainfile(filepath=dest)=={"FINISHED"}
    state.clear()
    for tab,action in expected.items():
        favorites.switch(state,tab,"FAVORITES")
        assert action in cards(tab)
    local = bpy.data.images["Renamed painting"]
    action = ("ASSET","IMAGE_FILE",str(local.session_uid))
    assert action in cards("IMAGE")
    assert ("ASSET","STENCIL_FILE",action[-1]) not in cards("STENCIL")
    assert ("ASSET","LOCAL","Renamed brush") in cards("BRUSH")
    assert all(row[-1]!="Renamed brush" and not row[-1].isdigit() for row in favorites.stored(ctx.scene))
    favorite(action)
    assert action not in cards("IMAGE")
    ctx.scene[favorites.STORE] = '[[["invalid"]],42,["ASSET","UNTRUSTED","x"]]'
    assert not favorites.stored(ctx.scene)
    ctx.scene[favorites.STORE] = "{"
    assert not favorites.stored(ctx.scene)
    bpy.ops.wm.read_factory_settings(use_empty=True)
addon.unregister()
print("PASS favorite cards, five shelves, right corner clicks, recent order, filters, 75 layouts, rename and .blend reload")
