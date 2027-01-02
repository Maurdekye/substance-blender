"""Opt-in Blender window test. Run only in a disposable factory-startup process."""
from pathlib import Path
import sys
import bpy
import numpy as np

required = {"--factory-startup", "--disable-autoexec", "--enable-event-simulate", "--id_select-test"}
if bpy.app.background or bpy.data.filepath or not required.issubset(sys.argv):
    raise RuntimeError("See docs/format.md for the standalone graphical test command")

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root),str(root/'tests')]
import io_scene_spp as addon
from mathutils import Euler
from io_scene_spp import deck, graph, interaction, id_ui, mask_tools, topology, sheet_render, workspace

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
    graph.add_layer(mat,"Body",paint=graph.make_image("Paint",256))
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


def pick(pt,**flags):
    event(pt)
    yield .1
    yield from key("LEFTMOUSE",pt,**flags)


def selected():
    return graph.selected(ctx.active_object.active_material)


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
    mat = ctx.active_object.active_material
    initial = mat.spp_display_channel
    known = set(bpy.data.images)
    yield from pick(button(("ADD","BLACK"),deck.DOCK),ctrl=True)
    assert id_ui.active(ctx) and mat.spp_display_channel=="MESH"
    first = point(2.41,2.65)
    yield from pick(first,shift=True)
    assert len(id_ui.active(ctx).colors)==1
    yield from key("ESC",first)
    assert not id_ui.active(ctx) and not selected().mask and not mat.spp_mesh_maps
    assert mat.spp_display_channel==initial and np.array_equal(canvas(),before)
    assert not set(bpy.data.images)-known,[i.name for i in set(bpy.data.images)-known]
    yield from hit(("VIEW","SPLIT"),"VIEW_3D")
    yield .9
    yield from pick(button(("ADD","BLACK"),deck.DOCK),ctrl=True)
    yield .45
    assert id_ui.active(ctx)
    first = point(2.41,2.65)
    lining = point(4.5,12.3,True)
    yield from pick(first,shift=True)
    yield from pick(lining,shift=True)
    assert len(id_ui.active(ctx).colors)==2,id_ui.active(ctx).label
    yield from pick(first,ctrl=True)
    assert len(id_ui.active(ctx).colors)==1
    yield from key("RET",first)
    assert not id_ui.active(ctx)
    assert mat.spp_display_channel==initial
    assert mat.spp_target=="EFFECT" and len(mat.spp_mesh_maps)==1
    mask = mask_tools.coverage(selected())
    assert not mask[:128].any() and mask[128:].min()>.99,(mask[:128].mean(),mask[128:].mean())
    assert not interaction._errors and not sheet_render._warned
    yield from hit(("ID","EDIT"))
    yield from pick(first)
    assert mask_tools.coverage(selected()).min()>.99
    yield from hit(("ID","REMOVE",0))
    mask = mask_tools.coverage(selected())
    assert not mask[128:].any() and mask[:128].min()>.99
    x,y = button(("SLIDE","fx_id_value"),deck.DOCK)
    yield from drag((x,y),(x-51,y))
    value = selected().masks[0].id_value
    assert .1<value<.9 and np.isclose(mask_tools.coverage(selected())[16,16],value,atol=.005)
    yield from undo()
    assert selected().masks[0].id_value==1.
    yield from undo(True)
    assert selected().masks[0].id_value==value
    yield from hit(("FX","FREEZE"))
    assert not selected().masks[0].id_image and np.isclose(canvas()[16,16,0],value,atol=.005)
    assert not interaction._errors and not sheet_render._warned
    print("PASS GUI Color Selection, 3D and UV picks, cancel, edit, remove, undo and freeze",flush=True)


run(exercise())
