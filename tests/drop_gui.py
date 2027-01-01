"""Opt-in Blender window test. Run only in a disposable factory-startup process."""
from pathlib import Path
import sys
import bpy
import numpy as np

required = {"--factory-startup", "--disable-autoexec", "--enable-event-simulate", "--drop-test"}
if bpy.app.background or bpy.data.filepath or not required.issubset(sys.argv):
    raise RuntimeError("See docs/format.md for the standalone graphical test command")

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root),str(root/'tests')]
import io_scene_spp as addon
from mathutils import Euler
from io_scene_spp import deck, graph, hits, interaction, projection, sheet_render, workspace

addon.register()
ctx = bpy.context
ctx.preferences.view.show_splash = False


from studio_events import button, canvas, center, drag, event, find_area, hit, run, undo


def carry(action,xy,stop=False,masked=False):
    start = button(action,deck.SHELF)
    event(start)
    yield .1
    if masked:
        event(start,"LEFT_CTRL","PRESS",ctrl=True)
        yield .09
    event(start,"LEFTMOUSE","PRESS",ctrl=masked)
    yield .1
    event((start[0],start[1]+18),ctrl=masked)
    yield .1
    event(xy,ctrl=masked)
    yield .4
    state = interaction.state(ctx)
    item = state.get("carry")
    assert item and item.dest and item.active,(item,item.error if item else "")
    if masked:
        assert item.dest.mode=="MASKED"
    if action[0]=="ASSET" and action[1]=="IMAGE":
        event(xy,"WHEELUPMOUSE","PRESS")
        yield .1
        event(xy,"WHEELDOWNMOUSE","PRESS",shift=True)
        yield .24
        assert item.factor>1 and item.angle<0
        primary = item.flat if item.dest.mode=="UV_DECAL" else item.preview
        assert not primary.disabled and primary.texture is not None
        if workspace.viewport(ctx) and any(a.type=="IMAGE_EDITOR" for a in ctx.screen.areas):
            assert not item.split.disabled and item.split.texture is not None
    if stop:
        event(xy,"ESC","PRESS")
        yield .09
        event(xy,"ESC","RELEASE")
        yield .12
    event(xy,"LEFTMOUSE","RELEASE",ctrl=masked)
    if masked:
        yield .09
        event(xy,"LEFT_CTRL","RELEASE")
    yield .55
    assert not state.get("carry") and not interaction._errors and not sheet_render._warned


def active():
    return ctx.active_object.active_material


def exercise():
    with workspace.override(ctx,find_area("VIEW_3D")):
        cube = ctx.active_object
        cube.location.z = 3
        bpy.ops.mesh.primitive_plane_add(size=3)
        ob = ctx.active_object
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.subdivide(number_cuts=1)
        bpy.ops.object.mode_set(mode="OBJECT")
        for name in ("Left","Right"):
            mat = bpy.data.materials.new(name)
            mat.spp_set = name
            ob.data.materials.append(mat)
            graph.initialize(mat,{},(.05,.15,.2))
            mat.spp_size = "256"
        for face in ob.data.polygons:
            face.material_index = int(face.center.x>0)
        ob.active_material_index = 0
        assert bpy.ops.spp.workspace(solo="NEW")=={"FINISHED"}
    yield 1.9
    with workspace.override(ctx,find_area("VIEW_3D")):
        r,rv = ctx.region,ctx.region_data
        rv.view_rotation = Euler((0,0,0)).to_quaternion()
        rv.view_perspective = "ORTHO"
        rv.view_location = (0,0,0)
        rv.view_distance = 3.
        rv.update()
        if not ob.spp_show_sets:
            ob.spp_show_sets = True
        ctx.window_manager.spp_finish_mode = "FILL"
    yield .5
    with workspace.override(ctx,find_area("VIEW_3D")):
        assert cube not in ctx.visible_objects
        r = ctx.region
        x,y = r.width//2+85,r.height//2+40
        surface = (r.x+x,r.y+y)
        assert hits.surface(ctx,(x,y)).slot==1
        assert bpy.ops.spp.isolate()=={"FINISHED"}
    yield .45
    with workspace.override(ctx,find_area("VIEW_3D")):
        assert hits.surface(ctx,(x,y)).obj==cube
        assert bpy.ops.spp.isolate()=={"FINISHED"}
    yield .65
    with workspace.override(ctx,find_area("VIEW_3D")):
        bpy.ops.ed.undo_push(message="Synthetic isolated mesh")
    yield from hit(("ADD","PAINT"))
    yield from hit(("ADD","BLACK"))
    old = canvas()
    assert active().spp_target=="MASK" and active().spp_set=="Left"
    yield from hit(("TAB","IMAGE"),deck.SHELF)
    n = len(bpy.data.images)
    yield from carry(("ASSET","IMAGE","ORBIT"),surface,True)
    assert np.array_equal(old,canvas()) and len(bpy.data.images)==n and active().spp_set=="Left"
    yield from carry(("ASSET","IMAGE","ORBIT"),surface)
    assert active().spp_set=="Right" and graph.selected(active()).source=="DECAL"
    assert projection.rgba(graph.selected(active()).paint)[:,:,3].max()>.9
    yield from undo()
    assert active().spp_set=="Left" and active().spp_target=="MASK" and np.array_equal(old,canvas())
    assert not ctx.active_object.material_slots[1].material.spp_layers
    yield from undo(True)
    assert active().spp_set=="Right" and graph.selected(active()).source=="DECAL"
    yield from hit(("TAB","SURFACE"),deck.SHELF)
    yield from carry(("FINISH","DENIM"),surface,masked=True)
    assert active().spp_target=="MASK" and graph.selected(active()).finish=="DENIM"
    assert not np.any(canvas()[:,:,0]) and len(active().spp_layers)==2
    yield from undo()
    assert len(active().spp_layers)==1 and graph.selected(active()).source=="DECAL"
    yield from carry(("FINISH","JERSEY"),button(("SET","SELECT",0),deck.DOCK))
    assert active().spp_set=="Left" and graph.selected(active()).finish=="JERSEY"
    yield from hit(("ADD","BLACK"))
    yield from carry(("FINISH","WOOL"),button(("ROW",0),deck.DOCK))
    assert graph.selected(active()).finish=="WOOL" and graph.selected(active()).mask
    yield from hit(("TAB","BRUSH"),deck.SHELF)
    yield from carry(("ASSET","BRUSH","SOFT"),button(("TARGET",0,"MASK"),deck.DOCK))
    assert canvas()[:,:,0].max()<.01
    assert ctx.tool_settings.image_paint.brush.get("_spp_asset")=="SOFT"
    yield from hit(("FX","PAINT"))
    yield from hit(("FX","LEVELS"))
    yield from carry(("ASSET","BRUSH","SOFT"),button(("EFFECT",0),deck.DOCK))
    assert active().spp_target=="EFFECT" and graph.selected(active()).mask_index==0
    assert not canvas()[:,:,3].any()
    yield from hit(("TAB","STENCIL"),deck.SHELF)
    yield from carry(("ASSET","STENCIL","PAW"),button(("EFFECT",1),deck.DOCK))
    assert active().spp_target=="EFFECT" and graph.selected(active()).mask_index==2
    assert not canvas()[:,:,3].any()
    yield from carry(("ASSET","STENCIL","PAW"),surface)
    assert active().spp_set=="Right"
    assert np.allclose(ctx.tool_settings.image_paint.brush.mask_stencil_pos,(x,y))
    yield from hit(("VIEW","SPLIT"),"VIEW_3D")
    yield .9
    yield from hit(("TAB","IMAGE"),deck.SHELF)
    mx,my = center()
    yield from carry(("ASSET","IMAGE","ORBIT"),(mx+47,my+31),True)
    tx,ty = center("IMAGE_EDITOR")
    yield from carry(("ASSET","IMAGE","ORBIT"),(tx+55,ty))
    assert graph.selected(active()).source=="UV_DECAL"
    yield from hit(("REPOSITION",))
    yield from drag((tx+55,ty+54))
    assert active().spp_layers[1].source=="UV_DECAL" and not active().spp_layers[1].visible
    yield from hit(("VIEW","IMAGE"),"IMAGE_EDITOR")
    yield .7
    assert not workspace.viewport(ctx)
    yield from hit(("ASSET","IMAGE","PEAK"),deck.SHELF)
    yield from drag(center("IMAGE_EDITOR"))
    assert graph.selected(active()).source=="UV_DECAL" and graph.selected(active()).stamp.get("_spp_patch")=="PEAK"
    assert not interaction._errors and not sheet_render._warned
    print("PASS GUI isolation, drag, cancel, cross-set undo/redo, mask, brush, stencil, dual previews and UV placement",flush=True)


run(exercise())
