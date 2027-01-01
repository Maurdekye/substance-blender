"""Opt-in Blender window test. Run only in a disposable factory-startup process."""
from pathlib import Path
import sys
import bpy
import numpy as np

required = {"--factory-startup", "--disable-autoexec", "--enable-event-simulate", "--preset-batch-test"}
if bpy.app.background or bpy.data.filepath or not required.issubset(sys.argv):
    raise RuntimeError("See docs/format.md for the standalone graphical test command")

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root),str(root/'tests')]
import io_scene_spp as addon
from io_scene_spp import deck, projection, workspace

addon.register()
ctx = bpy.context
ctx.preferences.view.show_splash = False


from studio_events import find_area, hit, run
from io_scene_spp import palette

source = next((arg.split("=",1)[1] for arg in sys.argv if arg.startswith("--brush-folder=")),"")
if not source or not (root/source).is_dir():
    raise RuntimeError("Pass --brush-folder=path to a folder of trusted .sppr presets")


def check_smudge(role,xy,image,settings):
    w,h = image.size
    yy,xx = np.ogrid[:h,:w]
    grid = ((xx//5+yy//7)%2).astype("f")
    pixels = np.ones((h,w,4),"f")
    pixels[:,:,0] = grid
    pixels[:,:,1] = 1.-grid
    image.pixels.foreach_set(pixels.ravel())
    image.update()
    ctx.view_layer.update()
    addon.unified.owner(settings,"size").size = 62
    stroke = []
    for i in range(26):
        pos = xy[0]-65+5*i,xy[1]-12+i
        stroke.append(dict(name="stroke",mouse=pos,mouse_event=pos,pressure=1.,size=62,location=(0,0,0),
                           x_tilt=0,y_tilt=0,time=i*.04,is_start=i==0))
    assert bpy.ops.paint.image_paint(stroke=stroke)=={"FINISHED"}
    moved = np.abs(projection.rgba(image)-pixels)
    changed = (moved[:,:,0]>.01).sum()
    print("SMUDGE",role,settings.brush.name,changed,round(float(moved.max()),4),flush=True)
    assert changed>12 and np.isfinite(moved).all()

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
        rv.view_distance = 4.2
        rv.update()
        bpy.ops.ed.undo_push(message="Synthetic studio scene")
    yield .4
    yield from hit(("ADD","PAINT"))
    yield from hit(("VIEW","SPLIT"),"VIEW_3D")
    yield 1.1
    assert ctx.mode=="PAINT_TEXTURE"
    settings = ctx.tool_settings.image_paint
    from io_scene_spp import preset_import
    import time
    image = settings.canvas
    with workspace.override(ctx,find_area("VIEW_3D")):
        mat = ctx.active_object.active_material
        files = sorted((root/source).glob('*.sppr'))
        mats = []
        bag,added,issues = preset_import.load(files,256,mats)
        assert len(bag)+len(mats)+sum(issues.values())==len(files)
        assert len(bag)>0
        print("LOADED",added,issues,"materials",len(mats),flush=True)
        preset_import.show(ctx,bag[0])
        start = time.perf_counter()
        for i in range(50):
            cards = palette.entries(ctx,{},"BRUSH")
        print("ENTRIES",len(cards),round((time.perf_counter()-start)*20,3),"ms",flush=True)
    yield .41
    for role in ("IMAGE_EDITOR","VIEW_3D"):
        with workspace.override(ctx,find_area(role)):
            xy = (ctx.region.width/2,ctx.region.height/2)
            if role=="IMAGE_EDITOR":
                xy = ctx.region.view2d.view_to_region(.45,.45,clip=False)
            stroke = [dict(name="stroke",mouse=xy,mouse_event=xy,pressure=1.,size=108,location=(0,0,0),
                         x_tilt=0,y_tilt=0,time=0.,is_start=True)]
            zero = np.zeros(len(image.pixels),dtype="f")
            out = np.empty_like(zero)
            blank = []
            draw = 0
            for idx,b in enumerate(bag):
                palette.select_brush(ctx,mat,"LOCAL",b.name)
                assert settings.brush==b
                if b.image_brush_type=="SMEAR":
                    check_smudge(role,xy,image,settings)
                    continue
                assert bpy.ops.spp.brush_value(key="size",value=108)=={"FINISHED"}
                image.pixels.foreach_set(zero)
                image.update()
                ctx.view_layer.update()
                assert bpy.ops.paint.image_paint(stroke=stroke)=={"FINISHED"}
                image.pixels.foreach_get(out)
                a = out[3::4]
                if a.max()<=0:blank.append((b.name,b["spp_preset_tip"],round(b.strength,3),round(b.jitter,3)))
                draw+=1
                if idx%55==0:print(role,idx,len(blank),flush=True)
            print("Checked paint",role,draw,len(blank),blank,flush=True)
            assert not blank
        yield .31
    with workspace.override(ctx,find_area("VIEW_3D")):
        bpy.ops.object.mode_set(mode="OBJECT")
    yield .4
    print("PASS GUI checked preset footprint",len(bag),flush=True)


run(exercise())
