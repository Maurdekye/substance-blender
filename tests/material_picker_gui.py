"""Opt-in Blender window test. Run only in a disposable factory-startup process."""
from pathlib import Path
import sys
import bpy
import numpy as np

required = {"--factory-startup", "--disable-autoexec", "--enable-event-simulate", "--material_picker-test"}
if bpy.app.background or bpy.data.filepath or not required.issubset(sys.argv):
    raise RuntimeError("See docs/format.md for the standalone graphical test command")

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root),str(root/'tests')]
import io_scene_spp as addon
from mathutils import Euler
from io_scene_spp import deck, graph, interaction, material_picker as picker, material_sample as sample, topology, unified, sheet_render, workspace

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
    color = np.ones((256,256,4),np.float32)
    color[:128,:,:3] = .5,.2,.4
    color[128:,:,:3] = .8,.4,.2
    graph.initialize(mat,{1:graph.packed("Base",color,color=True)},(.1,.2,.35))
    layer = graph.add_layer(mat,"Body",paint=graph.make_image("Paint",256))
    layer.use_rough = layer.use_metal = True
    layer.use_glow = layer.use_alpha = True
    layer.use_height = layer.use_normal = layer.use_ao = True
    layer.rough,layer.metal,layer.height,layer.alpha,layer.ao = .24,.81,-.35,.63,.71
    layer.normal = (.47,.54,.95)
    layer.glow = (.02,.12,.09)
    ink = np.ones((256,256,4),np.float32)
    ink[:,:,:3] = (.3,.7,.6)
    ink[:128,:,3] = .75
    layer.paint.pixels.foreach_set(ink.ravel())
    layer.paint.update()
    graph.add_layer(mat,"Details",paint=graph.make_image("Details",256))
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
    first = point(2.41,2.65)
    event(first)
    yield .2
    yield from key("P",first)
    tool = picker.active(ctx)
    assert tool and tool.enabled=={"color"} and tool.values, (tool,tool.hint if tool else None)
    assert not ctx.tool_settings.image_paint.show_brush
    vals = dict(tool.values)
    assert len(vals)==8
    print("SAMPLE",vals,flush=True)
    expected = {"rough":.305,"metal":.6075,"height":-.2625,"alpha":.7225,"ao":.7825,
                "normal":(.4775,.53,.9625),"glow":(.015,.09,.0675)}
    def linear(rgb):
        return ((np.array(rgb)+.055)/1.055)**2.4
    expected["color"] = .75*linear((.3,.7,.6))+.25*linear((.5,.2,.4))
    for k,v in expected.items():
        assert np.allclose(vals[k],v,atol=.005),(k,vals[k],v)
    yield from key("TWO",first)
    assert tool.enabled=={"color","rough"}
    yield from key("ESC",first)
    assert not picker.active(ctx) and np.array_equal(canvas(),before)
    assert len(ctx.active_object.active_material.spp_layers)==2
    assert ctx.tool_settings.image_paint.show_brush
    yield from hit(("PICK",),"VIEW_3D")
    assert picker.active(ctx)
    yield from pick(first)
    assert not picker.active(ctx)
    def ink():
        return tuple(unified.owner(ctx.tool_settings.image_paint,"color").color)
    assert np.allclose(ink(),vals["color"],atol=.005),ink()
    assert np.array_equal(canvas(),before)
    yield from hit(("VIEW","SPLIT"),"VIEW_3D")
    yield .9
    lining = point(4.4,10.1,True)
    yield from key("P",lining,shift=True)
    tool = picker.active(ctx)
    assert tool and len(tool.enabled)==8 and tool.values, (tool,tool.hint if tool else None)
    assert np.allclose(tool.values["rough"],.24,atol=.005),tool.values
    assert np.allclose(tool.values["color"],linear((.3,.7,.6)),atol=.005)
    box,k = tool.regions[6]
    assert k=="normal"
    yield from pick((round(box[0]+box[2]*.5),round(box[1]+box[3]*.5)))
    assert "normal" not in tool.enabled
    yield from key("A",lining)
    assert len(tool.enabled)==8
    yield from pick(lining)
    assert not picker.active(ctx)
    assert selected().coverage and not canvas()[:,:,0].any()
    assert selected().use_normal and selected().use_height and abs(selected().height+.35)<.005
    yield from drag(point(3.25,9.1,True),point(5.45,10.25,True))
    assert canvas()[:,:,0].max()>.3
    yield from undo()
    assert not canvas()[:,:,0].any()
    yield from undo()
    assert len(ctx.active_object.active_material.spp_layers)==2
    assert np.array_equal(canvas(),before)
    yield from hit(("ADD","BLACK"))
    assert selected().mask
    yield from key("P",lining)
    tool = picker.active(ctx)
    assert tool and tool.values=={"MASK":0.},(tool,tool.values if tool else None)
    yield from pick(lining)
    assert np.allclose(ink(),0.) and not canvas()[:,:,0].any()
    assert not picker.active(ctx) and not interaction._errors and not sheet_render._warned
    print("PASS GUI material picker, occlusion, 3D, UV, colors, masks, switches, paint dabs and undo",flush=True)


run(exercise())
