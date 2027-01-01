"""Opt-in Blender window test. Run only in a disposable factory-startup process."""
from pathlib import Path
import sys
import traceback
import bpy
import numpy as np

required = {"--factory-startup", "--disable-autoexec", "--enable-event-simulate", "--studio-test"}
if bpy.app.background or bpy.data.filepath or not required.issubset(sys.argv):
    raise RuntimeError("See docs/format.md for the standalone graphical test command")

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
import io_scene_spp as addon
from io_scene_spp import deck, graph, interaction, projection, sheet, sheet_render, targets, tools, workspace

addon.register()
ctx = bpy.context
ctx.preferences.view.show_splash = False


def find_area(role):
    return next(area for area in ctx.screen.areas if deck.kind(area) == role)


def center(role="VIEW_3D"):
    with workspace.override(ctx,find_area(role)):
        region = ctx.region
        return region.x+region.width//2, region.y+region.height//2


def button(action, role):
    with workspace.override(ctx,find_area(role)):
        page = interaction.region(ctx)
        for hit in page["hits"]:
            if hit.action == action:
                x,y,w,h = hit.box
                scale = page["scale"]
                r = ctx.region
                return round(r.x+(x+w/2)*scale), round(r.y+r.height-(y+h/2)*scale)
        raise AssertionError(("Missing control",action,role))


def event(xy,key="MOUSEMOVE",value="NOTHING",**kwargs):
    ctx.window.event_simulate(type=key,value=value,x=xy[0],y=xy[1],**kwargs)


def drag(start,end=None):
    event(start)
    yield .11
    event(start,"LEFTMOUSE","PRESS")
    yield .09
    if end:
        for i in range(1,7):
            event(tuple(round(a+(b-a)*i/6) for a,b in zip(start,end)))
            yield .05
    event(end or start,"LEFTMOUSE","RELEASE")
    yield .45
    assert not interaction._errors


def hit(action,role=deck.DOCK):
    yield from drag(button(action,role))


def undo(redo=False):
    xy = button(("POP","VIEW"),deck.DOCK)
    event(xy)
    yield .13
    event(xy,"LEFT_CTRL","PRESS",ctrl=True)
    if redo:
        event(xy,"LEFT_SHIFT","PRESS",ctrl=True,shift=True)
    yield .08
    event(xy,"Z","PRESS",ctrl=True,shift=redo)
    yield .08
    event(xy,"Z","RELEASE",ctrl=True,shift=redo)
    if redo:
        event(xy,"LEFT_SHIFT","RELEASE",ctrl=True)
    event(xy,"LEFT_CTRL","RELEASE")
    yield .6


def canvas():
    mat = ctx.active_object.active_material
    image = ctx.tool_settings.image_paint.canvas
    assert ctx.mode == "PAINT_TEXTURE" and targets.session(ctx,mat)
    assert image and image == targets.current(mat)[0]
    return projection.rgba(image)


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
    yield from hit(("ADD","PAINT"))
    prefs = ctx.tool_settings.image_paint.unified_paint_settings
    prefs.use_unified_size = True
    prefs.size = 21
    yield from hit(("TOOL","PAINT"),"VIEW_3D")
    assert not canvas()[:,:,3].any()
    x,y = center()
    yield from drag((x-85,y),(x+75,y+45))
    paint = canvas()
    assert paint[:,:,3].any()
    yield from hit(("ADD","BLACK"))
    assert not canvas()[:,:,0].any()
    yield from hit(("INK","WHITE"))
    yield from drag((x-73,y-5),(x+70,y+23))
    mask = canvas()
    assert mask[:,:,0].any()
    for _ in range(4):
        yield from undo()
    for _ in range(4):
        yield from undo(True)
    assert np.array_equal(canvas(),mask)
    mat = ctx.active_object.active_material
    assert np.array_equal(projection.rgba(graph.selected(mat).paint),paint)
    yield from hit(("ADD","FOLDER"))
    assert mat.spp_layers[0].folder
    yield from drag(button(("ROW",1),deck.DOCK),button(("ROW",0),deck.DOCK))
    assert mat.spp_layers[1].depth==1
    yield from undo()
    assert ctx.active_object.active_material.spp_layers[1].depth==0
    yield from undo(True)
    assert ctx.active_object.active_material.spp_layers[1].depth==1
    yield from hit(("TARGET",1,"MASK"))
    assert np.array_equal(canvas(),mask)
    yield from drag(button(("TARGET",1,"MASK"),deck.DOCK),button(("ROW",0),deck.DOCK))
    mat = ctx.active_object.active_material
    assert mat.spp_index==0 and mat.spp_layers[0].mask!=mat.spp_layers[1].mask
    assert np.array_equal(canvas(),mask)
    yield from undo()
    assert not ctx.active_object.active_material.spp_layers[0].mask
    yield from hit(("TARGET",1,"MASK"))
    yield from hit(("VIEW","SPLIT"),"VIEW_3D")
    yield .75
    assert not sheet_render._warned
    assert ctx.window.as_pointer() in sheet_render._buffers
    for style in ("ISLANDS","WIRE","OFF"):
        with workspace.override(ctx,find_area("IMAGE_EDITOR")):
            assert sheet.wire(ctx)==style
        yield from hit(("UV",),"IMAGE_EDITOR")
    # A neutral height map is 50% on screen. Check the window framebuffer
    # as well as the linear buffers tested in preview_gui.py.
    values = []
    def screen_pixel():
        import gpu
        r = ctx.region
        buffer = gpu.state.active_framebuffer_get().read_color(
            r.width//2,r.height//2,1,1,3,0,"FLOAT")
        values.append(buffer.to_list()[0][0])
    mat = ctx.active_object.active_material
    mat.spp_display_channel = "height"
    handle = bpy.types.SpaceImageEditor.draw_handler_add(screen_pixel,(),"WINDOW","POST_PIXEL")
    try:
        find_area("IMAGE_EDITOR").tag_redraw()
        yield .5
        assert values and np.allclose(values[-1],.5,atol=.01),values[-1:]
    finally:
        bpy.types.SpaceImageEditor.draw_handler_remove(handle,"WINDOW")
        mat.spp_display_channel = "LIT"
        deck.refresh(ctx)
    yield .3
    yield from hit(("SHEET","TARGET"),"IMAGE_EDITOR")
    assert ctx.window.as_pointer() not in sheet_render._buffers
    yield from hit(("SHEET","STACK"),"IMAGE_EDITOR")
    assert ctx.window.as_pointer() in sheet_render._buffers
    assert np.array_equal(canvas(),mask)
    x,y = center("IMAGE_EDITOR")
    yield from drag((x-50,y+26),(x+40,y-29))
    assert not np.array_equal(canvas(),mask)
    yield from hit(("TOOL","ERASE"),"VIEW_3D")
    assert tools.mode(ctx) == "ERASE"
    yield from hit(("TOOL","PAINT"),"VIEW_3D")
    yield from hit(("TAB","BRUSH"),deck.SHELF)
    yield from hit(("ASSET","BRUSH","SOFT"),deck.SHELF)
    assert ctx.tool_settings.image_paint.brush.get("_spp_asset") == "SOFT"
    yield from hit(("TAB","STENCIL"),deck.SHELF)
    yield from hit(("ASSET","STENCIL","PAW"),deck.SHELF)
    assert ctx.tool_settings.image_paint.brush.mask_texture_slot.mask_map_mode == "STENCIL"
    yield from hit(("TAB","IMAGE"),deck.SHELF)
    yield from hit(("ASSET","IMAGE","ORBIT"),deck.SHELF)
    yield from drag(center())
    assert graph.selected(ctx.active_object.active_material).source == "DECAL"
    assert not interaction._errors and not sheet_render._warned
    print("PASS GUI paint, mask, folder drag, undo, redo, UV stack, brush, stencil and decal",flush=True)


steps = exercise()


def advance():
    try:
        return next(steps)
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        bpy.ops.wm.quit_blender()


bpy.app.timers.register(advance,first_interval=.5)
