"""Opt-in. Simulated clicks inside a private Blender window."""
from pathlib import Path
import sys

import bpy
import numpy as np

required = {"--factory-startup","--disable-autoexec","--enable-event-simulate","--adaptive-test"}
if bpy.app.background or bpy.data.filepath or not required.issubset(sys.argv):
    raise RuntimeError("Use a clean standalone Blender window for this test")

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root),str(root/"tests")]
import io_scene_spp as addon
from io_scene_spp import deck, graph, interaction, source_view as source, targets, workspace
from io_scene_spp import detail, projection, quick_match, sheet

addon.register()
ctx = bpy.context
ctx.preferences.view.show_splash = False
from studio_events import button,canvas,center,drag,event,find_area,hit,run,undo


def mat():
    return ctx.active_object.active_material


def configure():
    bpy.ops.mesh.primitive_plane_add()
    assert bpy.ops.spp.new_material()=={"FINISHED"}
    m = mat()
    m.spp_ready = False
    m.spp_rebuild_size = m.spp_size = "256"
    m.spp_layers.clear()
    m.spp_source.clear()
    for name,depth,folder,mask,col in [
        ("Jacket",0,True,False,None),("Patch",1,False,True,(.91,.25,.074)),
        ("Seams",1,True,False,None),("Thread",2,False,False,(.9,.7,.42)),
        ("Lining",0,False,False,(.025,.1,.23))]:
        row = m.spp_source.add()
        row.name,row.depth,row.folder,row.masked = name,depth,folder,mask
        row.enabled = True
        row.initial = True
        row.fill = not folder
        if name=="Seams":
            row["collapsed"] = True
        if col:
            row["color"] = col
    rgba = np.ones((256,256,4),np.float32)
    rgba[:,:,:3] = (.84,.31,.067)
    images = {}
    for key,_,flag,*_ in graph.CHANNEL_INFO:
        rgba[:,:,:3] = (.84,.31,.067) if key=="color" else .5
        images[flag] = graph.packed("Saved "+key,rgba,color=key in {"color","glow"})
    graph.initialize(m,images,(.4,.35,.33))
    assert bpy.ops.spp.workspace(solo="NEW")=={"FINISHED"}


def exercise():
    with workspace.override(ctx,find_area("VIEW_3D")):
        configure()
        # The synthetic RNA edits above have no import operator to record them.
        bpy.ops.ed.undo_push(message="Load example layers")
    yield .5
    for _ in range(90):
        if ctx.window.as_pointer() not in workspace._pending:
            break
        yield .1
    yield .7
    assert deck.active(ctx) and not interaction._errors
    state = interaction.state(ctx)

    def shift_click(action):
        xy = button(action,deck.DOCK)
        event(xy)
        yield .12
        event(xy,"LEFT_SHIFT","PRESS",shift=True)
        event(xy,"LEFTMOUSE","PRESS",shift=True)
        yield .1
        event(xy,"LEFTMOUSE","RELEASE",shift=True)
        event(xy,"LEFT_SHIFT","RELEASE")
        yield .4

    def snapshot():
        with quick_match.reader(mat(),256) as read:
            return read("color",folder=None)[:,:,:3]

    yield from hit(("ORIGINAL","MASK",1))
    m = mat()
    assert m.spp_layers[0].follow_edits and m.spp_layers[0].retain_detail
    assert graph.selected(m).name=="Patch" and m.spp_target=="MASK"
    assert detail.preview_mode(m.spp_layers[0],True)=="AUTO"
    first = snapshot()
    canvas = graph.selected(m).mask
    pixels = projection.rgba(canvas)
    pixels[:,128:,:3] = 0
    canvas.pixels.foreach_set(np.ascontiguousarray(pixels).ravel())
    canvas.update()
    yield .25
    auto = snapshot()
    action = ("ORIGINAL","DETAIL",0)
    yield from hit(action)
    assert not mat().spp_layers[0].retain_detail
    raw = snapshot()
    # Only the half with the erased mask should drop its saved difference.
    def close(a,b):
        error = np.abs(a-b)
        assert np.isfinite(error).all() and error.max()<.004,(error.max(),a.mean(),b.mean())
    close(auto[:,:120],first[:,:120])
    close(auto[:,136:],raw[:,136:])
    assert np.abs(auto[:,:120]-raw[:,:120]).mean()>.02
    yield from shift_click(action)
    group = mat().spp_layers[0]
    assert group.retain_detail and not group.follow_edits
    assert np.abs(snapshot()[:,136:]-raw[:,136:]).mean()>.015
    yield from shift_click(action)
    assert mat().spp_layers[0].follow_edits
    close(snapshot(),auto)
    yield from undo()
    assert not mat().spp_layers[0].follow_edits and not interaction._errors
    print("PASS GUI changed mask, unchanged saved detail, Auto, fixed Match, shader and undo",flush=True)


run(exercise())
