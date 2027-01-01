"""Opt-in Blender window test. Run only in a disposable factory-startup process."""
from pathlib import Path
import sys
import bpy
import numpy as np

required = {"--factory-startup", "--disable-autoexec", "--enable-event-simulate", "--preset-test"}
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

from tempfile import TemporaryDirectory
from preset_fixture import preset
from io_scene_spp import shapes, brush_assets, brush_panel, brush_settings, tip_stack, palette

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
    with TemporaryDirectory(dir=root/"work") as tmp:
        folder = Path(tmp)
        plain = preset(folder/"Stripe.sppr",bitmap=True)
        other = preset(folder/"Shade.sppr",smear=True)
        with workspace.override(ctx,find_area("VIEW_3D")):
            untouched = canvas()
            assert bpy.ops.import_scene.painter_brushes(directory=str(folder),
                files=[{"name":p.name} for p in (plain,other)])=={"FINISHED"}
            assert np.array_equal(untouched,canvas())
        yield .52
        assert wm.spp_brush_category=="IMPORTED"
        assert button(("PRESET_IMPORT",),deck.SHELF)
        search = button(("BRUSH_FILTER",),deck.SHELF)
        yield from drag(search)
        for ch in "stri":
            event(search,ch.upper(),"PRESS",unicode=ch)
            event(search,ch.upper(),"RELEASE")
            yield .064
        assert wm.spp_brush_search=="stri",wm.spp_brush_search
        yield from press(search,"RET")
        yield from press(search,"ESC")
        yield .32
        entry = palette.entries(ctx,{},"BRUSH")
        assert len(entry)==1
        yield from hit(entry[0][2],deck.SHELF)
        assert brush().get("spp_preset_bitmap")
        yield from hit(("BRUSH_CLEAR",),deck.SHELF)
        assert wm.spp_brush_category=="ALL"
        assert not wm.spp_brush_search
        wm.spp_brush_search = "avatar"
        yield .42
        assert button(("ASSET","BRUSH","FLUFF"),deck.SHELF)
        wm.spp_brush_search = ""
        yield .31
        image = settings.canvas
        for role in ("IMAGE_EDITOR","VIEW_3D"):
            with workspace.override(ctx,find_area(role)):
                xy = (ctx.region.width/2,ctx.region.height/2)
                if role=="IMAGE_EDITOR":
                    xy = ctx.region.view2d.view_to_region(.45,.45,clip=False)
                stroke = [dict(name="stroke",mouse=xy,mouse_event=xy,pressure=1.,size=36,location=(0,0,0),
                               x_tilt=0,y_tilt=0,time=0.,is_start=True)]
                mat = ctx.active_object.active_material
                palette.select_brush(ctx,mat,"LOCAL",entry[0][2][-1])
                for key in ("IMPORTED",*shapes.TIPS):
                    if key!="IMPORTED":
                        palette.select_brush(ctx,mat,"BRUSH",key)
                    assert bpy.ops.spp.brush_value(key="size",value=36)=={"FINISHED"}
                    if key!="IMPORTED":
                        assert bpy.ops.spp.brush_value(key="strength",value=100)=={"FINISHED"}
                    image.pixels.foreach_set(np.zeros(len(image.pixels),dtype="f"))
                    image.update()
                    ctx.view_layer.update()
                    assert bpy.ops.paint.image_paint(stroke=stroke)=={"FINISHED"}
                    a = canvas()[:,:,3]
                    assert np.isfinite(a).all() and a.max()>.05 and np.count_nonzero(a>.025)>2, (role,key,a.max())
                    if key=="IMPORTED":
                        print("Stripe peak",role,a.max(),np.count_nonzero(a>.025),flush=True)
                        assert abs(float(a.max())-.8*.67)<.015
                print("Checked paint",role,len(shapes.TIPS)+1,flush=True)
            yield .41
        with workspace.override(ctx,find_area("VIEW_3D")):
            bpy.ops.object.mode_set(mode="OBJECT")
        yield .45
    assert not interaction._errors and not sheet_render._warned
    print("PASS GUI import, filtering, clicking, 3D and UV strokes, all built-in tips",flush=True)


run(exercise())
