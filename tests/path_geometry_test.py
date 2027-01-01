"""Bake an editable stripe across a UV split without marking the underlying panel."""
from pathlib import Path
import sys
import time

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import path_curve as curves, path_raster as raster, path_surface as surfaces


def panels(matrix=None):
    pts = [(x,y,0.) for x in (0.,.5,1.) for y in (0.,1.)]
    pts.extend([(x,y,-.018) for x in (0.,1.) for y in (0.,1.)])
    ids = []
    uv = []
    for i,(u0,u1,v0,v1) in enumerate(((0,.4,0,.48),(.6,1.,0,.48),(0,1,.54,1))):
        off = (0,2,6)[i]
        ids.extend([(off,off+2,off+3),(off,off+3,off+1)])
        uv.extend([[(u0,v0),(u1,v0),(u1,v1)],[(u0,v0),(u1,v1),(u0,v1)]])
    return surfaces.Surface(pts,ids,uv,np.arange(6),np.eye(4) if matrix is None else matrix)


obj = panels()
left = obj.uv_point((.1,.24))
right = obj.uv_point((.9,.24))
assert obj.part[left.face]==obj.part[right.face]
assert obj.uv_point((.5,.25)) is None
assert obj.uv_point((.5,.73),obj.part[left.face]) is None
curve = curves.build(obj,[left,right])
assert abs(curve.total-.75)<1.e-5
assert np.max(abs(curve.xyz[:,2]))<.02
params = raster.settings(width=.1,fit="STRETCH")
t = time.monotonic()
mask = raster.rasterize(obj,curve,512,params)
print("SEAM",round(time.monotonic()-t,4),mask.max(),mask.sum(),flush=True)
assert np.all(mask[121:125,55:203]>.99) and np.all(mask[121:125,309:455]>.99)
assert mask[:,205:307].max()==0 and mask[266:].max()==0
assert 23<=np.count_nonzero(mask[:,94]>.5)<=26
assert abs(float(mask.sum())-512**2*.6*.048)<75
assert mask[:,0:49].max()==0 and mask[:,463:].max()==0
grad = np.broadcast_to((np.arange(256,dtype="f")+.5)/256,(32,256))
out = raster.rasterize(obj,curve,512,params,grad)
assert abs(out[122,203]-.5)<.02 and abs(out[122,308]-.5)<.02
assert abs(out[122,103]-.17)<.01 and abs(out[122,409]-.83)<.01
rgba = np.stack([grad,1.-grad,np.ones_like(grad),np.full_like(grad,.75)],axis=-1)
colored = raster.rasterize(obj,curve,(512,512),params,rgba)
assert np.allclose(colored[122,308],[.5,.5,1.,.75],atol=.02)
assert np.array_equal(colored[266:,:,:],np.zeros_like(colored[266:,:,:]))
multi = raster.rasterize(obj,curve,512,{**params,"fit":"COUNT","repeat":2,"mirror":True},grad)
assert np.isclose(multi[122,203],1.,atol=.02) and np.isclose(multi[122,308],1.,atol=.02)
dabs = raster.rasterize(obj,curve,512,{**params,"stroke":"DABS","spacing":1.5},np.ones((64,64),"f"))
assert np.count_nonzero(np.diff((dabs[122]>.5).astype(int))>0)==6
corner = obj.uv_point((.2,.412))
corner.sharp = True
points = [left,corner,right]
closed = curves.build(obj,points,True)
assert np.allclose(closed.xyz[0],closed.xyz[-1]) and closed.total>1.6
raw = curves.serialize(obj,points,params)
assert curves.read(obj,raw)==(points,params)
assert np.isfinite(raster.rasterize(obj,closed,256,params)).all()
mirrored = panels(np.diag([-.75,1.,1.,1.]))
knots,_ = curves.read(mirrored,raw)
assert knots==points
stripe = raster.rasterize(mirrored,curves.build(mirrored,[left,right]),512,params)
assert np.allclose(mask,stripe,atol=.02)
for bad in ([],[left,left],[left,obj.uv_point((.3,.7))]):
    try:
        curves.build(obj,bad)
    except ValueError:
        continue
    raise AssertionError("Invalid path accepted")
for raw in ("{}","","[]","null"):
    try:
        curves.read(obj,raw)
    except ValueError:
        continue
    raise AssertionError("Invalid record accepted")
left.pressure,right.pressure = .15,1.
taper = curves.build(obj,[left,right])
thin = raster.rasterize(obj,taper,512,params)
assert np.count_nonzero(thin[:,75]>.5)<8 and np.count_nonzero(thin[:,430]>.5)>=21
fade = raster.rasterize(obj,taper,512,{**params,"pressure_width":False,"pressure_flow":True})
assert .2<fade[122,75]<.25 and fade[122,430]>.90
assert curves.read(obj,curves.serialize(obj,[left,right],params))[0]==[left,right]
left.pressure = 1.
fine = curves.build(obj,[left,right])
subpixel = {**params,"width":.0032}
low = raster.rasterize(obj,fine,128,subpixel,smooth=True)
assert low.sum()>10. and np.max(low)<.3
assert np.isclose(float(low.sum()),.0032*128**2*.6*.48,rtol=.05),low.sum()
red = np.broadcast_to(np.array([1.,0.,0.,1.],"f"),(16,16,4))
color = raster.rasterize(obj,fine,128,subpixel,red,smooth=True)
assert np.allclose(color[:,:,3],low,atol=.002)
assert np.allclose(color[color[:,:,3]>.001,0],1.)
print("PASS curve, split UVs, color, alpha, depth, disconnected part, mirror and dabs")
