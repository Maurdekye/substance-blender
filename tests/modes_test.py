"""Check shader and CPU agreement for channel and mask blending."""
from pathlib import Path
import sys

import bpy
import numpy as np

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph, exporter, patterns, mask_tools, modes


def stripe(values, axis):
    a=np.repeat(np.asarray(values,np.float32),32)
    v=np.broadcast_to(a,(256,256))
    return v.T if axis else v


addon.register()
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_plane_add()
obj=bpy.context.active_object
mat=bpy.data.materials.new("Blend comparisons")
obj.data.materials.append(mat)
a=stripe([0,.1,.2,.3,.5,.65,.8,1],False)
b=stripe([0,.1,.2,.3,.5,.65,.8,1],True)
left=graph.packed("Lower",patterns.mask_pixels(a),floating=True)
right=graph.packed("Upper",patterns.mask_pixels(b),floating=True)
graph.initialize(mat,{128:left},(.25,.33,.42))
mat.spp_ready=False
layer=mat.spp_layers.add()
layer.name="Color and material"
layer.use_rough=True
layer.map_rough=right
layer.opacity_rough=.7
layer.mask=left
layer.use_mask=False
step=layer.masks.add()
step.image=right
step.opacity=.7
mat.spp_index=0
mat.spp_ready=True
graph.build(mat)
yy,xx=np.mgrid[16:256:32,16:256:32]
comparisons=0
for mode,*_ in graph.MASK_MODES+modes.MASK_EXTRA:
    layer.blend_rough=mode
    step.blend=mode
    expected=a+.7*(modes.values(mode,a,b)-a)
    cpu=mask_tools.coverage(layer)
    assert np.allclose(cpu,expected.clip(0,1),atol=.0001), mode
    with exporter.baker(bpy.context,mat,256) as read:
        for key,ref in (("rough",expected),("mask",cpu)):
            actual=read(key)
            err=np.abs(actual[yy,xx]-ref[yy,xx])
            if err.max()>.001:
                idx=np.unravel_index(err.argmax(),err.shape)
                raise AssertionError((mode,key,idx,ref[yy,xx][idx],actual[yy,xx][idx],err.max()))
            comparisons+=1

# A custom mode must also update a linked constant after a slider edit.
layer.blend="HARD_LIGHT"
layer.color=(.41,.62,.27)
layer.color=(.11,.87,.36)
with exporter.baker(bpy.context,mat,256) as read:
    actual=read("color")[112,112]
ref=modes.values("HARD_LIGHT",np.asarray(mat.spp_diffuse),np.asarray(layer.color))
encoded=np.where(ref<.0031308,ref*12.92,1.055*ref**(1/2.4)-.055)
assert np.allclose(actual,encoded,atol=.001),(actual,encoded)
layer.blend="MIX"
assert mat.node_tree.nodes.get("SPP 0 color uniform") is None
assert modes.layer_mode("color",4)=="MULTIPLY" and modes.layer_mode("metal",999)=="MIX"
assert modes.layer_mode("color",10)==modes.layer_mode("rough",10)=="MULTIPLY"
addon.unregister()
print("PASS",comparisons,"shader and mask comparisons, constants and switching")
