"""Opt-in Blender window test. Run only in a disposable factory-startup process."""
from pathlib import Path
import sys
import bpy
import numpy as np

required = {"--factory-startup", "--disable-autoexec", "--enable-event-simulate", "--particle-test"}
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

from io_scene_spp import particle_tool as tool, particle_styles as styles
from mathutils import Quaternion
from tempfile import TemporaryDirectory
from io_scene_spp import material_preset
sys.path.insert(0,str(Path(__file__).parent))
from preset_fixture import preset


def key(xy,k,**args):
    event(xy)
    yield .08
    event(xy,k,"PRESS",**args)
    yield .08
    event(xy,k,"RELEASE",**args)
    yield .33
    assert not interaction._errors


def get():
    s = tool.active(ctx)
    assert s and not interaction._errors
    return s


def xy(u,v,role="VIEW_3D"):
    with workspace.override(ctx,find_area(role)):
        r = ctx.region
        surface = get().ensure(ctx).mesh
        k = surface.uv_point((u,v))
        assert k
        xy,ok = surface.screen(ctx,[surface.position(k)],[(u,v)])
        x,y = np.round(xy[0]).astype(int)
        assert ok[0] and 0<=x<r.width and 0<=y<r.height-46,(x,y,r.width,r.height)
        return int(x+r.x),int(y+r.y)


def layer():
    return graph.selected(ctx.active_object.active_material)


def exercise():
    with workspace.override(ctx,find_area("VIEW_3D")):
        bpy.ops.mesh.primitive_plane_add(location=(0,0,3))
        assert bpy.ops.spp.new_material()=={"FINISHED"}
        mat = ctx.active_object.active_material
        mat.spp_size = "512"
        assert bpy.ops.spp.workspace()=={"FINISHED"}
    yield 1.6
    assert deck.active(ctx)
    yield from hit(("ADD","PAINT"))
    yield from hit(("VIEW","SPLIT"),"VIEW_3D")
    yield 1.2
    with workspace.override(ctx,find_area("VIEW_3D")):
        rv = ctx.region_data
        rv.view_perspective = "ORTHO"
        rv.view_location = (0.,0.,3.)
        rv.view_rotation = Quaternion((1.,0.,0.,0.))
        rv.view_distance = 3.6
        rv.update()
        bpy.ops.ed.undo_push(message="Particle fixture")
    yield .44
    before = canvas()
    count = len(mat.spp_layers)

    opt = ctx.window_manager.spp_particles
    yield from hit(("PHYSICS","TOGGLE"),"VIEW_3D")
    s = get()
    assert not ctx.tool_settings.image_paint.show_brush and s and not s.gesture
    assert ctx.window_manager.spp_brush_category=="PHYSICS"
    yield from hit(("PHYSICS","PICK","FIBER"),deck.SHELF)
    assert opt.kind=="FIBER"
    assert opt.count==styles.settings("FIBER")["count"]
    start = button(("PHYSICS","TUNE","scale"),deck.DOCK)
    yield from drag(start,(start[0]+25,start[1]))
    assert opt.scale>1.,opt.scale
    opt.color = (.72,.22,.05)
    opt.vary = False
    here = xy(.25,.46)
    event(here)
    yield .12
    event(here,"LEFTMOUSE","PRESS")
    yield .47
    print("GESTURE",s.gesture,s.message,s.key,flush=True)
    g = s.gesture
    assert g and g.version and g.accelerate and not g.preview.failed and len(g.preview.draws)==2
    assert g.mask.any() and np.array_equal(before,canvas())
    # A single fast pointer event should cover the sweep in between.
    event(xy(.73,.46))
    yield .31
    assert len(g.marks)>=4 and g.mask[:,224:280].any() and np.array_equal(before,canvas())
    event(here,"ESC","PRESS")
    yield .08
    event(here,"ESC","RELEASE")
    event(here,"LEFTMOUSE","RELEASE")
    yield .36
    assert not get().gesture and np.array_equal(before,canvas())
    yield from drag(here,xy(.73,.45))
    a = canvas()
    print("PAINT",np.count_nonzero(a[:,:,3]),s.message,s.serial,flush=True)
    assert not s.gesture and s.serial==1 and np.count_nonzero(a[:,:,3])>100
    assert not np.array_equal(a,before) and len(mat.spp_layers)==count
    yield from undo()
    assert np.array_equal(canvas(),before)
    yield from undo(True)
    assert np.array_equal(canvas(),a)
    if not tool.active(ctx):
        yield from hit(("PHYSICS","TOGGLE"),"VIEW_3D")
    yield from hit(("PHYSICS","PICK","SPLAT"),deck.SHELF)
    yield from drag(xy(.41,.75,"IMAGE_EDITOR"))
    assert np.count_nonzero(canvas()[:,:,3])>np.count_nonzero(a[:,:,3])
    yield from hit(("ADD","BLACK"))
    mat = ctx.active_object.active_material
    assert mat.spp_target=="MASK"
    if not tool.active(ctx):
        yield from hit(("PHYSICS","TOGGLE"),"VIEW_3D")
    yield from hit(("PHYSICS","PICK","DRIP"),deck.SHELF)
    opt.value = 1.
    opt.vary = False
    prior = canvas()
    yield from drag(xy(.40,.40))
    stamp = canvas()
    assert stamp[:,:,0].max()>.2 and not np.array_equal(prior,stamp)
    yield from key(here,"X")
    assert opt.value<.01
    yield from drag(xy(.40,.40))
    assert canvas()[:,:,0].sum()<stamp[:,:,0].sum()
    yield from key(here,"ESC")
    assert not tool.active(ctx) and ctx.tool_settings.image_paint.show_brush
    with TemporaryDirectory(dir=root/"work") as temp:
        effect = preset(Path(temp)/"Fracture.sppr",physics=("EmitSingle","RcvGlass"))
        material = preset(Path(temp)/"Ruby.sppr",fill={1:(.95,.05,.14),128:(.21,)*3})
        with workspace.override(ctx,find_area("VIEW_3D")):
            assert bpy.ops.import_scene.painter_brushes(filepath=str(effect),activate=False)=={"FINISHED"}
        yield .6
        assert not tool.active(ctx) and ctx.window_manager.spp_brush_category=="IMPORTED"
        brush = next(b for b in bpy.data.brushes if "spp_particles" in b)
        yield from hit(("ASSET","LOCAL",brush.name),deck.SHELF)
        assert get().brush==brush.session_uid and opt.kind=="WEB"
        assert np.isclose(opt.flow,.8*.67)
        opt.value = 1.
        prior = canvas()
        yield from drag(xy(.63,.65))
        assert not np.array_equal(prior,canvas())
        yield from key(here,"ESC")
        assert not tool.active(ctx)
        with workspace.override(ctx,find_area("VIEW_3D")):
            assert bpy.ops.import_scene.painter_brushes(filepath=str(material))=={"FINISHED"}
        yield .6
        assert interaction.state(ctx)["tab"]=="SURFACE"
        local = next(material_preset.assets())
        yield from hit(("FINISH",material_preset.key(local)),deck.SHELF)
        assert np.allclose(layer().color,(.95,.05,.14)) and np.isclose(layer().rough,.21)
    assert not interaction._errors and not sheet_render._warned
    print("PASS GUI particles, live preview, cancellation, undo, redo, 3D + UV and mask ink",flush=True)


run(exercise())
