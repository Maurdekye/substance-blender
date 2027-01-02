"""Check brush coverage, gaps, pressure, symmetry and the optional CPU path."""
from pathlib import Path
import sys
from unittest.mock import patch

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from io_scene_spp import fast_cache, fast_strokes, tips, replay


ink = np.array([1.,.25,0.,1.],np.float32)
tip = dict(kind="BOX",hard=1.,spacing=.25,axes=(1.,1.),scale=0.,flow=0.,
           angle=0.,follow=False)


def sample(x,y,p=1.):
    return None,(x,y),1.,p


def check_dabs():
    # A hard nib stays opaque in the middle and half-covered at its edge.
    out = np.zeros((64,64,4),np.float32)
    pts = [sample(16.5/64,23.5/64)]
    assert tips.line(out,pts,.125,ink,.75,tip,None)==1
    np.testing.assert_array_equal(out[23,16],ink*.75)
    np.testing.assert_array_equal(out[23,20],ink*.375)
    assert not out[23,21].any()
    # The first spacing interval is measured at half pressure.
    pts = [sample(.25,.2,.5),sample(.3125,.2)]
    ds = list(tips.dabs(pts,64,.25,1.,tip))
    np.testing.assert_allclose(ds,[(.25,.2,.0625,.5,0.),(.28125,.2,.09375,.75,0.)])
    gap = None,None,0.,1.
    # Breaks and jumps across islands must never leave connecting lines.
    pts = [sample(.2,.5),gap,sample(.3,.5),sample(.9,.1)]
    assert len(list(tips.dabs(pts,64,.1,1.,tip)))==3
    assert len(list(tips.dabs([sample(.1,.1),sample(np.nan,.1),sample(.2,.1)],
                               64,.1,1.,tip)))==2
    with np.testing.assert_raises(ValueError):
        list(tips.dabs(pts,64,np.inf,1.,tip))


def check_hits():
    # A plane in recorded space with a non-square UV mapping.
    bpy.ops.mesh.primitive_plane_add(size=2)
    obj = bpy.context.object
    obj.rotation_euler.x = np.pi/2
    bpy.ops.object.transform_apply(location=False,rotation=True,scale=False)
    target = replay.Target(obj)
    m = np.eye(4)
    m[2,2] = 3
    m[3,2] = 2
    pts = [[.5+.29*np.sin(k*.015),.13+.74*(k%99)/99] for k in range(4107)]
    pts[430] = [2.,.4]
    pts[4095] = [-2.,.4]
    opts = dict(tip,pressure=np.linspace(.1,.9,len(pts)).tolist())
    mirror = np.diag([-1.,1.,1.,1.]).ravel().tolist()
    assert not target.bvhs
    direct = list(target.brush_hits(pts,None,None,opts))
    assert len(direct)==len(pts) and not target.bvhs and direct[430][1]==pts[430]
    for sym in (None,mirror):
        a = list(target.hits(pts,m.ravel(),sym,opts))
        b = list(target.brush_hits(pts,m.ravel(),sym,opts))
        assert len(a)==len(b)==len(pts)
        assert sum(1 for face,*_ in b if face is not None)==len(pts)-2
        valid = []
        for x,y in zip(a,b):
            assert x[0]==y[0] and x[2:]==y[2:]
            if x[1] is None:
                assert y[1] is None
            else:
                valid.append((x[1],y[1]))
        ref,batch = zip(*valid)
        np.testing.assert_allclose(batch,ref,atol=1e-14)
    assert not list(target.brush_hits(pts,np.zeros((4,4)),None,opts))


def compare(native):
    rng = np.random.default_rng(81234)
    count = 0
    for i in range(42):
        size = (32,128,512)[i%3]
        xy = rng.uniform(.2,.8,2)+np.cumsum(rng.normal(0,.004,(300,2)),axis=0)
        samples = [(0,p if j!=110 else None,.35+.1*np.cos(j*.02),float(rng.random()))
                   for j,p in enumerate(xy)]
        kind = ("BOX","CONE","ROUND","BITMAP","FALLBACK","ROUND","BITMAP")[i%7]
        style = dict(kind=kind,axes=[.9,.54],scale=float(rng.random()),flow=float(rng.random()),
                     hard=(0,.45,.9,1.)[i%4],angle=(.25 if i%3 else 0.),spacing=.042,follow=i%2==1)
        image = rng.random((43,23),dtype=np.float32) if kind=="BITMAP" and i%9 else None
        color = rng.random(4,dtype=np.float32)
        alpha = float(rng.random())
        width = .011+.11*float(rng.random())
        a = rng.random((size,size,4),dtype=np.float32)
        b = a.copy()
        n = tips.line(a,samples,width,color,alpha,style,image)
        assert n==tips.line(b,samples,width,color,alpha,style,image,raster=native)
        np.testing.assert_array_equal(a,b)
        count += n
    assert count>19000
    with np.testing.assert_raises(ValueError):
        native(a[::2],[],tip,ink,None)
    with np.testing.assert_raises(ValueError):
        native(a,[(.5,.5,.01,float('inf'),0.)],tip,ink,None)
    np.testing.assert_array_equal(a,b)
    return count


check_dabs()
check_hits()
with patch.object(fast_cache,"DIGEST",""),fast_strokes.engine() as fallback:
    assert fallback is None
with fast_strokes.engine() as engine:
    if fast_cache.DIGEST:
        assert engine is not None
        print("PASS Windows strokes",compare(engine))
    else:
        assert engine is None
if engine:
    with np.testing.assert_raises(RuntimeError):
        engine(np.empty((16,16,4),np.float32),[],tip,ink,None)
print("PASS stroke interpolation, camera rays, UV and mirrored hits")
