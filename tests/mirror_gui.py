"""Opt-in Blender window test. Run only in a disposable factory-startup process."""
from pathlib import Path
import sys
import bpy
import numpy as np

required = {"--factory-startup", "--disable-autoexec", "--enable-event-simulate", "--mirror-test"}
if bpy.app.background or bpy.data.filepath or not required.issubset(sys.argv):
    raise RuntimeError("See docs/format.md for the standalone graphical test command")

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root),str(root/'tests')]
import io_scene_spp as addon
from io_scene_spp import deck, graph, interaction, workspace, gestures

addon.register()
ctx = bpy.context
ctx.preferences.view.show_splash = False


from studio_events import canvas, center, drag, event, find_area, hit, run

def press(point,key):
    event(point)
    yield .08
    event(point,key,"PRESS")
    yield .1
    event(point,key,"RELEASE")
    yield .33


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
    yield from press(center(),"L")
    assert ctx.active_object.data.use_mirror_x
    yield from drag(a,b)
    lower = canvas()[:128,:,3]
    left,right = lower[:,:128],lower[:,::-1][:,:128]
    assert left.max()>.35 and right.max()>.35
    assert np.abs(left-right).sum()/right.sum()<.03
    yield from hit(("TOOL","MIRROR"),"VIEW_3D")
    assert not ctx.active_object.data.use_mirror_x
    yield from drag(c,d)
    top = canvas()[128:,:,3]
    assert not top[:,:128].any() and top[:,128:].max()>.35
    assert not interaction._errors
    print("PASS GUI L, mirrored stroke, toolbar toggle and one-sided paint",flush=True)


run(exercise())
