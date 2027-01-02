"""Opt-in Blender window test. Run only in a disposable factory-startup process."""
from pathlib import Path
import sys
import bpy
import numpy as np

required = {"--factory-startup", "--disable-autoexec", "--enable-event-simulate", "--colors-test"}
if bpy.app.background or bpy.data.filepath or not required.issubset(sys.argv):
    raise RuntimeError("See docs/format.md for the standalone graphical test command")

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root),str(root/'tests')]
import io_scene_spp as addon
from io_scene_spp import deck, graph, interaction, color_links, topology, sheet_render, workspace

addon.register()
ctx = bpy.context
ctx.preferences.view.show_splash = False


from studio_events import button, event, find_area, hit, run, undo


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
    graph.add_layer(mat,"Dye").color = (.17,.38,.28)
    graph.add_layer(mat,"Pocket").color = (.48,.12,.07)
    assert bpy.ops.spp.color_link(index=1)=={"FINISHED"}
    graph.add_layer(mat,"Sleeves",mask=graph.make_image("Mask",256,1.)).color = (.24,.52,.41)
    assert bpy.ops.spp.workspace(solo="NEW")=={"FINISHED"}


def key(name,pt,**kw):
    event(pt,name,"PRESS",**kw)
    yield .1
    event(pt,name,"RELEASE",**kw)
    yield .28



def check(n):
    mat = ctx.active_object.active_material
    items = color_links.shared(mat)
    assert len(items)==1 and items[0][2]==n,[(l.name,k) for _,l,k in items]
    assert not interaction._errors and not sheet_render._warned
    return mat


def exercise():
    with workspace.override(ctx,find_area("VIEW_3D")):
        grid()
    yield 2.
    yield from hit(("TARGET",0,"CONTENT"))
    check(1)
    chain = button(("LINK","LINK"),deck.DOCK)
    yield from hit(("LINK","LINK"))
    yield .3
    yield from key("ESC",chain)
    yield .3
    check(1)
    yield from hit(("LINK","LINK"))
    yield .3
    yield from key("RET",chain)
    yield .3
    check(2)
    yield from undo()
    check(1)
    swatch = ("SWATCH","EDIT",2)
    yield from hit(swatch)
    pt = button(swatch,deck.DOCK)
    yield .45
    yield from key("ESC",pt)
    yield .3
    event(pt)
    yield .1
    yield from key("RIGHTMOUSE",pt)
    mat = check(2)
    assert mat.spp_index==0
    mat.spp_layers[2].color = (.39,.02,.14)
    assert np.allclose(mat.spp_layers[0].color,mat.spp_layers[2].color)
    yield from undo()
    check(1)
    yield from undo(True)
    check(2)
    pt = button(swatch,deck.DOCK)
    event(pt)
    yield .1
    event(pt,"LEFT_SHIFT","PRESS",shift=True)
    yield from key("LEFTMOUSE",pt,shift=True)
    event(pt,"LEFT_SHIFT","RELEASE")
    yield .3
    assert check(2).spp_index==2
    yield from hit(("TARGET",0,"CONTENT"))
    src = button(("LINK","GO"),deck.DOCK)
    event(src)
    yield .1
    yield from key("RIGHTMOUSE",src)
    mat = check(1)
    assert mat.spp_index==0 and not mat.spp_layers[0].color_link
    yield from undo()
    check(2)
    yield from hit(("LINK","GO"))
    assert check(2).spp_index==2
    print("PASS GUI shared swatches, link, undo, go and detach",flush=True)


run(exercise())
