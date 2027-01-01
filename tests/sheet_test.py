"""Exercise UV outlines, style changes, graph planning and bounded intermediate use."""
from pathlib import Path
from types import SimpleNamespace as Stub
import sys
import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph, sheet, sheet_render as render, sheet_shader

addon.register()
ctx = bpy.context
ob = ctx.active_object
assert bpy.ops.spp.new_material() == {"FINISHED"}
mat = ob.active_material
mat.spp_size = "256"
uv = Stub(show_uv=True)
space = Stub(overlay=Stub(show_overlays=True),uv_editor=uv,use_image_pin=False)
scope = Stub(workspace={},scene=ctx.scene,space_data=space)
assert sheet.enabled(scope) and sheet.wire(scope)=="ISLANDS"
assert sheet.channel(mat)=="color"
mat.spp_layer_channel = "rough"
assert sheet.channel(mat)=="rough"
mat.spp_display_channel = "metal"
assert sheet.channel(mat)=="metal"
mat.spp_display_channel = "LIT"
mat.spp_layer_channel = "color"
assert sheet.next_wire(scope)=="WIRE"
scope.workspace["_spp_uv_style"] = "WIRE"
assert sheet.wire(scope)=="WIRE" and sheet.next_wire(scope)=="OFF"
uv.show_uv = False
assert sheet.wire(scope)=="OFF" and sheet.next_wire(scope)=="ISLANDS"
space.use_image_pin = True
assert not sheet.enabled(scope) and sheet.next_wire(scope)=="WIRE"
space.use_image_pin = False
ctx.scene.spp_paint.quick = True
assert not sheet.enabled(scope)
ctx.scene.spp_paint.quick = False

# A cropped view uses the visible part of the tile, independent of source size.
region = Stub(width=1000,height=500,view2d=Stub(region_to_view=lambda x,y:(x/1000-.25,y/1000+.2)))
rect,size = render.rectangle(region)
assert size==(750,500) and np.allclose(rect,(0,.2,.75,.5))
region.view2d.region_to_view = lambda x,y:(1.+x,2.+y)
assert render.rectangle(region) is None
for n in (0,1,2,4,8,33,48):
    for width,height in ((1,1),(300,800),(2000,2000),(4096,8192),(32768,2)):
        w,h = render.resolution(width,height,n)
        assert 0<w<=min(2048,width) and 0<h<=min(2048,height)
        assert w*h*n<=render.MAX_PIXELS

mesh = bpy.data.meshes.new("Patch")
mesh.from_pydata([(0,0,0),(1,0,0),(1,1,0),(0,1,0)],[],[(0,1,2),(0,2,3)])
uvs = mesh.uv_layers.new(name="UV")
coords = np.array([(0,0),(1,0),(1,1),(0,0),(1,1),(0,1)],"f")
uvs.data.foreach_set("uv",coords.ravel())
points,edges,interior = render.lines(mesh,0)
assert np.array_equal(points[:,:2],coords)
assert edges.shape==(4,2) and interior.shape==(1,2)
assert sum(map(len,render.lines(mesh,1)[1:]))==0
assert np.array_equal(render.triangles(mesh,0),[[0,1,2],[3,4,5]])
assert render.triangles(mesh,1).shape==(0,3)
coords[3] = .1,.2
uvs.data.foreach_set("uv",coords.ravel())
assert [len(x) for x in render.lines(mesh,0)[1:]]==[6,0]
mesh.materials.append(mat)
mesh.materials.append(mat)
mesh.polygons[1].material_index = 1
assert [len(x) for x in render.lines(mesh,1)[1:]]==[3,0]
assert np.array_equal(render.triangles(mesh,1),[[3,4,5]])
bpy.data.meshes.remove(mesh)

assert len(set(sheet.BLENDS))==len(sheet.BLENDS)
program = "\n".join(sheet_shader.constants())
for mode in sheet.BLENDS:
    assert "B_"+mode+" =" in program
base = graph.make_image("Base",256,.25)
graph.initialize(mat,{1:base},(.1,.2,.3))
assert sheet.Stack(mat).build("color")==base
assert sheet.Stack(mat).build("rough")==(.5,.5,.5,1.)
bottom = graph.add_layer(mat,"Undercoat",mask=graph.make_image("Under",256,.33))
bottom.invert = True
paint = graph.make_image("Ink",256)
top = graph.add_layer(mat,"Top",paint=paint,mask=graph.make_image("Top mask",256,.8))
top.use_metal = True
top.cover_metal = graph.make_image("Metal strokes",256,.22)
top.opacity = .72
top.opacity_color = .5
assert bpy.ops.spp.mask_link(index=1)=={"FINISHED"}
levels = top.masks.add()
levels.live = True
levels.black = .17
levels.white = .76
levels.gamma = 2.
levels.blend = "MIX"
graph.build(mat)
plan = sheet.Stack(mat)
color = plan.build("color")
assert color.kind=="LAYER" and abs(color.amount-.36)<1e-5
assert color.inputs[1]==paint and color.inputs[4]==paint
assert color.inputs[2] is plan.build("MASK")
assert color.inputs[2].inputs[0].inputs[1] is plan.mask(1)
assert plan.build("metal").inputs[4]==top.cover_metal
assert plan.build("STROKES").kind=="ALPHA"
assert plan.build("MESH") is None
assert plan.build("unknown") is None
ops,slots,count = sheet.schedule(color)
assert ops[-1] is color and len(ops)==len(set(ops))
assert sum(op.kind=="INVERT" for op in ops)==1
assert count<len(ops)
for op in ops:
    assert all(slots[op]!=slots[src] for src in op.inputs if isinstance(src,sheet.Pass))
top.visible = False
assert sheet.Stack(mat).build("color").inputs[0]==base
top.visible = True
top.use_mask = False
assert sheet.Stack(mat).build("color").inputs[2] is sheet.WHITE
folder = graph.add_layer(mat,"Group",folder=True)
mat.spp_layers[1].depth = 1
folder.opacity = .67
group = sheet.Stack(mat).build("color")
assert abs(group.amount-.67)<1e-6 and group.inputs[1].inputs[0] is group.inputs[0]
folder.visible = False
assert sheet.Stack(mat).build("color").inputs[0]==base

chain = sheet.WHITE
for i in range(sheet.MAX_PASSES):
    chain = sheet.Pass("ADJUST",(chain,))
assert sheet.schedule(chain)[2]==2
try:
    sheet.schedule(sheet.Pass("INVERT",(chain,)))
except ValueError:
    pass
else:
    raise AssertionError("Missing preview limit")
addon.unregister()
print("PASS UV seams, visible tiles, live mask links, alpha, folders and bounded previews")
