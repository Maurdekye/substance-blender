"""Mixed brush channels must not leak from one footprint to another."""
from pathlib import Path
import json
import sys

import bpy
import numpy as np

root=Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
import io_scene_spp as addon
from io_scene_spp import graph, replay, projection, exporter, paint_history, targets, channels


def source(bit, v):
    return {"_class":"DataSourceUniform", "channelTypes":bit, "color":v if isinstance(v,tuple) else (v,)*3}


def mark(x, bits, *sources, erase=False):
    return {"_class":"DataActionEraser" if erase else "DataActionPaint", "channelTypes":bits,
            "brush":{"flow":1., "brushSize":.85}, "sourceColor":list(sources),
            "strokes":[{"viewType":0, "duplicateCount":0, "points":[{"position":(x,.5)}]}]}


def new_material(commands):
    obj=bpy.context.active_object
    mat=bpy.data.materials.new("Mixed paint")
    slot=obj.data.materials
    if slot:
        slot[0]=mat
    else:
        slot.append(mat)
    graph.initialize(mat,{},(.5,.5,.5))
    row=mat.spp_source.add()
    row.name="Marks"
    row.enabled=True
    breaks=[]
    row.paint_ops=replay.recipe({"items":commands},False,breaks)
    row.paint_breaks=json.dumps(breaks)
    mat.spp_size=mat.spp_rebuild_size="256"
    assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
    mat.spp_index=1
    return mat,graph.selected(mat)


def bake(mat):
    with exporter.baker(bpy.context,mat,256) as read:
        return {key:read(key) for key in ("color","height","rough","metal")}


def check(a):
    y=128
    for key, expected in (("rough",[.2,.3,.82,.3]),("height",[-.4,0.,.3,0.]),("metal",[.6,0.,0.,0.])):
        samples=a[key][y,[32,96,160,224]]
        assert np.allclose(samples,expected,atol=.008),(key,samples,expected)
    c=a["color"][y,[32,96,160,224]]
    assert c[0,0]>.99 and c[1,2]>.99
    assert np.allclose(c[2],c[3],atol=.003),c


addon.register()
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version=0
bpy.ops.mesh.primitive_plane_add()
red=mark(.125,1|2|128|8192,source(1,(1.,0.,0.)),source(2,-.4),source(128,.2),source(8192,.6))
blue=mark(.375,1,source(1,(0.,0.,1.)),source(128,.99))
data=mark(.625,2|128,source(128,.82),source(2,.3))
mat,layer=new_material([red,blue,data])
assert layer.paint and layer.map_height and layer.map_height.is_float
assert layer.cover_height and layer.cover_rough and layer.cover_metal
assert not layer.map_metal and abs(layer.metal-.6)<.001
a=bake(mat)
check(a)
# Rebuilt Painter rows resolve uncovered roughness against .3. The
# underlying Blender material without a saved roughness map still uses .5.
mat.spp_layers[0].visible=False
assert np.max(np.abs(bake(mat)["rough"]-.5))<.001
mat.spp_layers[0].visible=True
assert bpy.ops.spp.channel(channel="rough",action="COVER")=={"FINISHED"}
assert bpy.context.tool_settings.image_paint.canvas==layer.cover_rough
assert targets.current(mat)[2]
assert bpy.ops.spp.edit(action="EXIT")=={"FINISHED"}
layer.mask=graph.make_image("Mask",256,0.)
b=bake(mat)
assert np.max(np.abs(b["height"]))<.001 and np.max(np.abs(b["rough"]-.3))<.001
layer.mask=None
path=str(root/"work"/"ink.blend")
bpy.ops.wm.save_as_mainfile(filepath=path,check_existing=False)
bpy.ops.wm.open_mainfile(filepath=path)
ob=bpy.context.active_object
mat=ob.active_material
layer=graph.selected(mat)
assert layer.cover_rough.packed_file and layer.map_height.packed_file
check(bake(mat))
# Unpacking must make the data-only stroke a physical layer without a white color dab.
count,_=paint_history.unpack(ob,layer)
assert count==3
check(bake(mat))
# Channel erasure preserves base color and the untouched metallic value.
mat,layer=new_material([red,mark(.125,128,erase=True)])
a=bake(mat)
assert a["color"][128,32,0]>.99 and abs(a["rough"][128,32]-.3)<.005
assert abs(a["metal"][128,32]-.6)<.005
mat,layer=new_material([data])
assert not layer.paint and not layer.use_color and layer.cover_height and layer.use_height
a=bake(mat)
assert abs(a["height"][128,160]-.3)<.005
mat.spp_layer_channel="height"
assert bpy.ops.spp.target(part="CONTENT")=={"FINISHED"}
assert mat.spp_target=="CHANNEL" and bpy.context.tool_settings.image_paint.canvas==layer.cover_height
mat.spp_display_channel="STROKES"
def stroke_source(mat):
    color=mat.node_tree.nodes["SPP mask preview"].inputs["Color"]
    return color.links[0].from_socket
assert stroke_source(mat).node.image==layer.cover_height
mat.spp_layer_channel="color"
assert mat.spp_target=="CONTENT" and bpy.context.tool_settings.image_paint.canvas is None
assert bpy.ops.spp.edit(action="EXIT")=={"FINISHED"}
mat,layer=new_material([red])
assert not layer.cover_rough and not layer.map_rough and layer.use_rough
assert abs(layer.rough-.2)<.005 and layer.blend_height=="ADD"
original=bake(mat)
assert bpy.ops.spp.channel(action="SPLIT",channel="rough")=={"FINISHED"}
assert layer.cover_rough and bpy.context.tool_settings.image_paint.canvas==layer.cover_rough
assert bpy.ops.spp.edit(action="EXIT")=={"FINISHED"}
assert np.max(np.abs(original["rough"]-bake(mat)["rough"]))<.005
assert bpy.ops.spp.channel(action="SHARE",channel="rough")=={"FINISHED"}
assert not layer.cover_rough and mat.spp_target=="CONTENT"
mat.spp_display_channel="STROKES"
assert stroke_source(mat).name=="Alpha"
fill=graph.add_layer(mat,"Material")
fill.use_metal=True
assert bpy.ops.spp.channel(action="SPLIT",channel="metal")=={"FINISHED"}
assert fill.cover_metal.get("spp_white_mask") and fill.cover_metal.packed_file
assert bpy.ops.spp.edit(action="EXIT")=={"FINISHED"}
addon.unregister()
print("PASS material values, mixed footprints, skipped color, eraser, signed height, mask, painting, unpack and reload")
