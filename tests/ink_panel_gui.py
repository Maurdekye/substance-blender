"""Opt-in Blender window test. Run only in a disposable factory-startup process."""
from pathlib import Path
import sys
import bpy
import numpy as np

required = {"--factory-startup", "--disable-autoexec", "--enable-event-simulate", "--ink_panel-test"}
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

from io_scene_spp import brush_panel, material_ink as ink, interface, drawkit

def brush():
    return ctx.tool_settings.image_paint.brush


def press(point,key,**kw):
    event(point)
    yield .08
    event(point,key,"PRESS",**kw)
    yield .1
    event(point,key,"RELEASE",**kw)
    yield .33


def exercise():
    with workspace.override(ctx,find_area("VIEW_3D")):
        bpy.ops.mesh.primitive_uv_sphere_add(location=(0,0,3))
        assert bpy.ops.spp.new_material() == {"FINISHED"}
        mat = ctx.active_object.active_material
        mat.spp_size = "512"
        assert bpy.ops.spp.workspace() == {"FINISHED"}
    yield .5
    # Layout creation runs over several Blender redraws. The redraw cost
    # varies a lot with the graphics backend and concurrent render jobs.
    for _ in range(90):
        if ctx.window.as_pointer() not in workspace._pending:
            break
        yield .1
    assert ctx.window.as_pointer() not in workspace._pending, "Layout did not finish"
    assert "_spp_layout_error" not in ctx.workspace
    yield .4
    assert deck.active(ctx) and ctx.window_manager.spp_keys
    with workspace.override(ctx,find_area("VIEW_3D")):
        rv = ctx.region_data
        rv.view_perspective = "ORTHO"
        rv.view_distance = 1.4
        rv.update()
        bpy.ops.ed.undo_push(message="Synthetic studio scene")
    yield .4
    yield from hit(("ADD","PAINT"))
    yield .6
    assert ctx.mode=="PAINT_TEXTURE"
    settings = ctx.tool_settings.image_paint
    prefs = settings.unified_paint_settings
    flags = addon.unified.flags(settings)
    flags.use_unified_size = flags.use_unified_strength = flags.use_unified_color = True
    prefs.size,prefs.strength,prefs.color = 23,1.,(.82,.24,.12)
    assert np.allclose(interface.brush_chip(ctx),drawkit.srgb(prefs.color))
    before = canvas()
    yield from press(center(),"RIGHTMOUSE")
    assert interaction.state(ctx).get("brush_host")
    yield from hit(("BR_TAB","INK"),"VIEW_3D")
    assert interaction.state(ctx)["brush_tab"]=="INK"
    assert ink.pins(ctx.scene)==[]
    def current():
        return ctx.active_object.active_material
    def layer():
        return graph.selected(current())
    def point(*args):
        return button(("BR_INK",*args),"VIEW_3D")
    yield from drag(point("TOGGLE","rough"))
    assert layer().use_rough and layer().coverage and not canvas()[:,:,0].any()
    assert layer().name == "Material 1"
    yield from drag(point("CHIP"))
    assert not interaction.state(ctx).get("brush_host")
    yield from drag(point("CHIP"))
    assert interaction.state(ctx).get("brush_host") and interaction.state(ctx)["brush_tab"]=="INK"
    assert np.allclose(layer().color,(.82,.24,.12))
    assert np.array_equal(before,projection.rgba(current().spp_layers[1].paint))
    x,y = point("SET","rough")
    old = layer().rough
    event((x,y))
    yield .15
    event((x,y),"LEFTMOUSE","PRESS")
    yield .1
    event((x+26,y))
    yield .14
    assert interaction.state(ctx)["ink_drag"][1]>old and layer().rough==old
    event((x+26,y),"ESC","PRESS")
    yield .1
    event((x+26,y),"ESC","RELEASE")
    event((x+26,y),"LEFTMOUSE","RELEASE")
    yield .3
    assert layer().rough==old and "ink_drag" not in interaction.state(ctx)
    yield from drag((x,y),(x+30,y))
    assert old+.16<layer().rough<old+.42 and len(current().spp_layers)==2
    yield from drag(point("PIN"))
    assert len(ink.pins(ctx.scene))==1
    saved = layer().rough
    yield from drag(point("ALL"))
    assert layer().use_normal and layer().use_height
    yield from drag(point("PIN"))
    assert len(ink.pins(ctx.scene))==2
    x,y = center()
    yield from drag((x-38,y),(x+50,y+42))
    painted = canvas()
    assert painted[:,:,0].max()>.4
    yield from drag(point("USE",0))
    assert len(current().spp_layers)==3 and np.isclose(layer().rough,saved)
    assert not layer().use_normal and not canvas()[:,:,0].any()
    assert np.allclose(projection.rgba(current().spp_layers[1].coverage),painted)
    yield from press(point("TOGGLE","metal"),"LEFTMOUSE",shift=True)
    assert layer().use_metal and not layer().use_rough and not layer().use_color
    yield from press(point("USE",1),"LEFTMOUSE",shift=True)
    assert set(ink.pins(ctx.scene)[1])=={"metal"}
    yield from press(point("USE",1),"RIGHTMOUSE")
    assert len(ink.pins(ctx.scene))==1
    yield from undo()
    assert len(ink.pins(ctx.scene))==2
    yield from undo(True)
    assert len(ink.pins(ctx.scene))==1
    if interaction.state(ctx).get("brush_host"):
        yield from press(center(),"ESC")
    yield from hit(("BR_INK","OPEN"))
    assert interaction.state(ctx).get("brush_host") and interaction.state(ctx)["brush_tab"]=="INK"
    yield from press(center(),"ESC")
    yield from hit(("ADD","BLACK"))
    yield from press(center(),"RIGHTMOUSE")
    yield from hit(("BR_TAB","INK"),"VIEW_3D")
    assert layer().mask and not ink.available(ctx)
    yield from drag(point("CONTENT"))
    assert ink.available(ctx) and ctx.mode=="PAINT_TEXTURE"
    assert not interaction._errors and not sheet_render._warned
    print("PASS GUI material controls, swatches, click, drag, cancellation, pin, reuse, removal, undo and mask",flush=True)


run(exercise())
