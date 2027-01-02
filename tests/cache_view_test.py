"""Resolve synthetic sRGB, HDR and tangent normal coverage with a scalar oracle."""
from pathlib import Path
from math import acos, cos, hypot, sin, sqrt
import sys

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from io_scene_spp import cache_view, graph, projection


def decode(v):
    s = int(v)/255.
    return s/12.92 if s<=.04045 else ((s+.055)/1.055)**2.4


def srgb(v):
    x = min(1.,max(0.,v))
    return 12.92*x if x<=.0031308 else 1.055*x**(1./2.4)-.055


def reference(data,channel,step,directx):
    flag = channel
    n = data.shape[0]//step
    w = data.shape[1]//step
    out = np.ones((n,w,4),np.float64)
    for y in range(n):
        for x in range(w):
            rect = data[y*step:(y+1)*step,x*step:(x+1)*step].reshape(-1,4)
            if flag in {1,16}:
                for k in range(3):
                    energy = sum(decode(d[k]) for d in rect)/len(rect)
                    if flag==1:
                        energy += .5*(1.-np.mean(rect[:,3],dtype=np.float64)/255.)
                    out[y,x,k] = srgb(energy)
                continue
            a,b,c,weight = np.mean(rect,axis=0,dtype=np.float64)
            if data.dtype.kind=="u":
                m = np.iinfo(data.dtype).max
                a,b,c,weight = (v/m for v in (a,b,c,weight))
            if weight==0 or (a,b,c)==(0,0,0):
                vals = (.5,.5,1.)
            elif weight>=1:
                vals = (a,b,c)
            else:
                u,v,z = 2*a/weight-1.,2*b/weight-1.,max(.001,2*c/weight-1.)
                d = hypot(u,v)
                phi = weight*acos(min(1.,z/sqrt(d*d+z*z)))
                scale = sin(phi)/d if d else 0.
                vals = (.5+.5*u*scale,.5+.5*v*scale,.5+.5*cos(phi))
            out[y,x,:3] = (vals[0],1.-vals[1] if directx else vals[1],vals[2])
    return out


def check(data,channel,fmt,directx=False):
    original = data.copy()
    data.flags.writeable = False
    for step in (1,2,4,8):
        size = max(data.shape[:2])//step
        truth = reference(data,channel,step,directx)
        raw = (cache_view.normals(data,step,directx) if channel==4194304 else
               cache_view.color(data,step,srgb=True,background=.5 if channel==1 else 0.))
        assert np.allclose(raw,truth,atol=.000004,rtol=0.),np.abs(raw-truth).max()
        image = graph.convert("Coverage",channel,data,size,directx,format_id=fmt)
        try:
            actual = projection.rgba(image)
            assert np.max(np.abs(actual-truth)) <= (.5005/255 if channel in {1,16} else .000005)
            assert np.all(actual[:,:,3]==1.)
        finally:
            bpy.data.images.remove(image)
    assert np.array_equal(original,data)


rng = np.random.default_rng(255)
color = rng.integers(0,256,size=(8,16,4),dtype=np.uint8)
color[0,0] = (0,0,0,0)
color[0,1] = (188,188,188,128)
color[0,2] = (255,0,0,255)
for flag in (1,16):
    check(color,flag,35907)
assert np.isclose(cache_view.color(color,1,srgb=True)[0,0,0],srgb(.5))
# A black and white pair must average in linear light.
board = np.array([[(0,0,0,255),(255,255,255,255)]]*2,np.uint8)
assert np.isclose(cache_view.color(board,2,srgb=True)[0,0,0],srgb(.5))
hdr = np.array([[[2.,.2,.4,.5],[.1,.2,.9,1.]]],np.float32)
assert np.allclose(cache_view.color(hdr,1,srgb=False)[0,0],(2.25,.45,.65,1.))

normal = rng.random((8,16,4),dtype=np.float32)
normal[:,:,:3] *= normal[:,:,3:]
normal[0,:4] = [(0,0,0,0),(0,0,0,.65),(.25,.25,.5,.5),(.4,.3,.7,1.)]
for directx in (False,True):
    check(normal.astype(np.float16),4194304,34842,directx)
    check((normal*65535).astype(np.uint16),4194304,32859,directx)

for f in (lambda:cache_view.normals(np.full((1,2,4),np.nan),1,False),
          lambda:cache_view.color(np.full((1,2,4),np.inf),1,srgb=False),
          lambda:cache_view.normals(np.zeros((2,2,2)),1,False),
          lambda:cache_view.color(np.ones((2,2,4)),1,srgb=True)):
    try:
        f()
        raise AssertionError("Invalid data accepted")
    except ValueError:
        pass
assert graph.backdrop({"shader_backdrop":True},"color",(.8,)*3)==(.5,)*3
assert graph.backdrop({"vector_backdrop":True},"color",(.8,)*3)==(0.,)*3
assert graph.backdrop({},"color",(.8,)*3)==(.8,)*3
print("PASS coverage, sRGB filtering, alpha, emission, angular normal attenuation, HDR and prior scenes")
