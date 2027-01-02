"""Known UVs, positions, projections and image samples, independent of .spp files."""
import math
from pathlib import Path
import sys
from types import SimpleNamespace

import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from io_scene_spp import effects, mask_projection as mp, patterns


size = 256
uv = np.float32([[(0,0),(1,0),(1,1)],[(0,0),(1,1),(0,1)]])
co = np.concatenate((uv*2-1,np.zeros((2,3,1),np.float32)),axis=2)
target = SimpleNamespace(co=co,uv=uv)
axis = (np.arange(size,dtype=np.float32)+.5)/size
base = np.zeros((size,size),np.float32)
field = mp.position_field(target,size)
assert np.allclose(field[:,:,0],2*axis-1,atol=1e-6)
assert np.allclose(field[:,:,1],2*axis[:,None]-1,atol=1e-6)
assert field is mp.position_field(target,size)


def evaluate(kind,settings,**kw):
    return mp.projected(mp.settings(settings,kind,**kw),target,size,base)


planar = {"projection":1,"dddSize":(1.,1.,.1),"depthCulling":True}
test = evaluate("GRADIENT",planar)
assert np.allclose(test,axis[:,None])
rotated = evaluate("GRADIENT",dict(planar,dddEulerAngles=(0.,0.,math.pi/2)))
assert np.allclose(rotated,1-axis,atol=1e-6)
assert not evaluate("UNIFORM",dict(planar,dddPosition=(0.,0.,.2)),value=1.).any()
crop = evaluate("UNIFORM",dict(planar,dddSize=(.5,.5,1)),value=.75)
assert np.all(crop[64:192,64:192]==.75) and (crop>0).sum()==128*128
half = evaluate("UNIFORM",{"uvTransformation":{"translation":[.5,0]}},value=1)
assert not half[:,:128].any() and half[:,128:].all()
assert evaluate("UNIFORM",{"uvSamplingWrap":1,"uvTransformation":{"translation":[.5,0]}},value=1).all()
cyl = evaluate("GRADIENT",{"projection":4})
assert np.allclose(cyl,axis[:,None])
circle = evaluate("ROUND",planar,hardness=.5)
assert circle[127,127]==1 and circle[0,0]==0 and .3<circle[128,230]<.6
assert np.allclose(evaluate("ROUND",planar,invert=True,hardness=.5),1-circle)
settings = dict(tiles=(4,2),seed=3,width=.8,variation=.5,style=2,bevel=.5)
a = evaluate("TILE",planar,**settings)
assert a[64,32]==1 and a[64,63]==0 and np.unique(a).size>10
assert np.array_equal(a,evaluate("TILE",planar,**settings))
img = np.ones((16,16,4),np.float32)
img[:,:,3] = .5
values = mp.projected(mp.settings(planar,"IMAGE",opacity=.4),target,size,base,image=img)
assert np.allclose(values,.2) and not base.any()
assert np.allclose(effects.remap(axis,effects.adjustment({"levels":{
    "outputMinimum":[1.],"outputMaximum":[0.]}})),1-axis)
for kind in ("CONCRETE","WHITE"):
    noise = patterns.pattern(kind,256,width=.005,center=.15,seed=4)
    assert abs(noise.mean()-.15)<.01 and noise.std()>1e-6
    assert np.array_equal(noise,patterns.pattern(kind,256,width=.005,center=.15,seed=4))
print("PASS UV transforms, planar depth, cylinder height, shapes, projected images, remap and scalar detail")
