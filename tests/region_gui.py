"""Opt-in Blender window test. Run only in a disposable factory-startup process."""
from pathlib import Path
import sys
import bpy
import numpy as np

required = {"--factory-startup", "--disable-autoexec", "--enable-event-simulate", "--region-test"}
if bpy.app.background or bpy.data.filepath or not required.issubset(sys.argv):
    raise RuntimeError("See docs/format.md for the standalone graphical test command")

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root),str(root/'tests')]
import io_scene_spp as addon
from mathutils import Euler
from io_scene_spp import deck, graph, interaction, region_tool, region_gpu, region_raster, sheet_render, workspace

addon.register()
ctx = bpy.context
ctx.preferences.view.show_splash = False


from studio_events import button, canvas, center, drag, event, find_area, hit, run, undo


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
    me.update()
    for prior in ctx.selected_objects:
        prior.select_set(False)
    ob.select_set(True)
    ctx.view_layer.objects.active = ob
    assert bpy.ops.spp.new_material()=={"FINISHED"}
    mat = ob.active_material
    mat.spp_size = "256"
    graph.add_layer(mat,"Body",mask=graph.make_image("Mask",256,0.))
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


def tool():
    return region_tool.active(ctx)


def total():
    assert tool() and not tool().message,tool().message if tool() else "Inactive"
    return int(round(float(canvas()[:,:,0].sum())))


def check_gpu():
    obj = ctx.active_object
    s = tool()
    model = s.ensure(ctx)
    vis = region_gpu.Visibility(ctx,obj,model)
    assert vis.ids.max()==128 and len(np.unique(vis.ids))==129
    tri = model.uv[:14]
    for aa in (False,True):
        gpu = region_gpu.raster(tri,256,128,aa)
        cpu = region_raster.masks(tri,256,128,aa)
        assert np.array_equal(cpu,gpu)
    one = model.expand([0],"POLYGON")
    assert len(model.boundary(False,one))==4
    assert set(model.symmetric(one,"POLYGON"))=={0,1,14,15}


def occlusion():
    """Read the same viewport pixel while highlighting front and back UV polygons."""
    import gpu
    captures = []
    with workspace.override(ctx,find_area("VIEW_3D")):
        x,y = point(2.38,3.67)
        x,y = x-ctx.region.x,y-ctx.region.y

    def read():
        if deck.active(ctx):
            buf = gpu.state.active_framebuffer_get().read_color(x-1,y-1,3,3,4,0,"FLOAT")
            captures.append(np.asarray(buf).ravel(order="K").reshape(-1,4)[:,:3].mean(0))

    handle = bpy.types.SpaceView3D.draw_handler_add(read,(),"WINDOW","POST_PIXEL")
    try:
        results = []
        for xy in ((4.38,4.67),(2.38,3.67),(2.38,11.67)):
            captures.clear()
            event(point(*xy,True))
            yield .35
            assert captures and len(tool().ids)==2,(xy,tool().message)
            results.append(captures[-1])
        base,front,back = results
        print("Viewport colors",base,front,back,flush=True)
        assert np.max(np.abs(front-base))>.08 and np.max(np.abs(back-base))<.04,results
    finally:
        bpy.types.SpaceView3D.draw_handler_remove(handle,"WINDOW")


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
    yield from hit(("TARGET",0,"MASK"))
    first = point(2.41,2.65)
    yield from key("FOUR",first)
    assert tool() and not ctx.tool_settings.image_paint.show_brush
    with workspace.override(ctx,find_area("VIEW_3D")):
        check_gpu()
    yield from drag(first)
    assert total()==512,total()
    yield from drag(point(3.2,3.2),point(4.6,4.6))
    assert total()==5*512,total()
    yield from undo()
    assert total()==512
    yield from undo()
    assert total()==0
    yield from undo(True)
    assert total()==512
    yield from key("X",first)
    yield from drag(first)
    assert total()==0
    yield from key("X",first)
    yield from hit(("REGION","SWITCH","visible"))
    yield from drag(point(3.2,3.2),point(4.6,4.6))
    assert total()==8*512,total()
    yield from hit(("REGION","SWITCH","center"))
    yield from drag(point(1.7,1.7),point(2.55,2.55))
    assert total()==10*512,total()
    yield from hit(("FILL_KIND","TRIANGLE"))
    yield from drag(point(5.2,2.6))
    assert abs(total()-10*512-256)<10,total()
    yield from hit(("FILL_KIND","POLYGON"))
    yield from key("L",first)
    before = total()
    yield from drag(point(2.7,5.8))
    assert total()==before+1024,total()
    yield from key("L",first)
    yield from hit(("VIEW","SPLIT"),"VIEW_3D")
    yield .8
    yield from occlusion()
    uv = point(3.85,11.42,True)
    yield from hit(("FILL_SHAPE","LOOP"))
    event(uv)
    yield .3
    assert len(tool().ids)==16, (len(tool().ids),tool().message)
    assert all(not tool().preview[k].failed and tool().preview[k].selected for k in (False,True))
    before = total()
    yield from drag(uv)
    assert total()==before+6*512,(total(),before)
    yield from hit(("FILL_SHAPE","PATCH"))
    start,end = point(1.83,13.43,True),point(4.42,14.45,True)
    before = total()
    event(start)
    yield .1
    event(start,"LEFTMOUSE","PRESS")
    yield .12
    event(end)
    yield .15
    assert len(tool().ids)==16,(len(tool().ids),tool().message)
    event(end,"LEFT_SHIFT","PRESS",shift=True)
    yield .13
    assert len(tool().ids)==8
    event(end,"LEFT_SHIFT","RELEASE")
    yield .12
    event(end,"LEFT_ALT","PRESS",alt=True)
    yield .15
    assert len(tool().ids)==30,len(tool().ids)
    event(end,"LEFT_ALT","RELEASE")
    yield .1
    yield from key("ESC",end)
    event(end,"LEFTMOUSE","RELEASE")
    yield .2
    assert total()==before
    yield from drag(start,end)
    assert total()==before+8*512
    yield from hit(("FILL_SHAPE","BOX"))
    event(uv,"A","PRESS",shift=True)
    yield .15
    assert tool().temporary
    event(uv,"A","RELEASE")
    yield .12
    assert not tool().temporary
    yield from hit(("REGION","SWITCH","center"))
    before = total()
    a,b = point(2.34,9.5,True),point(5.25,9.43,True)
    event(a)
    yield .09
    event(a,"LEFTMOUSE","PRESS")
    yield .1
    event(point(3.2,9.5,True))
    yield .1
    event(point(3.2,9.5,True),"A","PRESS")
    yield .12
    event(point(3.2,9.5,True),"A","RELEASE")
    yield .1
    event(b)
    yield .12
    assert len(tool().ids)==8,len(tool().ids)
    event(b,"LEFTMOUSE","RELEASE")
    yield .3
    assert total()==before+4*512
    yield from hit(("VIEW","IMAGE"),"IMAGE_EDITOR")
    yield .9
    yield from hit(("FILL_KIND","ISLAND"))
    yield from drag(point(4.4,4.5,True))
    assert np.all(canvas()[:128,:,0]==1)
    yield from hit(("REGION","VALUE",0))
    yield from hit(("FILL_KIND","MESH"))
    yield from drag(point(3.4,13.1,True))
    assert np.all(canvas()[128:,:,0]==0) and total()==128*256
    yield from key("ESC",center("IMAGE_EDITOR"))
    assert not tool() and ctx.tool_settings.image_paint.show_brush
    yield from undo()
    assert not tool() and ctx.tool_settings.image_paint.show_brush
    yield from undo(True)
    assert not tool() and ctx.tool_settings.image_paint.show_brush
    assert not interaction._errors and not sheet_render._warned
    print("PASS GUI Polygon Fill, visibility, through, centers, mirror, GPU, undo, drag, linked UV, loop and patch",flush=True)


run(exercise())
