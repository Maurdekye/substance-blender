"""Opt-in Blender window test. Run only in a disposable factory-startup process."""
from pathlib import Path
import sys
import bpy
import numpy as np

required = {"--factory-startup", "--disable-autoexec", "--enable-event-simulate", "--symmetry-test"}
if bpy.app.background or bpy.data.filepath or not required.issubset(sys.argv):
    raise RuntimeError("See docs/format.md for the standalone graphical test command")

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root),str(root/'tests')]
import io_scene_spp as addon
from io_scene_spp import deck, interaction, workspace, gestures, mirror_guide, symmetry

# Observe calls from the registered GPU callbacks without injecting any
# additional events or replacing the actual paint behavior.
centers = []
cursor = []
ghosts = mirror_guide.ghost_centers
cursor_fn = mirror_guide.cursor


def record(ctx,xy,axes):
    result = ghosts(ctx,xy,axes)
    centers.append((tuple(xy),axes,[tuple(c) for c in result]))
    return result


def observe(*args):
    cursor.append(args)
    return cursor_fn(*args)


mirror_guide.ghost_centers = record
mirror_guide.cursor = observe
addon.register()
ctx = bpy.context
ctx.preferences.view.show_splash = False


from studio_events import button, canvas, center, drag, event, find_area, hit, run

def press(point,key,**kw):
    event(point)
    yield .08
    event(point,key,"PRESS",**kw)
    yield .1
    event(point,key,"RELEASE",**kw)
    yield .33


def check_rings(expected,radius):
    from tempfile import TemporaryDirectory
    with TemporaryDirectory() as folder:
        dest = Path(folder)/"cursors.png"
        bpy.ops.screen.screenshot(filepath=str(dest))
        picture = bpy.data.images.load(str(dest),check_existing=False)
        try:
            w,h = picture.size
            data = np.empty((h,w,4),dtype=np.float32)
            picture.pixels.foreach_get(data.ravel())
            for x,y in expected:
                # Each reflected outline should be mint on this gray plane.
                # Check visible pixels to catch coordinate-space and shader bugs.
                patch = data[y-18:y+19,x-18:x+19]
                v,u = np.where(patch[:,:,1]-patch[:,:,0]>.15)
                assert len(u)>20, (x,y,len(u))
                distance = np.hypot(u-17.5,v-17.5)
                assert abs(np.median(distance)-radius)<2, float(np.median(distance))
        finally:
            bpy.data.images.remove(picture)


def exercise():
    from mathutils import Quaternion, Vector
    from bpy_extras.view3d_utils import location_3d_to_region_2d
    with workspace.override(ctx,find_area("VIEW_3D")):
        bpy.ops.mesh.primitive_plane_add(location=(0.,0.,3.))
        assert bpy.ops.spp.new_material()=={"FINISHED"}
        ctx.active_object.active_material.spp_size = "256"
        assert bpy.ops.spp.workspace(solo="NEW")=={"FINISHED"}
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
    yield from hit(("ADD","PAINT"))
    with workspace.override(ctx,find_area("VIEW_3D")):
        rv = ctx.region_data
        rv.view_perspective = "ORTHO"
        rv.view_rotation = Quaternion((1,0,0,0))
        rv.view_location = (0,0,3)
        rv.view_distance = 3.2
        rv.update()
        gestures.size_parent(ctx.tool_settings.image_paint).size = 14
        def project(x,y):
            u,v = location_3d_to_region_2d(ctx.region,rv,Vector((x,y,3.)))
            return round(u+ctx.region.x),round(v+ctx.region.y)
        a,b = project(.54,-.42),project(.62,-.22)
        c,d = project(.54,.42),project(.62,.22)
    yield .5
    def setting(key):
        return button(("MIRROR_CFG",key),"VIEW_3D")
    yield from press(button(("TOOL","MIRROR"),"VIEW_3D"),"RIGHTMOUSE")
    assert not symmetry.active(ctx) and interaction.state(ctx).get("mirror_options")
    yield from drag(setting("X"))
    yield from drag(setting("Y"))
    assert symmetry.active(ctx)=="XY"
    assert mirror_guide.CACHE and not mirror_guide.FAILED,interaction._errors
    for key in ("plane","section","cursor","hide"):
        assert symmetry.option(ctx,key)
        yield from drag(setting(key))
        assert not symmetry.option(ctx,key)
        yield from drag(setting(key))
        assert symmetry.option(ctx,key)
    yield from press(center(),"ESC")
    assert not interaction.state(ctx).get("mirror_options")
    centers.clear()
    cursor.clear()
    event(a)
    yield .55
    with workspace.override(ctx,find_area("VIEW_3D")):
        r = ctx.region
        xy = (a[0]-r.x,a[1]-r.y)
        points = ghosts(ctx,xy,"XY")
        expected = [project(x,y) for x,y in ((-.54,-.42),(.54,.42),(-.54,.42))]
        assert len(points)==3
        for p in points:
            assert any(abs(p.x+r.x-u)<2 and abs(p.y+r.y-v)<2 for u,v in expected)
        print("CURSOR",xy,len(cursor),cursor[-2:],centers[-1:],flush=True)
        assert any(len(matches)==3 and point==xy for point,_,matches in centers),centers[-1:]
    check_rings(expected,7.)
    yield from drag(a,b)
    alpha = canvas()[:,:,3]
    quads = [alpha[y:y+128,x:x+128] for x in (0,128) for y in (0,128)]
    assert min(q.max() for q in quads)>.3 and max(q.sum() for q in quads)/min(q.sum() for q in quads)<1.05
    yield from press(center(),"L")
    assert not symmetry.active(ctx) and symmetry.remembered(ctx)=="XY"
    yield from press(center(),"L",shift=True)
    assert interaction.state(ctx).get("mirror_options")
    yield from drag(setting("TOGGLE"))
    assert symmetry.active(ctx)=="XY"
    yield from drag(setting("X"))
    assert symmetry.active(ctx)=="Y"
    yield from drag(setting("CLOSE"))
    assert not interaction.state(ctx).get("mirror_options")
    yield from press(center(),"FOUR")
    yield .45
    assert addon.region_tool.active(ctx)
    yield from press(button(("TOOL","MIRROR"),"VIEW_3D"),"RIGHTMOUSE")
    yield from drag(setting("Z"))
    assert symmetry.active(ctx)=="YZ"
    assert addon.region_tool.active(ctx) and interaction.state(ctx).get("mirror_options"),"before ESC"
    yield from press(center(),"ESC")
    assert addon.region_tool.active(ctx),"ESC closed fill"
    assert not interaction.state(ctx).get("mirror_options"),"ESC left panel open"
    yield from press(center(),"ESC")
    assert not addon.region_tool.active(ctx)
    assert not interaction._errors and not mirror_guide.FAILED
    print("PASS GUI mirror axes, actual paint, popover, preview, fill, options and shortcuts",flush=True)


run(exercise())
