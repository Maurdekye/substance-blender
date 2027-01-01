"""Opt-in Blender window test. Run only in a disposable factory-startup process."""
from pathlib import Path
import sys
import bpy
import numpy as np

required = {"--factory-startup", "--disable-autoexec", "--enable-event-simulate", "--path-test"}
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

from io_scene_spp import path_tool, path_layers
from mathutils import Quaternion


def key(xy,k,**args):
    event(xy)
    yield .08
    event(xy,k,"PRESS",**args)
    yield .08
    event(xy,k,"RELEASE",**args)
    yield .33
    assert not interaction._errors


def get():
    s = path_tool.active(ctx)
    assert s and not interaction._errors and not s.preview.disabled
    return s


def xy(u,v,role="VIEW_3D"):
    with workspace.override(ctx,find_area(role)):
        r = ctx.region
        surface = get().surface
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
        bpy.ops.ed.undo_push(message="Paths fixture")
    yield .44
    before = canvas()
    count = len(mat.spp_layers)
    opts = ctx.window_manager.spp_path
    yield from hit(("PATH",),"VIEW_3D")
    assert not ctx.tool_settings.image_paint.show_brush and not get().points
    yield from hit(("CURVE","SOURCE","DOUBLE"))
    assert opts.source=="DOUBLE",opts.source
    yield from drag(xy(.14,.42))
    yield from drag(xy(.51,.69,"IMAGE_EDITOR"))
    yield from drag(xy(.83,.33))
    s = get()
    print("GEOMETRY",s.points,s.message,s.error,flush=True)
    assert len(s.points)==3 and len(s.maps)>=3 and not s.error
    assert np.array_equal(before,canvas())
    yield from hit(("CURVE","SOURCE","BRUSH"),deck.SHELF)
    yield from hit(("CURVE","ASSET","BRUSH","DASH"),deck.SHELF)
    assert s.image is not None and opts.source=="BRUSH" and opts.stock=="DASH"
    yield from hit(("CURVE","TAB","IMAGE"),deck.SHELF)
    yield from hit(("CURVE","ASSET","IMAGE","PAD"),deck.SHELF)
    assert opts.source=="DECAL" and opts.stock=="PAD" and s.image.shape==(512,512,4)
    yield from hit(("CURVE","TAB","PATH"),deck.SHELF)
    yield from hit(("CURVE","SOURCE","DOUBLE"),deck.SHELF)
    assert opts.source=="DOUBLE" and np.array_equal(before,canvas())
    middle = xy(.51,.69)
    yield from drag(middle,xy(.53,.64))
    assert s.index==1
    assert np.allclose(s.surface.flat(s.points[1]),(.53,.64),atol=.012)
    yield from key(middle,"V")
    assert s.points[1].sharp
    yield from key(middle,"T")
    assert s.handles
    yield from key(middle,"L")
    assert opts.symmetry and s.mirror is not None and not s.second.disabled
    yield from key(middle,"L")
    assert not opts.symmetry and s.mirror is None
    with workspace.override(ctx,find_area("VIEW_3D")):
        handles = s.project(ctx)[4]
        r = ctx.region
        a,b = handles[1]
        pos = round(a+r.x),round(b+r.y)
    yield from drag(pos,xy(.69,.59))
    assert s.points[1].outgoing and s.points[1].incoming
    p = button(("CURVE","PRESSURE"),deck.DOCK)
    yield from drag(p,(p[0]-77,p[1]))
    assert .1<s.points[1].pressure<.96
    yield from key(middle,"C")
    assert opts.closed
    yield from key(middle,"Z",ctrl=True)
    assert not opts.closed
    yield from key(middle,"Z",ctrl=True,shift=True)
    assert opts.closed
    yield from key(middle,"C")
    yield from key(middle,"T")
    # Insert a point by hitting the line in the UV view.
    with workspace.override(ctx,find_area("IMAGE_EDITOR")):
        segments = s.project(ctx)[2]
        ix = len(segments)//4
        a,b = segments[ix]
        r = ctx.region
        point = round(a+r.x),round(b+r.y)
    yield from drag(point)
    assert len(s.points)==4
    yield from key(middle,"DEL")
    assert len(s.points)==3
    yield from key(middle,"H")
    assert not s.guides
    yield from key(middle,"H")
    yield from key(middle,"RIGHTMOUSE")
    yield .2
    yield from key(middle,"ESC")
    assert get()
    assert not s.preview.disabled
    yield from key(middle,"RET")
    yield .5
    assert not path_tool.active(ctx) and not interaction._errors
    assert ctx.mode=="OBJECT" and len(mat.spp_layers)==count+1
    assert ctx.tool_settings.image_paint.show_brush
    assert layer().path_recipe and path_layers.unchanged(layer(),False)
    original = projection.rgba(layer().coverage)
    assert np.count_nonzero(original[:,:,0]>.4)>650
    print("STROKE",int(original[:,:,0].sum()),flush=True)
    yield from hit(("PATH","EDIT"))
    assert get().edit and len(get().points)==3
    assert path_tool.hidden(mat)==(mat.spp_index,-1)
    assert mat.node_tree.nodes[f"SPP {mat.spp_index} opacity"].inputs[1].default_value==0.
    assert layer().opacity==1 and layer().visible
    yield from hit(("CURVE","SOURCE","ZIPPER"))
    yield from key(middle,"ESC")
    assert np.array_equal(original,projection.rgba(layer().coverage))
    assert path_tool.hidden(mat)==(-1,-1)
    assert mat.node_tree.nodes[f"SPP {mat.spp_index} opacity"].inputs[1].default_value==1.
    assert not path_tool.active(ctx)
    yield from hit(("PATH","EDIT"))
    yield from hit(("CURVE","SOURCE","BRAID"))
    yield from hit(("CURVE","APPLY"),"IMAGE_EDITOR")
    assert len(mat.spp_layers)==count+1
    assert not np.array_equal(original,projection.rgba(layer().coverage))
    assert not path_tool.active(ctx)
    yield from undo()
    assert np.array_equal(original,projection.rgba(layer().coverage))
    yield from undo(True)
    assert not np.array_equal(original,projection.rgba(layer().coverage))
    # Exercise a new path as a paintable step on top of an active black mask.
    yield from hit(("ADD","BLACK"))
    mat = ctx.active_object.active_material
    assert mat.spp_target=="MASK" and ctx.mode=="PAINT_TEXTURE"
    blank = canvas()
    yield from hit(("PATH",),"VIEW_3D")
    assert get().mask
    yield from hit(("CURVE","SOURCE","SOLID"))
    yield from drag(xy(.14,.21,"IMAGE_EDITOR"))
    yield from drag(xy(.80,.76))
    assert np.array_equal(blank,canvas())
    yield from key(middle,"RET")
    assert not path_tool.active(ctx)
    assert mat.spp_target=="EFFECT" and len(layer().masks)==1
    step = layer().masks[0]
    assert step.use_alpha and path_layers.unchanged(step,True)
    kept = projection.rgba(step.image)
    yield from hit(("PATH","EDIT"))
    assert get().edit and get().mask
    assert path_tool.hidden(mat)==(mat.spp_index,0)
    yield from key(middle,"X")
    yield from hit(("CURVE","CANCEL"),"VIEW_3D")
    assert path_tool.hidden(mat)==(-1,-1)
    assert np.array_equal(kept,projection.rgba(layer().masks[0].image))
    assert not interaction._errors and not sheet_render._warned
    print("PASS GUI paths, 3D and UV, handles, pressure, corner, closure, insert, cancel and undo",flush=True)


run(exercise())
