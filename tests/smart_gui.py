"""Opt-in Blender window test. Run only in a disposable factory-startup process."""
from pathlib import Path
import sys
import bpy
import numpy as np

required = {"--factory-startup", "--disable-autoexec", "--enable-event-simulate", "--smart-test"}
if bpy.app.background or bpy.data.filepath or not required.issubset(sys.argv):
    raise RuntimeError("See docs/format.md for the standalone graphical test command")

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root),str(root/'tests')]
import io_scene_spp as addon
from mathutils import Euler
from io_scene_spp import deck, graph, hits, interaction, mask_tools, projection, sheet_render, smart_masks, workspace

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
    yield from hit(("TAB","MASK"),deck.SHELF)
    yield from hit(("ASSET","MASK","STITCH"),deck.SHELF)
    assert selected().mask and len(selected().masks)==1 and ctx.mode=="OBJECT"
    assert selected().masks[0].recipe and selected().mask_index==0
    first = mask_tools.coverage(selected())
    assert first.max()>.1
    yield from send("WEAR",button(("EFFECT",0),deck.DOCK),cancel=True)
    assert len(selected().masks)==1
    yield from send("WEAR",button(("ROW",0),deck.DOCK))
    assert len(selected().masks)==3 and selected().masks[-1].live
    yield from undo()
    assert len(selected().masks)==1 and np.array_equal(first,mask_tools.coverage(selected()))
    yield from undo(True)
    assert len(selected().masks)==3
    yield from send("DOTS",button(("TARGET",0,"MASK"),deck.DOCK),replace=True)
    assert len(selected().masks)==1 and selected().masks[0].name=="Dots"
    expected = mask_tools.coverage(selected())
    xy = button(("SMART_SAVE",),deck.SHELF)
    yield from drag(xy)
    yield from press(xy,"RET")
    assert len(ctx.scene.spp_smart_masks)==1
    key = ctx.scene.spp_smart_masks[0].key
    assert not smart_masks.read(ctx.scene,key)[1]
    here = button(("ASSET","MASK",key),deck.SHELF)
    event(here)
    yield .13
    yield from press(here,"RIGHTMOUSE")
    yield from press(here,"ESC")
    yield from send(key,center())
    assert ctx.active_object.active_material_index==1 and selected().mask
    assert np.array_equal(expected,mask_tools.coverage(selected()))
    yield from undo()
    assert ctx.active_object.active_material_index==0 and selected().mask
    assert not ctx.active_object.data.materials[1].spp_layers
    yield from undo(True)
    assert ctx.active_object.active_material_index==1 and selected().mask
    yield from hit(("VIEW","SPLIT"),"VIEW_3D")
    yield .85
    yield from send("PIPING",center("IMAGE_EDITOR"),replace=True)
    assert len(selected().masks)==1 and selected().masks[0].name=="UV borders"
    yield from send(key,button(("SET","SELECT",0),deck.DOCK),replace=True)
    assert ctx.active_object.active_material_index==0 and np.array_equal(expected,mask_tools.coverage(selected()))
    yield from hit(("ADD","PAINT"))
    assert ctx.mode=="PAINT_TEXTURE"
    yield from hit(("ASSET","MASK","STITCH"),deck.SHELF)
    assert ctx.active_object.active_material.spp_preview and ctx.mode=="OBJECT"
    yield from hit(("TARGET",0,"CONTENT"))
    assert not ctx.active_object.active_material.spp_preview and not canvas().any()
    assert not interaction._errors and not sheet_render._warned
    print("PASS GUI smart mask click, cancel, merge, Ctrl, undo, save, model, UV and set drops",flush=True)


run(exercise())
