"""Opt-in Blender window test. Run only in a disposable factory-startup process."""
from pathlib import Path
import sys
import bpy
import numpy as np

from tempfile import TemporaryDirectory

required = {"--factory-startup", "--disable-autoexec", "--enable-event-simulate", "--mat_layers-test"}
if bpy.app.background or bpy.data.filepath or not required.issubset(sys.argv):
    raise RuntimeError("See docs/format.md for the standalone graphical test command")

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root),str(root/'tests')]
import io_scene_spp as addon
from mathutils import Euler
from io_scene_spp import deck, graph, hits, interaction, mask_tools, projection, sheet_render, smart_masks, workspace

from io_scene_spp import palette, mat_ui, preset_import
from preset_fixture import smart_material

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
    here = button(("FINISH",key),deck.SHELF)
    event(here)
    yield .09
    event(here,"LEFTMOUSE","PRESS")
    yield .13
    event((here[0],here[1]+17))
    yield .12
    event(where)
    yield .35
    carry = interaction.state(ctx).get("carry")
    assert carry and carry.dest and carry.dest.mode=="FILL",getattr(carry,"error","No drag")
    if replace:
        event(where,"LEFT_CTRL","PRESS",ctrl=True)
        yield .23
        assert carry.dest.mode=="MASKED"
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
        bpy.ops.ed.undo_push(message="Synthetic material test")
    yield from hit(("ADD","FILL"))
    with TemporaryDirectory(dir=root/"work") as tmp:
        folder = Path(tmp)
        files = [smart_material(folder/"Copper.spsm"),
                 smart_material(folder/"Pine.spsm","Pine jacket",accent=(.14,.64,.27),pattern=True)]
        with workspace.override(ctx,find_area("VIEW_3D")):
            assert preset_import.SPP_FH_preset.poll_drop(ctx)
            assert bpy.ops.import_scene.painter_brushes("INVOKE_DEFAULT",True,directory=str(folder),
                files=[dict(name=p.name) for p in files])=={"FINISHED"}
    yield .7
    wm = ctx.window_manager
    assert wm.spp_finish_category=="SMART" and interaction.state(ctx)["tab"]=="SURFACE"
    assert button(("PRESET_IMPORT",),deck.SHELF)

    def current():
        return ctx.active_object.active_material

    def cards():
        return palette.entries(ctx,{},"SURFACE")

    assert len(cards())>=20
    yield from hit(("SMART_SHELF",),deck.SHELF)
    assert wm.spp_finish_category=="ALL"
    yield from hit(("SMART_SHELF",),deck.SHELF)
    assert wm.spp_finish_category=="SMART"
    yield from hit(cards()[0][2],deck.SHELF)
    yield .4
    assert selected().folder and len(current().spp_layers)==6
    assert current().spp_layers[2].mask and current().spp_layers[3].mask
    yield from undo()
    assert len(current().spp_layers)==1
    yield from undo(True)
    assert len(current().spp_layers)==6
    yield from send(cards()[1][2][1],center(),cancel=True)
    assert current().spp_set=="A" and len(current().spp_layers)==6
    yield from send(cards()[1][2][1],center())
    assert current().spp_set=="B" and len(current().spp_layers)==5
    assert current().spp_layers[2].map_height and selected().name=="Pine jacket"
    yield from send(cards()[0][2][1],button(("ROW",1),deck.DOCK),replace=True)
    assert current().spp_index==1 and selected().mask and selected().depth==1
    assert ctx.mode=="PAINT_TEXTURE" and current().spp_target=="MASK"
    assert not canvas()[:,:,0].any()
    mx,my = center()
    yield from drag((mx,my),(mx+56,my+14))
    assert canvas()[:,:,0].max()>.01
    yield from hit(("VIEW","SPLIT"),"VIEW_3D")
    yield .85
    yield from send(cards()[1][2][1],center("IMAGE_EDITOR"))
    assert selected().folder and len(current().spp_layers)==15
    assert not interaction._errors and not sheet_render._warned
    print("PASS GUI click, undo, redo, cancel, set, layer, mask painting and UV drop",flush=True)


run(exercise())
