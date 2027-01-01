"""A small offline stroke sketch. No data from this preview reaches a paint canvas."""
from functools import lru_cache
from math import cos, pi, sin, sqrt
from typing import NamedTuple

import numpy as np

from . import shapes


SIDE = 96


class Sample(NamedTuple):
    tip: str
    bitmap: bytes
    radius: int
    strength: float
    spacing: int
    hardness: float
    angle: float
    follow: bool
    random: float
    jitter: float
    pressure_size: bool
    pressure_flow: bool
    accumulate: bool
    color: tuple
    path: tuple


@lru_cache(maxsize=32)
def plane(tip,bitmap):
    if tip in shapes.TIPS:
        return shapes.tip(tip,*shapes.grid(128))
    if bitmap and len(bitmap)==SIDE*SIDE:
        return np.frombuffer(bitmap,dtype=np.uint8).reshape(SIDE,SIDE).astype("f")/255
    if bitmap and len(bitmap)==16*16*4:
        return np.frombuffer(bitmap,dtype=np.uint8).reshape(16,16,4)[:,:,0].astype("f")/255
    return np.ones((4,4),dtype="f")


def trace(points,width,height,step):
    if points:
        path = np.asarray(points,dtype="f")*(width,height)
    else:
        t = np.linspace(0,1,91,dtype="f")
        path = np.column_stack((width*(.075+.85*t),height*(.5+.195*np.sin(t*2*pi-.45))))
    if len(path)==1:
        return path,np.zeros(1),np.ones(1)
    direction = np.diff(path,axis=0)
    length = np.sqrt(np.square(direction).sum(axis=1))
    distance = np.r_[0.,length.cumsum()]
    if distance[-1]<.1:
        return path[:1],np.zeros(1),np.ones(1)
    # Cap long custom scribbles so dragging remains inexpensive.
    step = max(step,distance[-1]/360)
    u = np.arange(0,distance[-1],step)
    k = np.searchsorted(distance[1:],u,side="right").clip(0,len(direction)-1)
    weight = (u-distance[k])/np.maximum(length[k],.0001)
    xy = path[k]+weight[:,None]*direction[k]
    a = np.arctan2(direction[k,1],direction[k,0])
    return xy,a,.24+.76*np.sin(pi*u/distance[-1])


def texture(sample):
    """Illustrate spacing and orientation with an approximate, size-compressed stroke."""
    w,h = 280,80
    out = np.zeros((h,w),dtype="f")
    tip = plane(sample.tip,sample.bitmap)
    size = min(25.,max(2.,2.3*sqrt(sample.radius)))
    path,angles,pressure = trace(sample.path,w,h,max(.85,2*size*sample.spacing*.01))
    rng = np.random.default_rng(716)
    angles = angles-pi/2 if sample.follow else np.zeros(len(path))
    angles += sample.angle
    if sample.random:
        angles += rng.uniform(-.5,.5,len(path))*sample.random
    if sample.jitter:
        path = path+rng.uniform(-1,1,path.shape)*(size*sample.jitter*.65)
    rim = 1.-min(.998,max(.001,sample.hardness))
    n = len(tip)
    axis = np.arange(max(w,h),dtype="f")+.5
    for (cx,cy),a,f in zip(path,angles,pressure):
        radius = size*(f if sample.pressure_size else 1.)
        flow = min(1.,sample.strength)*(f if sample.pressure_flow else 1.)
        x0,y0 = max(0,int(cx-radius)-1),max(0,int(cy-radius)-1)
        x1,y1 = min(w,int(cx+radius)+2),min(h,int(cy+radius)+2)
        if x0>=x1 or y0>=y1:
            continue
        x,y = (axis[x0:x1]-cx)/radius,(axis[y0:y1,None]-cy)/radius
        falloff = np.clip((1.-np.hypot(x,y))/max(rim,.8/radius)+.03,0,1)
        co,si = cos(a),sin(a)
        u = ((co*x+si*y+1)*(n/2)).astype("i").clip(0,n-1)
        v = ((co*y-si*x+1)*(n/2)).astype("i").clip(0,n-1)
        mark = tip[v,u]*falloff*flow
        area = out[y0:y1,x0:x1]
        if sample.accumulate:
            area += (1.-area)*mark
        else:
            np.maximum(area,mark,out=area)
    rgba = np.empty((h,w,4),"f")
    rgba[:,:,:3] = out[:,:,None]*np.array(sample.color[:3],dtype="f")
    rgba[:,:,3] = out
    return np.clip(rgba,0,1)
