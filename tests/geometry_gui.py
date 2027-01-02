"""Opt-in Blender window test. Run only in a disposable factory-startup process."""
from pathlib import Path
import sys
import bpy
import numpy as np

required = {"--factory-startup", "--disable-autoexec", "--enable-event-simulate", "--geometry-test"}
if bpy.app.background or bpy.data.filepath or not required.issubset(sys.argv):
    raise RuntimeError("See docs/format.md for the standalone graphical test command")

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root),str(root/'tests')]
import io_scene_spp as addon
from mathutils import Euler
from io_scene_spp import deck, graph, interaction, geometry_ui, geometry_masks, topology, sheet_render, workspace

addon.register()
ctx = bpy.context
ctx.preferences.view.show_splash = False


from studio_events import canvas, center, drag, event, find_area, hit, run, undo


def grid():
    vertices,faces,uv = [],[],[]
    # Two overlapping surfaces with distinct UVs. Only the front is visible from above.
    for side,z in enumerate((0.,-.25)):
        base = len(vertices)
        vertices.extend((x/4-1,y/4-1,z) for y in range(9) for x in range(9))
        for y in range(8):
            for x in range(8):
                a = base+y*9+x
                faces.append((a,a+1,a+10,a+9))
                uv.extend(((x+i)/8,(y+j+8*side)/16) for i,j in [(0,0),(1,0),(1,1),(0,1)])
    me = bpy.data.meshes.new("Grid")
    ob = bpy.data.objects.new("Grid",me)
    ctx.collection.objects.link(ob)
    me.from_pydata(vertices,[],faces)
    me.uv_layers.new().uv.foreach_set("vector",np.float32(uv).ravel())
    topology.write(me,topology.PART,np.repeat([1,2],64))
    me["spp_part_names"] = '["Shell","Lining"]'
    me.update()
    for prior in ctx.selected_objects:
        prior.select_set(False)
    ob.select_set(True)
    ctx.view_layer.objects.active = ob
    assert bpy.ops.spp.new_material()=={"FINISHED"}
    mat = ob.active_material
    mat.spp_size = "256"
    graph.add_layer(mat,"Body",paint=graph.make_image("Paint",256),mask=graph.make_image("Mask",256,1.))
    assert bpy.ops.spp.workspace(solo="NEW")=={"FINISHED"}


def key(name,pt,**kw):
    event(pt,name,"PRESS",**kw)
    yield .1
    event(pt,name,"RELEASE",**kw)
    yield .28


def point(i,j,flat=False):
    from bpy_extras.view3d_utils import location_3d_to_region_2d
    from mathutils import Vector
    with workspace.override(ctx,find_area("IMAGE_EDITOR" if flat else "VIEW_3D")):
        r = ctx.region
        if flat:
            x,y = r.view2d.view_to_region(i/8,j/16,clip=False)
        else:
            x,y = location_3d_to_region_2d(r,ctx.region_data,Vector((i/4-1,j/4-1,0)))
        assert 60<x<r.width and 51<y<r.height-50,(x,y)
        return round(r.x+x),round(r.y+y)


def selection():
    layer = graph.selected(ctx.active_object.active_material)
    return geometry_masks.include(("Shell","Lining"),layer.geometry_rule)


def exercise():
    with workspace.override(ctx,find_area("VIEW_3D")):
        grid()
    yield 2.
    with workspace.override(ctx,find_area("VIEW_3D")):
        rv = ctx.region_data
        rv.view_rotation = Euler((0,0,0)).to_quaternion()
        rv.view_perspective = "ORTHO"
        rv.view_location = (0,0,0)
        rv.view_distance = 3.15
        rv.update()
        ctx.window_manager.spp_keys = True
        ctx.tool_settings.image_paint.show_brush = True
    yield .5
    yield from hit(("TARGET",0,"CONTENT"))
    before = canvas()
    yield from hit(("GEOM","OPEN",0))
    session = geometry_ui.active(ctx)
    assert session and session.names==("Shell","Lining")
    first = point(2.41,2.65)
    event(first)
    yield .4
    assert session.index==0 and len(session.ids)==128,(session.index,len(session.ids),session.message)
    yield from drag(first)
    assert selection()==[False,True],selection()
    yield from undo()
    assert selection()==[True,True]
    yield from undo(True)
    assert selection()==[False,True]
    yield from hit(("GEOM","COPY"))
    yield from hit(("GEOM","ALL"))
    assert selection()==[True,True]
    yield from hit(("GEOM","PASTE"))
    assert selection()==[False,True]
    yield from key("ESC",first)
    yield from hit(("GEOM","HIDE"),"VIEW_3D")
    def hidden():
        me = ctx.active_object.data
        return [sum(v.hide for v in me.polygons[j:j+64]) for j in (0,64)]
    assert hidden()==[64,0],hidden()
    assert ctx.scene.spp_paint.hide_excluded
    yield from drag(first,point(4.11,3.65))
    change = np.abs(before-canvas())
    assert change[128:].max()>.1 and change[:128].max()==0
    yield from undo()
    assert np.array_equal(before,canvas())
    yield from hit(("GEOM","HIDE"),"VIEW_3D")
    assert hidden()==[0,0] and not ctx.active_object.data.use_paint_mask
    yield from hit(("GEOM","OPEN",0))
    yield from hit(("GEOM","PART",1))
    assert selection()==[False,False]
    yield from hit(("GEOM","INVERT"))
    assert selection()==[True,True]
    yield from key("ESC",first)
    assert not geometry_ui.active(ctx)
    assert np.array_equal(before,canvas())
    yield from hit(("VIEW","SPLIT"),"VIEW_3D")
    yield .8
    yield from hit(("GEOM","OPEN",0))
    yield from drag(point(4.5,12.3,True))
    assert selection()==[True,False],selection()
    yield from hit(("GEOM","ENABLE"))
    assert not graph.selected(ctx.active_object.active_material).use_geometry
    yield from hit(("GEOM","ENABLE"))
    yield from hit(("TARGET",0,"MASK"))
    assert not geometry_ui.active(ctx)
    assert canvas()[:,:,0].min()==1 and selection()==[True,False]
    assert not interaction._errors and not sheet_render._warned
    print("PASS GUI geometry masks, 3D and UV selection, painting underneath, copy and undo",flush=True)


run(exercise())
