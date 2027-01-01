"""Opt-in Blender window test. Run only in a disposable factory-startup process."""
from pathlib import Path
import sys
import bpy
import numpy as np

required = {"--factory-startup", "--disable-autoexec", "--enable-event-simulate", "--letter-test"}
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

from io_scene_spp import letters

def brush():
    return ctx.tool_settings.image_paint.brush


def press(point,key):
    event(point)
    yield .08
    event(point,key,"PRESS")
    yield .1
    event(point,key,"RELEASE")
    yield .33


def exercise():
    with workspace.override(ctx,find_area("VIEW_3D")):
        bpy.ops.mesh.primitive_uv_sphere_add(location=(0,0,3))
        assert bpy.ops.spp.new_material() == {"FINISHED"}
        mat = ctx.active_object.active_material
        mat.spp_size = "512"
        assert bpy.ops.spp.workspace() == {"FINISHED"}
    yield 1.8
    assert deck.active(ctx) and ctx.window_manager.spp_keys
    with workspace.override(ctx,find_area("VIEW_3D")):
        rv = ctx.region_data
        rv.view_perspective = "ORTHO"
        rv.view_distance = 4.2
        rv.update()
        bpy.ops.ed.undo_push(message="Synthetic studio scene")
    yield .4
    yield from hit(("ADD","PAINT"))
    yield from hit(("VIEW","SPLIT"),"VIEW_3D")
    yield 1.1
    assert ctx.mode=="PAINT_TEXTURE"
    settings = ctx.tool_settings.image_paint
    wm = ctx.window_manager
    before = canvas()
    yield from hit(("TAB","BRUSH"),deck.SHELF)
    xy = button(("LETTERING","BRUSH"),deck.SHELF)
    yield from drag(xy)
    for ch in "dusk":
        event(xy,ch.upper(),"PRESS",unicode=ch)
        event(xy,ch.upper(),"RELEASE")
        yield .075
    yield from press(xy,"RET")
    if not letters.values(brush()):
        yield from press(xy,"RET")
    assert letters.values(brush()).get("value")=="dusk",brush().name
    assert np.array_equal(before,canvas())
    pos = button(("ASSET","LOCAL",brush().name),deck.SHELF)
    yield from press(pos,"RIGHTMOUSE")
    yield .3
    yield from press(pos,"ESC")
    assert np.array_equal(before,canvas())
    for tab in ("IMAGE","STENCIL"):
        yield from hit(("TAB",tab),deck.SHELF)
        target = button(("LETTERING",tab),deck.SHELF)
        yield from drag(target)
        # Native text focus consumes the first Escape. The second closes the dialog.
        yield from press(target,"ESC")
        yield from press(target,"ESC")
    assert not interaction._errors and not sheet_render._warned
    with workspace.override(ctx,find_area("VIEW_3D")):
        bpy.ops.object.mode_set(mode="OBJECT")
    yield .4
    print("PASS GUI text dialog, creation from shelf, controls and cancellation",flush=True)


run(exercise())
