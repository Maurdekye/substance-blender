"""Opt-in Blender window test. Run only in a disposable factory-startup process."""
from pathlib import Path
import sys
import bpy
import numpy as np

required = {"--factory-startup", "--disable-autoexec", "--enable-event-simulate", "--effect-test"}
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

from io_scene_spp import mask_stack, mask_tools


def layer():
    return graph.selected(ctx.active_object.active_material)


def current():
    return mask_stack.active(layer())


def names():
    return [step.name for step in layer().masks]


def key(name,modifier=None):
    xy = button(("ROW",0),deck.DOCK)
    event(xy)
    yield .15
    kw = {} if not modifier else {modifier:True}
    if modifier:
        event(xy,"LEFT_"+modifier.upper(),"PRESS",**kw)
        yield .06
    event(xy,name,"PRESS",**kw)
    yield .07
    event(xy,name,"RELEASE",**kw)
    if modifier:
        event(xy,"LEFT_"+modifier.upper(),"RELEASE")
    yield .52
    print("KEY",name,ctx.mode,layer().mask_index,names(),flush=True)


def slide(action,amount,cancel=False):
    x,y = button(action,deck.DOCK)
    if not cancel:
        yield from drag((x,y),(x+amount,y))
    else:
        event((x,y))
        yield .1
        event((x,y),"LEFTMOUSE","PRESS")
        yield .1
        event((x+amount,y))
        yield .14
        event((x+amount,y),"ESC","PRESS")
        yield .08
        event((x+amount,y),"ESC","RELEASE")
        event((x+amount,y),"LEFTMOUSE","RELEASE")
        yield .3


def exercise():
    with workspace.override(ctx,find_area("VIEW_3D")):
        bpy.ops.mesh.primitive_uv_sphere_add(location=(0,0,3))
        assert bpy.ops.spp.new_material() == {"FINISHED"}
        mat = ctx.active_object.active_material
        mat.spp_size = "256"
        assert bpy.ops.spp.workspace() == {"FINISHED"}
    yield 1.8
    assert deck.active(ctx) and ctx.window_manager.spp_keys
    with workspace.override(ctx,find_area("VIEW_3D")):
        rv = ctx.region_data
        rv.view_perspective = "ORTHO"
        rv.view_distance = 1.4
        rv.update()
        bpy.ops.ed.undo_push(message="Synthetic studio scene")
    yield .4
    yield from hit(("ADD","FILL"))
    yield from hit(("ADD","BLACK"))
    assert not canvas()[:,:,0].any()
    yield from hit(("FX","PAINT"))
    assert not canvas()[:,:,3].any()
    prefs = ctx.tool_settings.image_paint.unified_paint_settings
    prefs.use_unified_size = True
    prefs.size = 24
    yield from hit(("INK","WHITE"))
    x,y = center()
    yield from drag((x-72,y),(x+76,y))
    paint = canvas()
    assert paint[:,:,3].any() and mask_tools.coverage(layer()).max()>.7
    assert not projection.rgba(layer().mask)[:,:,0].any()
    yield from hit(("TOOL","ERASE"),"VIEW_3D")
    assert ctx.tool_settings.image_paint.brush.blend=="ERASE_ALPHA"
    yield from drag((x,y-26),(x,y+28))
    assert canvas()[:,:,3].sum()<paint[:,:,3].sum()
    yield from undo()
    assert np.array_equal(paint,canvas())
    yield from hit(("TOOL","ERASE"),"VIEW_3D")
    with workspace.override(ctx,find_area("VIEW_3D")):
        assert bpy.ops.spp.tool(action="INVERT")=={"FINISHED"}
    assert ctx.tool_settings.image_paint.brush.blend!="ERASE_ALPHA" and not ctx.scene.spp_paint.eraser
    yield from hit(("TOOL","PAINT"),"VIEW_3D")
    yield from hit(("FX","FILL"))
    assert current().solid and not targets.current(ctx.active_object.active_material)[0]
    assert ctx.mode=="OBJECT"
    yield from slide(("SLIDE","fx_opacity"),-80)
    assert 0.<current().opacity<.89
    opacity = current().opacity
    yield from slide(("SLIDE","fx_value"),48)
    assert current().value>.57
    yield from hit(("FX","LEVELS"))
    assert names()==["Paint","Fill","Levels"]
    yield from slide(("RAMP","INPUT"),-54,True)
    assert current().gamma==1.
    yield from slide(("RAMP","INPUT"),-54)
    gamma = current().gamma
    assert gamma>1.2,gamma
    yield from undo()
    assert current().gamma==1.
    yield from undo(True)
    assert current().gamma==gamma
    yield from slide(("SLIDE","fx_opacity",1),-6)
    assert layer().mask_index==2 and layer().masks[1].opacity<opacity
    yield from hit(("FX","VISIBLE",1))
    assert not layer().masks[1].visible and current().live
    yield from hit(("EFFECT",0))
    assert np.array_equal(paint,canvas())
    start = button(("EFFECT",0),deck.DOCK)
    x,y = button(("EFFECT",2),deck.DOCK)
    yield from drag(start,(x,y+8))
    assert names()==["Fill","Levels","Paint"],names()
    assert np.array_equal(paint,canvas())
    yield from undo()
    assert names()==["Paint","Fill","Levels"] and np.array_equal(paint,canvas())
    yield from undo(True)
    assert names()==["Fill","Levels","Paint"] and np.array_equal(paint,canvas())
    yield from key("DOWN_ARROW","alt")
    assert names()==["Fill","Paint","Levels"] and layer().mask_index==1
    yield from key("UP_ARROW","alt")
    assert names()==["Fill","Levels","Paint"] and layer().mask_index==2
    yield from key("D","ctrl")
    assert len(layer().masks)==4 and layer().mask_index==3
    assert current().image!=layer().masks[2].image and np.array_equal(paint,canvas())
    yield from key("DEL")
    assert names()==["Fill","Levels","Paint"] and len(ctx.active_object.active_material.spp_layers)==1
    assert np.array_equal(paint,canvas())
    yield from hit(("FX","BASE"))
    assert not canvas()[:,:,0].any()
    yield from hit(("EFFECT",1))
    assert current().live
    yield from hit(("TOOL","PAINT"),"VIEW_3D")
    assert layer().mask_index==2 and len(layer().masks)==4
    assert not canvas()[:,:,3].any()
    yield from hit(("FX_OPEN",0))
    assert ctx.active_object.active_material.spp_target=="CONTENT"
    yield from hit(("FX_OPEN",0))
    assert ctx.active_object.active_material.spp_target=="MASK"
    assert not interaction._errors and not sheet_render._warned
    assert not any(cache.mask_error for cache in interaction._gpu.values())
    print("PASS GUI inline effect creation, paint and erase, Levels, undo, drags and keyboard edits",flush=True)


run(exercise())
