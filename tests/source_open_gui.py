"""Opt-in. Simulated clicks inside a private Blender window."""
from pathlib import Path
import sys

import bpy
import numpy as np

required = {"--factory-startup","--disable-autoexec","--enable-event-simulate","--source_open-test"}
if bpy.app.background or bpy.data.filepath or not required.issubset(sys.argv):
    raise RuntimeError("Use a clean standalone Blender window for this test")

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root),str(root/"tests")]
import io_scene_spp as addon
from io_scene_spp import deck, graph, interaction, source_view as source, targets, workspace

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
    graph.initialize(m,{1:graph.packed("Saved result",rgba,color=True)},(.4,.35,.33))
    assert bpy.ops.spp.workspace(solo="NEW")=={"FINISHED"}


def exercise():
    with workspace.override(ctx,find_area("VIEW_3D")):
        configure()
    yield .5
    for _ in range(90):
        if ctx.window.as_pointer() not in workspace._pending:
            break
        yield .1
    yield .7
    assert deck.active(ctx) and not interaction._errors
    assert source.entries({},mat())==[-1,-2,-3,-4,-6]
    assert not mat().spp_layers
    state = interaction.state(ctx)
    yield from hit(("ORIGINAL","FOLD",0))
    assert source.entries(state,mat())==[-1,-2,-6]
    yield from hit(("ORIGINAL","FOLD",0))
    yield from hit(("ORIGINAL","FOLD",2))
    assert len(source.entries(state,mat()))==6
    yield from hit(("ORIGINAL","FOLD",-1))
    assert source.entries(state,mat())==[-1]
    yield from hit(("ORIGINAL","FOLD",-1))
    yield from hit(("ORIGINAL","MATCH",-1))
    assert not state["source_match"]
    yield from hit(("ORIGINAL","MATCH",-1))
    assert state["source_match"]
    yield from hit(("ADD","PAINT"))
    yield .5
    assert ctx.mode=="PAINT_TEXTURE" and len(mat().spp_layers)==1
    yield from hit(("ORIGINAL","MASK",1))
    yield .6
    m = mat()
    assert ctx.mode=="PAINT_TEXTURE" and len(m.spp_layers)==7
    assert m.spp_target=="MASK" and graph.selected(m).name=="Patch"
    assert not m.spp_layers[4].folded and m.spp_layers[1].reference
    assert targets.current(m)[0]==ctx.tool_settings.image_paint.canvas
    assert canvas().shape==(256,256,4)
    yield from undo()
    m = mat()
    print("UNDO",ctx.mode,len(m.spp_layers),m.spp_target,flush=True)
    assert len(m.spp_layers)==1 and source.entries(state,m)
    yield from hit(("ORIGINAL","EYE",1))
    assert not mat().spp_layers[3].visible
    assert mat().spp_layers[1].retain_detail
    yield from hit(("ORIGINAL","DETAIL",1))
    assert not mat().spp_layers[1].retain_detail
    yield from hit(("ORIGINAL","DETAIL",1))
    assert mat().spp_layers[1].retain_detail
    assert not interaction._errors
    print("PASS GUI source folds, layer opening from Texture Paint, saved correction, mask canvas, undo and visibility",flush=True)


run(exercise())
