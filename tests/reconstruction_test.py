"""Independent geometry and channel checks for the reconstruction path."""
from pathlib import Path
import math
import sys
from types import SimpleNamespace

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import (exporter,graph,mask_fields,mask_projection,modes,projection,
                          replay,stored_channels)

# The cylinder seam faces -X. A 90-degree UV turn converts its longitude to V.
size = 64
base = np.zeros((size,size),np.float32)
points = np.zeros((size,size,3),np.float32)
turn = ((np.arange(size)+.5)/size-.5)*2*math.pi
points[:,:,0] = .9*np.cos(turn)
points[:,:,2] = -.9*np.sin(turn)
points[:,:,1] = np.linspace(-.8,.8,size)[:,None]
target = SimpleNamespace(project_positions=points)
spec = mask_projection.settings(dict(projection=4,depthCulling=True),"GRADIENT")
result = mask_projection.projected(spec,target,size,base)
assert np.allclose(result,points[:,:,1]*.5+.5)
spec["angle"] = -math.pi/2
result = mask_projection.projected(spec,target,size,base)
assert np.allclose(result,(np.arange(size)+.5)/size,atol=1.e-6)
spec["span"] = (.4,1.,.4)
assert not mask_projection.projected(spec,target,size,base).any()
v = mask_fields.gradient(dict(first=(0,-1,0),second=(0,1,0)),points)
assert np.allclose(v,(points[:,:,1]+1)/2)
values = np.broadcast_to(np.linspace(0.,1.,size,dtype=np.float32),base.shape)
settings = dict(mode=1,weights=(1.,0.,0.,0.,0.,0.,0.))
assert np.allclose(mask_fields.curvature(settings,values,size),np.maximum(2*values-1,0))
step = (values>.5).astype(np.float32)
for sign in (-1,1):
    bevel = mask_fields.bevel(step,sign*.6,2.)
    assert np.isfinite(bevel).all() and bevel.min()==0 and bevel.max()==1
    assert (bevel.mean()-.5)*sign>0
assert np.allclose(mask_fields.bevel(step,0.,2.),step)

# A 3D brush size in screen mode uses a different basis from a UV-view stroke.
identity = np.identity(4).ravel().tolist()
stroke = dict(points=[dict(position=(.5,.5))],viewType=1,viewMatrix=identity,
              projectionMatrix=identity,duplicateCount=0)
brush = dict(brushSize=.2,brushSizeSpace=1,flow=.8)
source = dict(_class="DataSourceUniform",color=(.25,.5,.8),channelTypes=1)
paint = dict(_class="DataActionPaint",brush=brush,sourceColor=[source],
             strokes=[stroke,dict(stroke,viewType=0)],channelTypes=1)
assert [c[5] for c in replay.commands(dict(items=[paint]),False)]==[.1,.2]
assert modes.layer_mode("color",5)=="BURN"
assert np.allclose(modes.values("BURN",np.float32([.8,.3,.4,1.]),np.float32([.5,.2,0.,.7])),
                   [.6,0.,0.,1.])

def find(*layers):
    return stored_channels.isolated(dict(stacks=[dict(stack=dict(items=layers))]))


vector = dict(_class="DataSourceVectorial",channelTypes=1)
fill = dict(_class="DataActionFill",sources=[vector],channelTypes=1)
record = dict(uid=8,enabled=True,actions=dict(items=[fill]))
other = dict(record,uid=9)
assert find(record)=={"8":("vector",1)}
assert not find(record,other)
assert not find(dict(record,maskActions=dict(items=[])))
assert not find(dict(record,perChannelBlending=[dict(opacity=.5,channelTypes=1)]))
assert find(record,dict(other,enabled=False))==find(record)
group = dict(uid=10,subStack=dict(items=[record]))
assert find(group)==find(record)
assert not find(dict(group,enabledMeshList=["Part"]))
assert not find(dict(group,enabled=False))
assert not find(dict(record,actions=dict(items=[paint])))
brush["stampsEmitter"] = dict(_class="DataEmitterPhysics")
assert find(dict(record,actions=dict(items=[paint])))=={"8":("particle",1)}
# Keep the original saved image immutable and copy only explicitly isolated inputs.
addon.register()
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_plane_add()
obj = bpy.context.active_object
mat = bpy.data.materials.new("Unrelated channel")
obj.data.materials.append(mat)
a = np.ones((size,size,4),np.float32)
a[:,:,:3] = (.17,.43,.61)
image = graph.packed("Saved",a,color=True)
graph.initialize(mat,{1:image},(.17,.36,.42))
layer = graph.add_layer(mat,"Vector")
layer.use_color = False
layer.visible = False
row = mat.spp_source.add()
row.enabled = True
row["saved_kind"],row["saved_flags"] = "vector",1
notes = ["No supported source"]
stored_channels.apply(mat,row,layer,32,notes)
assert layer.visible and layer.paint!=image and layer.paint.size[:]==(32,32)
assert notes==["Saved vector pixels • Base Color"]
before = projection.rgba(image)
assert np.allclose(projection.rgba(layer.paint),before[::2,::2])
values = projection.rgba(layer.paint)
values[:,:,0] = .8
layer.paint.pixels.foreach_set(values.ravel())
layer.paint.update()
assert np.array_equal(before,projection.rgba(image))
# Clamp full-strength color burn before applying fractional opacity.
layer.blend = "BURN"
layer.opacity = .23
with exporter.baker(bpy.context,mat,256) as read:
    pixels = read("color")[120,120]
from io_scene_spp.color_links import encoded,linear
low = np.array(list(map(linear,before[0,0,:3])))
high = np.array(list(map(linear,projection.rgba(layer.paint)[0,0,:3])))
expected = low+.23*(np.clip(1.-(1.-low)/high,0,1)-low)
assert np.allclose(pixels,list(map(encoded,expected)),atol=.002),(pixels,expected)
addon.unregister()
print("PASS cylinder, gradients, bevel, brush size, stored input isolation and burn")
