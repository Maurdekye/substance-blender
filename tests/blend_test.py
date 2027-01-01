"""Match CPU mask math to Cycles and edit saved Painter mask actions."""
from pathlib import Path
import sys
import json
import bpy
import numpy as np

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph, exporter

addon.register()
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version=0
bpy.ops.mesh.primitive_plane_add()
obj=bpy.context.object
mat=bpy.data.materials.new("Test")
obj.data.materials.append(mat)
graph.initialize(mat,{},(.5,.5,.5))
mat.spp_size="256"
def read(name):
    with exporter.baker(bpy.context,mat,64) as bake:
        return bake(name)[30,20]

base=graph.add_layer(mat,"Base")
base.use_normal=True
base.normal=(.8,.5,.9)
base.use_metal=True
base.metal=.25
base.use_height=True
base.height=.4
base.use_rough=True
base.rough=.6
layer=graph.add_layer(mat,"Detail")
layer.use_normal=True
layer.normal=(.5,.9,.8)
layer.use_metal=True
layer.metal=.5
layer.use_height=True
layer.height=-.1
layer.use_rough=True
layer.rough=.2
layer.blend_rough="MULTIPLY"
layer.blend_metal="SCREEN"
layer.blend_height="ADD"
layer.opacity_rough=.5
assert np.isclose(read("rough"),.36,atol=.0005)
assert np.isclose(read("metal"),.625,atol=.0005)
assert np.isclose(read("height"),.3,atol=.0005)
def expect(normal):
    expected=np.array(normal)/np.linalg.norm(normal)*.5+.5
    result=read("normal")
    assert np.allclose(result,expected,atol=.001),(result,expected)

expect((0,.8,.6))
layer.blend_normal="WHITEOUT"
expect((.6,.8,.48))
layer.blend_normal="RNM"
expect((.36,.8,.48))
layer.blend_normal="INVERSE"
expect((.6,.64,.48))
layer.normal=(.5,.5,1)
expect((.6,0,.8))
layer.blend_normal="RNM"
expect((.6,0,.8))
layer.normal=(.5,.9,.8)
layer.visible=False
expect((.6,0,.8))
layer.visible=True
layer.coverage=graph.make_image("Reveal",256,1.)
nodes=mat.node_tree.nodes
def output():
    return nodes["SPP Output"].inputs["Surface"].links[0].from_node
for key,*_ in graph.CHANNEL_INFO:
    mat.spp_display_channel=key
    assert output().name=="SPP mask preview"
    if key=="height":
        assert nodes.get("SPP signed preview")
    assert np.isclose(read("rough"),.36,atol=.0005)
mat.spp_display_channel="STROKES"
assert output().inputs["Color"].links[0].from_node.name=="SPP 0 coverage"
layer.mask=graph.make_image("Independent",256,0.)
mat.spp_preview=True
assert output().inputs["Color"].links[0].from_node.name=="SPP 0 invert"
mat.spp_preview=False
assert output().inputs["Color"].links[0].from_node.name=="SPP 0 coverage"
mat.spp_display_channel="LIT"
assert output().name=="SPP Surface"
assert not nodes.get("SPP signed preview")
assert np.isclose(read("rough"),.6,atol=.0005)
addon.unregister()
print("PASS Channels, blending, normal detail, preview and export isolation")
