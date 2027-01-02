"""Opt-in. Simulated clicks inside a private Blender window."""
from pathlib import Path
import sys

import bpy
import numpy as np
from unittest.mock import patch

required = {"--factory-startup","--disable-autoexec","--enable-event-simulate","--quick_match-test"}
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

    def shift_click():
        xy = button(("ORIGINAL","MATCH",-1),deck.DOCK)
        event(xy)
        yield .12
        event(xy,"LEFT_SHIFT","PRESS",shift=True)
        event(xy,"LEFTMOUSE","PRESS",shift=True)
        yield .1
        event(xy,"LEFTMOUSE","RELEASE",shift=True)
        event(xy,"LEFT_SHIFT","RELEASE")
        yield .4

    assert state.get("source_match",True) and not state.get("source_fast")
    yield from shift_click()
    assert state["source_fast"] and state["source_match"]
    yield from shift_click()
    assert not state["source_fast"] and state["source_match"]
    yield from shift_click()
    assert state["source_fast"]
    captures = []
    original = detail.capture

    def track(*args,**kwargs):
        captures.append(kwargs.get("fast",False))
        return original(*args,**kwargs)

    with patch.object(detail,"capture",track):
        yield from hit(("ORIGINAL","MASK",1))
    assert captures==[True],captures
    m = mat()
    group = m.spp_layers[0]
    assert len(m.spp_layers)==6 and m.spp_target=="MASK" and graph.selected(m).name=="Patch"
    assert ctx.mode=="PAINT_TEXTURE" and targets.current(m)[0]==ctx.tool_settings.image_paint.canvas
    assert detail.preview_mode(group,True)=="AUTO"
    assert len(list(detail.candidates(m,group)))==8
    expected = {key:projection.rgba(getattr(group,detail.baseline(key))) for key,*_ in graph.CHANNEL_INFO}
    assert np.isfinite(expected["color"]).all()
    assert expected["color"][128,128,0]>.65
    # Releasing the shader before the next Blender draw must be safe.
    for attempt in range(5):
        with quick_match.reader(m,256) as read:
            assert np.allclose(read("color",folder=0),expected["color"],atol=1e-5)
    try:
        sheet.Stack(m).build("color",folder=2)
    except ValueError:
        pass
    else:
        raise AssertionError("Accepted a regular layer as a folder")
    yield from undo()
    print("UNDO",ctx.mode,len(mat().spp_layers),len(mat().spp_source),flush=True)
    assert source.entries(state,mat())
    captures.clear()
    with patch.object(detail,"capture",track), patch.object(quick_match,"reader",side_effect=ValueError("limited GPU")):
        yield from hit(("ORIGINAL","EYE",1))
    assert captures==[True,False],captures
    m = mat()
    assert not m.spp_layers[2].visible and detail.preview_mode(m.spp_layers[0],True)=="AUTO"
    for key,pixels in expected.items():
        photo = getattr(m.spp_layers[0],detail.baseline(key))
        assert np.allclose(projection.rgba(photo),pixels,atol=.003),key
    yield from undo()
    yield from hit(("ORIGINAL","MATCH",-1))
    assert not state["source_match"] and not state["source_fast"]
    yield from hit(("ORIGINAL","CONTENT",1))
    assert not mat().spp_layers[0].reference and not interaction._errors
    print("PASS GUI opt-in GPU matching, eight snapshots, CPU fallback, undo and target selection",flush=True)


run(exercise())
