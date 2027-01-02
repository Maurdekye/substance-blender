"""Opt-in Blender window test. Run only in a disposable factory-startup process."""
from pathlib import Path
import sys
import bpy
import numpy as np

required = {"--factory-startup", "--disable-autoexec", "--enable-event-simulate", "--favorites-test"}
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


def cards():
    return [r[2] for r in palette.entries(ctx,interaction.state(ctx),"BRUSH")]


def control(action):
    return button(action,deck.SHELF)


def exercise():
    with workspace.override(ctx,find_area("VIEW_3D")):
        bpy.ops.mesh.primitive_uv_sphere_add(location=(0,0,3))
        assert bpy.ops.spp.new_material()=={"FINISHED"}
        ctx.active_object.active_material.spp_size = "256"
        assert bpy.ops.spp.workspace()=={"FINISHED"}
    yield 1.7
    with workspace.override(ctx,find_area("VIEW_3D")):
        bpy.ops.ed.undo_push(message="Start shelf test")
    yield .3
    yield from hit(("ADD","PAINT"))
    yield from hit(("TAB","BRUSH"),deck.SHELF)
    actions = cards()
    a,b,c = actions[:3]
    assert b[0]=="ASSET"
    event(control(b))
    yield .3
    yield from hit(("FAVORITE",*b),deck.SHELF)
    assert favorites.marked(ctx.scene,b) and cards()[0]==b
    yield from undo()
    assert not favorites.marked(ctx.scene,b)
    yield from undo(True)
    assert favorites.marked(ctx.scene,b)
    yield from hit(("TAB","BRUSH"),deck.SHELF)
    yield from hit(("SHELF_VIEW","FAVORITES"),deck.SHELF)
    assert cards()==[b] and not interaction._errors
    yield from hit(b,deck.SHELF)
    assert ctx.mode=="PAINT_TEXTURE" and ctx.tool_settings.image_paint.brush.get("_spp_asset")==b[2]
    yield from hit(("SHELF_VIEW","FAVORITES"),deck.SHELF)
    yield from hit(c,deck.SHELF)
    yield from hit(("SHELF_VIEW","RECENT"),deck.SHELF)
    assert cards()[:2]==[c,b],cards()
    yield from hit(("SHELF_VIEW","RECENT"),deck.SHELF)
    point = control(a)
    event(point)
    yield .18
    event(point,"RIGHTMOUSE","PRESS")
    yield .12
    event(point,"RIGHTMOUSE","RELEASE")
    yield .35
    event(point,"ESC","PRESS")
    event(point,"ESC","RELEASE")
    yield .4
    assert not favorites.marked(ctx.scene,a)
    assert ctx.tool_settings.image_paint.brush.get("_spp_asset")==c[2]
    yield from hit(("FAVORITE",*b),deck.SHELF)
    assert not favorites.marked(ctx.scene,b) and cards()==actions
    # Saving a new asset while Favorites is empty must reveal that new card.
    yield from hit(("SHELF_VIEW","FAVORITES"),deck.SHELF)
    assert not cards()
    with workspace.override(ctx,find_area("VIEW_3D")):
        assert bpy.ops.spp.brush_save(name="Edge stitch")=={"FINISHED"}
    yield .5
    assert not favorites.view(interaction.state(ctx),"BRUSH")
    saved = next(x for x in cards() if x[1]=="LOCAL" and "Edge stitch" in x[2])
    control(saved)
    assert not interaction._errors
    print("PASS GUI favorite hover, pin, undo, redo, apply, recents, context menu and unpin",flush=True)
    with workspace.override(ctx,find_area("VIEW_3D")):
        addon.ui.end_paint(ctx)
    yield .3


run(exercise())
