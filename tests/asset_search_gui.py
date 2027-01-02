"""Opt-in Blender window test. Run only in a disposable factory-startup process."""
from pathlib import Path
import sys
import bpy
import numpy as np

required = {"--factory-startup", "--disable-autoexec", "--enable-event-simulate", "--asset_search-test"}
if bpy.app.background or bpy.data.filepath or not required.issubset(sys.argv):
    raise RuntimeError("See docs/format.md for the standalone graphical test command")

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root),str(root/'tests')]
import io_scene_spp as addon
from io_scene_spp import deck, graph, interaction, projection, sheet, sheet_render, targets, tools, workspace

addon.register()
ctx = bpy.context
ctx.preferences.view.show_splash = False


from studio_events import button, canvas, center, drag, event, find_area, hit, run, undo

from io_scene_spp import favorites, palette


from io_scene_spp import asset_search as search


def state():
    return interaction.state(ctx)


def cards():
    return [r[2] for r in palette.entries(ctx,state(),state().get("tab","SURFACE"))]


def press(key,xy=None,ctrl=False,shift=False,c=""):
    xy = xy or center()
    event(xy)
    yield .06
    if ctrl:
        event(xy,"LEFT_CTRL","PRESS",ctrl=True)
    if shift:
        event(xy,"LEFT_SHIFT","PRESS",shift=True)
    event(xy,key,"PRESS",ctrl=ctrl,shift=shift,unicode=c)
    yield .055
    event(xy,key,"RELEASE",ctrl=ctrl,shift=shift)
    if ctrl:
        event(xy,"LEFT_CTRL","RELEASE")
    if shift:
        event(xy,"LEFT_SHIFT","RELEASE")
    yield .18


def type_word(word):
    for c in word:
        point = center()
        key = "SPACE" if c==" " else c.upper()
        event(point,key,"PRESS",unicode=c)
        event(point,key,"RELEASE")
        yield .05
    yield .35
    assert state()["finder"]["text"]==word,state()


def exercise():
    with workspace.override(ctx,find_area("VIEW_3D")):
        bpy.ops.mesh.primitive_uv_sphere_add(location=(0,0,3))
        assert bpy.ops.spp.new_material()=={"FINISHED"}
        ctx.active_object.active_material.spp_size = "256"
        assert bpy.ops.spp.workspace()=={"FINISHED"}
    yield 1.7
    with workspace.override(ctx,find_area("VIEW_3D")):
        bpy.ops.ed.undo_push(message="Start asset finder test")
    yield .35
    yield from hit(("ADD","PAINT"))
    before = canvas()
    yield from hit(("FIND","EDIT"),deck.SHELF)
    assert state()["finder"]["focus"]
    yield from type_word("stitch")
    start = cards()
    assert ("ASSET","MASK","STITCH") in start and ("ASSET","BRUSH","DOUBLE") in start
    yield from press("TAB")
    yield from press("TAB")
    assert state()["finder"]["group"]=="BRUSH"
    yield from press("DOWN_ARROW")
    assert state()["finder"]["index"]==1
    chosen = cards()[1]
    assert chosen[1]=="BRUSH"
    yield from press("RET")
    yield .45
    assert ctx.mode=="PAINT_TEXTURE" and ctx.tool_settings.image_paint.brush.get("_spp_asset")==chosen[2]
    assert np.array_equal(before,canvas())
    assert not state()["finder"]["focus"]
    yield from press("F",ctrl=True)
    assert state()["finder"]["focus"]
    yield from type_word("new")
    yield from press("ESC")
    assert state()["finder"]["text"]=="stitch"
    yield from hit(("FIND","EDIT"),deck.SHELF)
    yield from press("RET",ctrl=True)
    assert search.saved(ctx.scene)==[["stitch","BRUSH","stitch",False]]
    yield from hit(("FIND","CLOSE"),deck.SHELF)
    assert "finder" not in state()
    yield from press("F",ctrl=True)
    yield from type_word("paw")
    yield from hit(("FIND","GROUP","IMAGE"),deck.SHELF)
    assert not state()["finder"].get("focus")
    assert state()["finder"]["group"]=="IMAGE"
    assert ("ASSET","IMAGE","PAD") in cards()
    yield from hit(("FIND","LIST"),deck.SHELF)
    yield .45
    yield from press("ESC",button(("FIND","LIST"),deck.SHELF))
    assert bpy.ops.spp.recall_search(index=0)=={"FINISHED"}
    yield .4
    assert chosen in cards() and state()["finder"]["group"]=="BRUSH"
    yield from hit(("FIND","CLOSE"),deck.SHELF)
    assert not interaction._errors
    print("PASS GUI asset finder, keyboard, type, narrow, choose, cancel, save, recall and click through",flush=True)
    with workspace.override(ctx,find_area("VIEW_3D")):
        addon.ui.end_paint(ctx)
    yield .3


run(exercise())
