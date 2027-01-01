"""Opt-in Blender window test. Run only in a disposable factory-startup process."""
from pathlib import Path
import sys
import bpy
import numpy as np

required = {"--factory-startup", "--disable-autoexec", "--enable-event-simulate", "--brush-test"}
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

from io_scene_spp import brush_assets, brush_panel, brush_settings, tip_stack, palette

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
    flags = addon.unified.flags(settings)
    flags.use_unified_size = flags.use_unified_strength = flags.use_unified_color = True
    prefs.size,prefs.strength,prefs.color = 26,1.,(.82,.24,.12)
    before = canvas()
    yield from hit(("TAB","BRUSH"),deck.SHELF)
    yield from hit(("ASSET","BRUSH","DASH"),deck.SHELF)
    yield from press(center(),"RIGHTMOUSE")
    assert interaction.state(ctx).get("brush_host")
    original = brush().use_pressure_size
    yield from hit(("BR_FLAG","size"),"VIEW_3D")
    assert brush().use_pressure_size!=original
    x,y = button(("BR_DRAG","PAD"),"VIEW_3D")
    yield from drag((x-75,y-9),(x+80,y+14))
    assert len(interaction.state(ctx)["brush_path"])>1
    yield from press((x,y),"RIGHTMOUSE")
    assert not interaction.state(ctx).get("brush_path")
    x,y = button(("BR_DRAG","MOVE"),"VIEW_3D")
    yield from drag((x,y),(x+75,y-64))
    assert button(("BR_DRAG","MOVE"),"VIEW_3D")[0]>x+50
    spacing = brush().spacing
    pos = button(("BR_VALUE","spacing"),"VIEW_3D")
    end = (pos[0]+42,pos[1])
    event(pos)
    yield .08
    event(pos,"LEFTMOUSE","PRESS")
    yield .08
    event(end)
    yield .18
    assert brush().spacing>spacing
    yield from press(end,"ESC")
    event(end,"LEFTMOUSE","RELEASE")
    yield .15
    assert brush().spacing==spacing
    yield from drag(pos,end)
    assert brush().spacing>spacing
    yield from hit(("BR_TAB","MOTION"),"VIEW_3D")
    steady = brush().use_smooth_stroke
    yield from hit(("BR_FLAG","lazy"),"VIEW_3D")
    assert brush().use_smooth_stroke!=steady
    assert np.array_equal(before,canvas())
    yield from press(center(),"ESC")
    assert not interaction.state(ctx).get("brush_host")
    save_button = button(("BR_OP","SAVE"),deck.SHELF)
    yield from drag(save_button)
    yield from press(save_button,"RET")
    assert brush().get(tip_stack.CUSTOM),brush().name
    name = brush().name
    assert tip_stack.tag(brush())=="DASH"
    assert button(("ASSET","LOCAL",name),deck.SHELF)
    yield from hit(("TAB","STENCIL"),deck.SHELF)
    yield from hit(("ASSET","STENCIL","PAW"),deck.SHELF)
    assert tip_stack.plain(brush()).name==name
    pos = tuple(brush().mask_stencil_pos)
    yield from hit(("TAB","BRUSH"),deck.SHELF)
    yield from hit(("ASSET","BRUSH","ROUND"),deck.SHELF)
    assert tip_stack.tag(brush())=="ROUND" and tuple(brush().mask_stencil_pos)==pos
    yield from hit(("BR_OP","STENCIL"),"IMAGE_EDITOR")
    yield from hit(("BR_OP","FIT"),"IMAGE_EDITOR")
    yield from hit(("BR_OP","CLOSE"),"IMAGE_EDITOR")
    spot = center("IMAGE_EDITOR")
    brush().mask_stencil_pos = (4,4)
    brush().mask_stencil_dimension = (15,15)
    brush().use_smooth_stroke = False
    yield from drag(spot)
    assert np.array_equal(before,canvas())
    event(spot,"N","PRESS")
    yield .25
    assert not brush().mask_texture and ctx.scene.spp_paint.muted_brush==brush()
    yield from drag(spot)
    event(spot,"N","RELEASE")
    yield .3
    assert brush().mask_texture and not ctx.scene.spp_paint.muted_brush
    painted = canvas()
    assert not np.array_equal(painted,before)
    yield from undo()
    assert np.array_equal(before,canvas())
    yield from undo(True)
    assert np.array_equal(painted,canvas())
    for role in ("VIEW_3D","IMAGE_EDITOR"):
        spot = center(role)
        event(spot)
        yield .13
        event(spot,"N","PRESS")
        yield .16
        assert not brush().mask_texture
        event(spot,"LEFTMOUSE","PRESS")
        yield .13
        event(spot,"N","RELEASE")
        yield .2
        event((spot[0]+28,spot[1]+5))
        yield .12
        event(spot,"LEFTMOUSE","RELEASE")
        yield .38
        assert brush().mask_texture and not ctx.scene.spp_paint.muted_brush
    yield from press(center(),"TWO")
    assert tools.mode(ctx)=="ERASE" and tip_stack.screen(brush())
    yield from press(center(),"ONE")
    assert tools.mode(ctx)=="PAINT" and tip_stack.screen(brush())
    yield from hit(("BR_OP","CLEAR"),"VIEW_3D")
    assert not tip_stack.screen(brush()) and tip_stack.tag(brush())=="ROUND"
    # Use a controlled tip and stencil to compare UV and model dabs.
    settings = ctx.tool_settings.image_paint
    prefs = settings.unified_paint_settings
    addon.unified.flags(settings).use_unified_strength = True
    prefs.strength = 1.
    with workspace.override(ctx,find_area("VIEW_3D")):
        mat = ctx.active_object.active_material
        base = brush_assets.create(ctx,"Half",np.full((96,96),.5,dtype="f"))
        base.curve_distance_falloff_preset = "CONSTANT"
        base.use_smooth_stroke = base.use_pressure_size = base.use_pressure_strength = False
        mat.spp_stamp = graph.make_image("Half stencil",128,.5)
        mat.spp_stamp["_spp_user_stamp"] = True
        palette.select_brush(ctx,mat,"STENCIL_FILE",str(mat.spp_stamp.session_uid))
    yield .4
    image = settings.canvas
    for role in ("IMAGE_EDITOR","VIEW_3D"):
        with workspace.override(ctx,find_area(role)):
            xy = (ctx.region.width/2,ctx.region.height/2)
            if role=="IMAGE_EDITOR":
                xy = ctx.region.view2d.view_to_region(.45,.45,clip=False)
            stroke = [dict(name="stroke",mouse=xy,mouse_event=xy,pressure=1.,size=28,location=(0,0,0),
                           x_tilt=0,y_tilt=0,time=0.,is_start=True)]
            for mode in ("PAINT","ERASE"):
                tools.brush_mode(ctx,mat,mode)
                b = brush()
                for offset,flow in ((0,1.),(0,.5),(140,1.)):
                    b.mask_stencil_pos = (xy[0]+offset,xy[1])
                    b.mask_stencil_dimension = (32.,32.)
                    assert bpy.ops.spp.brush_value(key="strength",value=flow*100)=={"FINISHED"}
                    start = 1. if mode=="ERASE" else 0.
                    image.pixels.foreach_set(np.full(len(image.pixels),start,dtype="f"))
                    image.update()
                    ctx.view_layer.update()
                    assert bpy.ops.paint.image_paint(stroke=stroke)=={"FINISHED"}
                    delta = abs(canvas()[:,:,3]-start)
                    expected = 0 if offset else .25*flow
                    assert abs(delta.max()-expected)<.009,(role,mode,offset,flow,delta.max())
    assert not interaction._errors and not sheet_render._warned
    print("PASS GUI settings, sketch, Escape, save, switch, hold N, undo, redo, 3D and UV coverage",flush=True)
    with workspace.override(ctx,find_area("VIEW_3D")):
        tools.brush_mode(ctx,mat,"PAINT")
        tip_stack.unmount(ctx)
        bpy.ops.object.mode_set(mode="OBJECT")
    yield .4


run(exercise())
