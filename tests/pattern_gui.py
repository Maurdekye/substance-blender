"""Opt-in Blender window test. Run only in a disposable factory-startup process."""
from pathlib import Path
import sys
import bpy
import numpy as np

required = {"--factory-startup", "--disable-autoexec", "--enable-event-simulate", "--pattern-test"}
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


from io_scene_spp import pattern_edit as edit, pattern_transform as pose


def current_image():
    return targets.current(ctx.active_object.active_material)[0]


def check_frame():
    with workspace.override(ctx,find_area("IMAGE_EDITOR")):
        uv = ctx.region.view2d
        return (uv.view_to_region(0,0,clip=False),uv.view_to_region(1,1,clip=False))


def slide(key,amount,cancel=False,precise=False):
    image = current_image()
    saved = projection.rgba(image)
    original = check_frame()
    before = edit.config(current()).copy()
    x,y = button(("TUNE",key),deck.DOCK)
    last = (x+amount,y)
    event((x,y))
    yield .1
    if precise:
        event((x,y),"LEFT_SHIFT","PRESS",shift=True)
        yield .09
    event((x,y),"LEFTMOUSE","PRESS",shift=precise)
    yield .1
    event(last,shift=precise)
    yield .45
    plan = edit._current
    assert plan and plan.node.image==plan.proxy
    assert image==current_image() and plan.data!=before and plan.before==before
    assert plan.preview_size==512 and check_frame()==original,(check_frame(),original)
    with workspace.override(ctx,find_area("IMAGE_EDITOR")):
        assert ctx.space_data.image==image
        assert edit.target_preview(ctx,plan.mat)==plan.proxy
        assert not interaction.state(ctx).get("uv_note")
    assert np.array_equal(saved,projection.rgba(image))
    if ctx.mode=="PAINT_TEXTURE":
        assert ctx.tool_settings.image_paint.canvas==image
    after = plan.data.copy()
    if cancel:
        event(last,"ESC","PRESS",shift=precise)
        yield .12
        event(last,"ESC","RELEASE",shift=precise)
    event(last,"LEFTMOUSE","RELEASE",shift=precise)
    if precise:
        event(last,"LEFT_SHIFT","RELEASE")
    yield .7
    assert check_frame()==original and edit._current is None,(check_frame(),original)
    assert not bpy.data.images.get("Mask preview")
    assert not sheet_render._warned and not interaction._errors
    if cancel:
        assert current_image()==image and edit.config(current())==before
        assert np.array_equal(saved,projection.rgba(image))
    else:
        assert edit.config(current())==after
        assert not np.array_equal(saved,projection.rgba(current_image()))
    print("SLIDE",key,amount,precise,cancel,before[key],after[key],original,flush=True)
    return after[key]-before[key]


def escape(xy):
    event(xy,"ESC","PRESS")
    yield .12
    event(xy,"ESC","RELEASE")
    yield .25


def gesture(handle,dx,dy,cancel=False,snap=False):
    start = button(("HANDLE",*handle),"IMAGE_EDITOR")
    x,y = start
    end = x+dx,y+dy
    before = canvas()
    frame = check_frame()
    event(start)
    yield .12
    event(start,"LEFTMOUSE","PRESS",ctrl=snap)
    yield .1
    event(end,ctrl=snap)
    yield .35
    assert pose.active(ctx) and edit._current and edit._current.handle==handle[0]
    assert check_frame()==frame and np.array_equal(before,canvas())
    d = edit._current.data.copy()
    if cancel:
        yield from escape(end)
    event(end,"LEFTMOUSE","RELEASE",ctrl=snap)
    yield .6
    assert not edit._current and pose.active(ctx)
    assert np.array_equal(before,canvas())==cancel and check_frame()==frame
    if not cancel:
        assert edit.config(current())==d
    print("HANDLE",handle,d["offset_x"],d["offset_y"],d["angle"],d["scale"],d["scale_y"],flush=True)
    return d


def exercise():
    with workspace.override(ctx,find_area("VIEW_3D")):
        bpy.ops.mesh.primitive_uv_sphere_add(location=(0,0,3))
        assert bpy.ops.spp.new_material() == {"FINISHED"}
        mat = ctx.active_object.active_material
        mat.spp_size = "1024"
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
    yield from hit(("TAB","MASK"),deck.SHELF)
    yield from hit(("ASSET","MASK","DOTS"),deck.SHELF)
    assert len(layer().masks)==1
    yield from hit(("VIEW","SPLIT"),"VIEW_3D")
    yield 1.3
    yield from hit(("EFFECT",0))
    assert ctx.mode=="PAINT_TEXTURE"
    before = canvas()
    delta = yield from slide("angle",25,True)
    assert np.array_equal(before,canvas())
    fine = yield from slide("angle",25,True,True)
    assert np.isclose(fine,.1*delta)
    with workspace.override(ctx,find_area("IMAGE_EDITOR")):
        bpy.ops.image.view_pan(offset=(39,-54))
    yield .45
    yield from slide("width",-15)
    edited = canvas()
    assert not np.array_equal(edited,before) and len(layer().masks)==1
    yield from undo()
    assert np.array_equal(before,canvas()) and len(layer().masks)==1
    yield from undo(True)
    assert np.array_equal(edited,canvas()) and len(layer().masks)==1
    yield from hit(("SHEET","TARGET"),"IMAGE_EDITOR")
    assert not ctx.workspace["_spp_combined_uv"]
    yield from hit(("TUNE_PAGE","UV"))
    yield from slide("offset_y",14)
    assert len(layer().masks)==1
    yield from hit(("SHEET","STACK"),"IMAGE_EDITOR")
    yield from hit(("TUNE_PAGE","TONE"))
    yield from slide("balance",-16,True)
    yield from hit(("TUNE_PAGE","SHAPE"))
    xy = button(("TUNE","angle"),deck.DOCK)
    yield from drag(xy)
    event(xy,"ESC","PRESS")
    yield .2
    event(xy,"ESC","RELEASE")
    yield .4
    assert not edit._current and not interaction._errors
    yield from hit(("POSITION",),"IMAGE_EDITOR")
    assert pose.active(ctx)
    yield from gesture(("MOVE","P"),30,43,True)
    d = yield from gesture(("MOVE","P"),30,43,snap=True)
    assert (d["offset_x"]*16).is_integer() and (d["offset_y"]*16).is_integer()
    d = yield from gesture(("ROTATE","R"),47,20,snap=True)
    assert np.isclose(d["angle"]*12/np.pi,1.)
    a = yield from gesture(("SIZE","RT"),27,16)
    assert a["scale"]<d["scale"] and a["scale_y"]<d["scale_y"]
    b = yield from gesture(("U","R"),-22,-6)
    assert b["scale"]>a["scale"] and b["scale_y"]==a["scale_y"]
    d = yield from gesture(("V","T"),-9,20)
    assert d["scale"]==b["scale"] and d["scale_y"]<b["scale_y"]
    yield from hit(("POSITION_CENTER",),"IMAGE_EDITOR")
    assert all(edit.config(current())[prop]==0 for prop in ("offset_x","offset_y"))
    yield from escape(center("IMAGE_EDITOR"))
    assert not pose.active(ctx) and len(layer().masks)==1
    clean = canvas()
    yield from undo()
    assert edit.config(current())==d
    yield from undo(True)
    assert np.array_equal(clean,canvas())

    # Painting after a transform must reach the generated image, and stay recoverable.
    yield from hit(("POSITION",),"IMAGE_EDITOR")
    assert pose.active(ctx)
    yield from hit(("INK","WHITE"))
    assert not pose.active(ctx)
    x,y = center("IMAGE_EDITOR")
    yield from drag((x-67,y-13),(x+67,y+12))
    painted = canvas()
    assert not np.array_equal(clean,painted)
    yield from hit(("TUNE_PAGE","SHAPE"))
    yield from slide("angle",-8)
    assert len(layer().masks)==2 and not layer().masks[0].visible
    assert np.array_equal(painted,projection.rgba(layer().masks[0].image))
    yield from undo()
    assert len(layer().masks)==1 and np.array_equal(canvas(),painted)
    assert not interaction._errors and not sheet_render._warned
    assert not any(cache.mask_error for cache in interaction._gpu.values())
    print("PASS GUI preview, fine drag, Escape, undo, redo, numeric, transform, brush backup, stable Stack and Target zoom",flush=True)


run(exercise())
