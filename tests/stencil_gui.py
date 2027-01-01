"""Opt-in Blender window test. Run only in a disposable factory-startup process."""
from pathlib import Path
import sys
import bpy
import numpy as np

required = {"--factory-startup", "--disable-autoexec", "--enable-event-simulate", "--stencil-test"}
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

from io_scene_spp import brush_assets, tip_stack, palette, stencil_view as view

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
        rv.view_distance = 1.4
        rv.update()
        bpy.ops.ed.undo_push(message="Synthetic studio scene")
    yield .4
    yield from hit(("ADD","PAINT"))
    yield from hit(("VIEW","SPLIT"),"VIEW_3D")
    yield 1.1
    assert ctx.mode=="PAINT_TEXTURE"
    settings = ctx.tool_settings.image_paint
    prefs = settings.unified_paint_settings
    prefs.use_unified_size = prefs.use_unified_strength = prefs.use_unified_color = True
    prefs.size,prefs.strength,prefs.color = 26,1.,(.82,.24,.12)

    before = canvas()
    yield from hit(("TAB","BRUSH"),deck.SHELF)
    yield from hit(("ASSET","BRUSH","ROUND"),deck.SHELF)
    yield from hit(("TAB","STENCIL"),deck.SHELF)
    yield from hit(("ASSET","STENCIL","PAW"),deck.SHELF)
    b = brush()
    assert view.enabled(b)
    cursor = settings.show_brush
    yield from hit(("BR_OP","STENCIL"),"VIEW_3D")
    yield from hit(("BR_OP","TILE_X"),"VIEW_3D")
    assert view.repeat(b)==view.X
    view.resize(b,(68.,68.))
    with workspace.override(ctx,find_area("VIEW_3D")):
        b.mask_stencil_pos = ctx.region.width/2,ctx.region.height/2
    original = view.read(b)
    yield from hit(("BR_OP","POSITION"),"VIEW_3D")
    assert not settings.show_brush and interaction.state(ctx).get("stencil_edit")
    assert "brush_host" not in interaction.state(ctx)
    yield from hit(("TRACE","Y"),"VIEW_3D")
    assert view.repeat(b)==3
    x,y = button(("TRACE","MOVE"),"VIEW_3D")
    yield from drag((x,y),(x+40,y+20))
    assert np.allclose(np.subtract(view.read(b).center,original.center),(40,20),atol=1.)
    x,y = button(("TRACE","SIZE"),"VIEW_3D")
    yield from drag((x,y),(x-22,y-22))
    assert view.dimension(b)[0]>84
    x,y = button(("TRACE","TURN"),"VIEW_3D")
    yield from drag((x,y),(x+70,y-50))
    assert not np.isclose(view.read(b).angle,0.)
    yield from hit(("TRACE","RESET"),"VIEW_3D")
    assert view.read(b).angle==0. and view.repeat(b)==3
    yield from hit(("TRACE","CANCEL"),"VIEW_3D")
    assert view.read(b)==original and settings.show_brush==cursor
    assert not interaction.state(ctx).get("stencil_edit")

    def pull(start,end,key,shift=False):
        event(start,shift=shift)
        yield .09
        event(start,key,"PRESS",shift=shift)
        yield .1
        event(end,shift=shift)
        yield .1
        event(end,key,"RELEASE",shift=shift)
        yield .17

    for role in ("VIEW_3D","IMAGE_EDITOR"):
        x,y = center(role)
        with workspace.override(ctx,find_area(role)):
            b.mask_stencil_pos = ctx.region.width/2,ctx.region.height/2
            b.mask_texture_slot.angle = 0
            view.resize(b,(68.,68.))
            init = view.read(b)
        event((x,y))
        yield .11
        event((x,y),"S","PRESS")
        yield .17
        assert interaction.state(ctx)["stencil_edit"]["area"]==find_area(role).as_pointer()
        yield from pull((x+95,y),(x+12,y+88),"LEFTMOUSE",True)
        assert np.isclose(view.read(b).angle,np.pi/2),(role,view.read(b))
        yield from pull((x+95,y),(x+130,y+38),"MIDDLEMOUSE")
        assert np.allclose(np.subtract(view.read(b).center,init.center),(35,38),atol=1.)
        yield from pull((x+95,y),(x+150,y),"RIGHTMOUSE")
        assert view.dimension(b)[0]>82
        width = view.dimension(b)[0]
        event((x,y),"WHEELUPMOUSE","PRESS")
        yield .14
        assert view.dimension(b)[0]>width
        yield from press((x,y),"RIGHT_ARROW")
        assert np.allclose(np.subtract(view.read(b).center,init.center),(36,38),atol=1.)
        moved = view.read(b)
        if role=="IMAGE_EDITOR":
            yield from press((x,y),"ESC")
        event((x,y),"S","RELEASE")
        yield .33
        assert view.read(b)==(init if role=="IMAGE_EDITOR" else moved)
        assert not interaction.state(ctx).get("stencil_edit") and settings.show_brush==cursor
        assert np.array_equal(before,canvas())
    # Verify actual painted and erased pixels on either side of the original tile.
    with workspace.override(ctx,find_area("VIEW_3D")):
        tip_stack.unmount(ctx)
        mat = ctx.active_object.active_material
        full = np.ones((96,96),dtype="f")
        base = brush_assets.create(ctx,"Solid",full)
        base.curve_distance_falloff_preset = "CONSTANT"
        base.use_smooth_stroke = base.use_pressure_size = base.use_pressure_strength = False
        stencil = brush_assets.create(ctx,"Center",full,screen=True)
        tip_stack.mount(stencil,base)
        view.resize(stencil,(50.,50.))
        view.toggle(stencil,view.X)
        prefs.size = 16
    yield .42
    image = settings.canvas
    for role in ("VIEW_3D","IMAGE_EDITOR"):
        with workspace.override(ctx,find_area(role)):
            xy = (ctx.region.width/2,ctx.region.height/2)
            if role=="IMAGE_EDITOR":
                xy = ctx.region.view2d.view_to_region(.45,.45,clip=False)
            stroke = [dict(name="stroke",mouse=xy,mouse_event=xy,pressure=1.,size=16,location=(0,0,0),
                           x_tilt=0,y_tilt=0,time=0.,is_start=True)]
            for mode in ("PAINT","ERASE","PAINT"):
                tools.brush_mode(ctx,mat,mode)
                for dx,dy in ((0,0),(100,0),(-200,0),(0,100)):
                    brush().mask_stencil_pos = xy[0]+dx,xy[1]+dy
                    start = float(mode=="ERASE")
                    image.pixels.foreach_set(np.full(len(image.pixels),start,dtype="f"))
                    image.update()
                    ctx.view_layer.update()
                    assert bpy.ops.paint.image_paint(stroke=stroke)=={"FINISHED"}
                    delta = abs(canvas()[:,:,3]-start)
                    assert abs(delta.max()-(0. if dy else 1.))<.01,(role,mode,dx,dy,delta.max())
    assert not interaction._errors and not sheet_render._warned and not view._warned
    with workspace.override(ctx,find_area("VIEW_3D")):
        tip_stack.unmount(ctx)
        bpy.ops.object.mode_set(mode="OBJECT")
    yield .4
    print("PASS GUI stencil handles, cancel, S gestures, snapping, placement and both views",flush=True)


run(exercise())
