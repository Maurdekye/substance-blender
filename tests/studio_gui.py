"""Opt-in Blender window test. Run only in a disposable factory-startup process."""
from pathlib import Path
import sys
import bpy
import numpy as np

required = {"--factory-startup", "--disable-autoexec", "--enable-event-simulate", "--studio-test"}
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


run(exercise())
