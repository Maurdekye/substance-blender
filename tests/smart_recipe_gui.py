"""Opt-in Blender window test. Run only in a disposable factory-startup process."""
from pathlib import Path
import sys
import bpy
import numpy as np

from tempfile import TemporaryDirectory

required = {"--factory-startup", "--disable-autoexec", "--enable-event-simulate", "--smart_recipe-test"}
if bpy.app.background or bpy.data.filepath or not required.issubset(sys.argv):
    raise RuntimeError("See docs/format.md for the standalone graphical test command")

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root),str(root/'tests')]
import io_scene_spp as addon
from mathutils import Euler
from io_scene_spp import deck, graph, hits, interaction, mask_tools, projection, sheet_render, smart_masks, workspace

from io_scene_spp import palette, pattern_edit, smart_ui
from preset_fixture import mask_preset

addon.register()
ctx = bpy.context
ctx.preferences.view.show_splash = False


from studio_events import button, canvas, center, drag, event, find_area, hit, run, undo


def selected():
    return graph.selected(ctx.active_object.active_material)


def press(xy,key):
    event(xy,key,"PRESS")
    yield .12
    event(xy,key,"RELEASE")
    yield .55


def send(key,where,replace=False,cancel=False):
    here = button(("ASSET","MASK",key),deck.SHELF)
    event(here)
    yield .09
    event(here,"LEFTMOUSE","PRESS")
    yield .13
    event((here[0],here[1]+17))
    yield .12
    event(where)
    yield .35
    carry = interaction.state(ctx).get("carry")
    assert carry and carry.dest and carry.dest.mode=="MASK_MERGE",getattr(carry,"error","No drag")
    if replace:
        event(where,"LEFT_CTRL","PRESS",ctrl=True)
        yield .23
        assert carry.dest.mode=="MASK_REPLACE"
    if cancel:
        yield from press(where,"ESC")
    event(where,"LEFTMOUSE","RELEASE",ctrl=replace)
    if replace:
        yield .16
        event(where,"LEFT_CTRL","RELEASE")
    yield .65
    assert not interaction._errors and not interaction.state(ctx).get("carry")


def exercise():
    with workspace.override(ctx,find_area("VIEW_3D")):
        obj = ctx.active_object
        obj.data.materials.clear()
        for i in range(2):
            m = bpy.data.materials.new("A" if not i else "B")
            m.spp_set = m.name
            obj.data.materials.append(m)
            m.spp_size = "256"
            graph.initialize(m,{},(.1,.25,.2))
        for p in obj.data.polygons:
            p.material_index = int(p.normal.z>.8)
        obj.active_material_index = 0
        assert bpy.ops.spp.workspace(solo="NEW")=={"FINISHED"}
    yield 1.5
    with workspace.override(ctx,find_area("VIEW_3D")):
        rv = ctx.region_data
        rv.view_rotation = Euler((0,0,0)).to_quaternion()
        rv.view_perspective = "ORTHO"
        rv.view_location = (0,0,0)
        rv.view_distance = 4
        rv.update()
        obj.spp_show_sets = True
    yield .5
    with workspace.override(ctx,find_area("VIEW_3D")):
        assert hits.surface(ctx,(ctx.region.width//2,ctx.region.height//2)).slot==1
        bpy.ops.ed.undo_push(message="Synthetic mask test")
    yield from hit(("ADD","FILL"))
    with TemporaryDirectory(dir=root/"work") as tmp:
        folder = Path(tmp)
        mask = mask_preset(folder/"Seam snow.spmsk")
        shade = mask_preset(folder/"Underside.spmsk","mg_mask_builder",
                             {"Top_Down_Gradient":.91,"Gradient_Range":.45},version=0)
        with workspace.override(ctx,find_area("VIEW_3D")):
            assert smart_ui.SPP_FH_smart.poll_drop(ctx)
            assert bpy.ops.spp.smart_import("INVOKE_DEFAULT",True,directory=str(folder),
                files=[dict(name=p.name) for p in (mask,shade)])=={"FINISHED"}
    yield .55
    wm = ctx.window_manager
    assert wm.spp_mask_category=="IMPORTED" and interaction.state(ctx)["tab"]=="MASK"
    assert button(("SMART_IMPORT",),deck.SHELF)
    search = button(("MASK_FILTER",),deck.SHELF)
    yield from drag(search)
    for ch in "snow":
        event(search,ch.upper(),"PRESS",unicode=ch)
        event(search,ch.upper(),"RELEASE")
        yield .07
    assert wm.spp_mask_search=="snow",wm.spp_mask_search
    yield from press(search,"RET")
    yield from press(search,"ESC")
    cards = palette.entries(ctx,{},"MASK")
    assert len(cards)==1 and cards[0][0]=="Seam snow"
    key = cards[0][2][2]
    yield from hit(cards[0][2],deck.SHELF)
    assert len(selected().masks)==3 and selected().masks[-1].live
    yield from hit(("EFFECT",1))
    yield .4
    item = selected().masks[1]
    d = pattern_edit.config(item)
    assert d["kind"]=="GRUNGE"
    old = d["width"]
    x,y = button(("TUNE","width"),deck.DOCK)
    event((x,y))
    yield .15
    event((x,y),"LEFTMOUSE","PRESS")
    yield .2
    event((x+40,y))
    yield .35
    event((x+40,y),"LEFTMOUSE","RELEASE")
    yield .55
    assert pattern_edit.config(selected().masks[1])["width"]!=old
    yield from hit(("MASK_WRAP",))
    yield .42
    assert pattern_edit.config(selected().masks[1])["tri_blend"]==.5
    yield from hit(("TUNE_PAGE","TRI"))
    assert button(("TUNE","tri_blend"),deck.DOCK)
    yield from hit(("MASK_WRAP",))
    assert "tri_blend" not in pattern_edit.config(selected().masks[1])
    yield from hit(("MASK_CLEAR",),deck.SHELF)
    assert not wm.spp_mask_search and wm.spp_mask_category=="ALL"
    other = next(c for c in palette.entries(ctx,{},"MASK") if c[0]=="Underside")
    yield from send(other[2][2],button(("ROW",0),deck.DOCK),replace=True)
    assert len(selected().masks)==1
    yield from undo()
    assert len(selected().masks)==3 and pattern_edit.config(selected().masks[1])["width"]!=old
    yield from hit(("VIEW","SPLIT"),"VIEW_3D")
    yield .72
    with workspace.override(ctx,find_area("IMAGE_EDITOR")):
        assert smart_ui.SPP_FH_smart.poll_drop(ctx)
    yield from send(key,center("IMAGE_EDITOR"),replace=True)
    assert len(selected().masks)==3 and pattern_edit.config(selected().masks[1])["width"]==old
    assert not interaction._errors and not sheet_render._warned
    print("PASS GUI preset drop, search, apply, edit, replace, undo and UV reuse",flush=True)


run(exercise())
