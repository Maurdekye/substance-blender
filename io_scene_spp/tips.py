"""Brush instructions observed in Painter projects and a standalone tip sampler."""
from functools import lru_cache
import json
import math
import numpy as np

from . import images, projection


def settings(action):
    brush=action["brush"]
    emitter=brush.get("stampsEmitter") or {}
    alpha=next(iter(images.sources(action,"sourceTransparent")),{})
    proc=alpha.get("procedural") or {}
    name=proc.get("urlToSbsRes","").partition("?")[0].rsplit("/",1)[-1]
    tweaks={v["identifier"]:v["value"] for v in proc.get("tweaks",[]) if "value" in v}
    token=images.resource(alpha)
    kind="BITMAP" if token else {
        "shape":"ROUND", "brush_maker_photoshop":"ROUND", "shape_cone":"CONE",
        "square_rectangle":"BOX", "SquareBrush":"BOX", "shape_brick":"BOX",
    }.get(name,"FALLBACK")
    sx,sy=1,1
    if name=="brush_maker_photoshop":
        sy=tweaks.get("roundness",1)
    elif name=="square_rectangle":
        sx,sy=tweaks.get("Size_xy",(1,1))
    elif name=="SquareBrush":
        sy=1-tweaks.get("Squeeze",0)*.01
    tip=dict(kind=kind,hard=float(tweaks.get("hardness",1)),axes=(max(.01,sx),max(.01,sy)),
             angle=emitter.get("rotation",0),spacing=emitter.get("spacing",.2),
             follow=emitter.get("followPath",False),
             scale=emitter.get("pressureSizeMinimum",0) if emitter.get("pressureSizeEnabled") else 1,
             flow=emitter.get("pressureFlowMinimum",0) if emitter.get("pressureFlowEnabled") else 1)
    if token:
        tip["bitmap"]=token
    return tip


def pressure(stroke,tip,path=False):
    """Sample pressure on the point timeline, preserving the original point order."""
    if tip["scale"]>=1 and tip["flow"]>=1:
        return tip
    pts=stroke["points"]
    if path:
        values=[p.get("pressure",1.) for p in pts]
    elif stroke.get("pressure"):
        keys=sorted((p["x"],p["value"]) for p in stroke["pressure"])
        x,y=zip(*keys)
        values=np.interp([p.get("time",0) for p in pts],x,y)
    else:
        return tip
    if len(values) and np.min(values)<.99999:
        return dict(tip,pressure=np.clip(values,0.,1.).round(6).tolist())
    return tip


def presets(row):
    choices=[]
    for ops in (row.paint_ops,row.mask_ops):
        for cmd in json.loads(ops or "[]"):
            if len(cmd)<8 or not cmd[7]:
                continue
            tip={k:v for k,v in cmd[7].items() if k!="pressure"}
            if tip not in choices:
                choices.append(tip)
                if len(choices)==32:
                    return json.dumps(choices,separators=(",",":"))
    return json.dumps(choices,separators=(",",":")) if choices else ""


def channel(image,alpha=False):
    data=projection.rgba(image)
    if alpha:
        return data[:,:,3].copy()
    return ((data[:,:,0]*.2126+data[:,:,1]*.7152+data[:,:,2]*.0722)*data[:,:,3]).clip(0,1)


def bitmap(tip,inputs,cache):
    key=tip.get("bitmap")
    if not key:
        return
    if key not in cache:
        image=next((r.image for r in inputs if r.role=="Brush tip" and r.action_uid==key),None)
        if image:
            cache[key]=channel(image)
        else:
            cache[key]=None
    return cache[key]


def shape(x,y,tip,image=None,step=0):
    """x,y are offsets in radii. step is the width of a pixel in these units."""
    kind=tip["kind"]
    if image is not None:
        h,w=image.shape
        u=(x+1)*(.5*w)-.5
        v=(y+1)*(.5*h)-.5
        inside=(u>=-.5)&(u<w-.5)&(v>=-.5)&(v<h-.5)
        u=np.clip(u,0,w-1)
        v=np.clip(v,0,h-1)
        i,j=u.astype(np.int32),v.astype(np.int32)
        m,n=np.minimum(i+1,w-1),np.minimum(j+1,h-1)
        a,b=u-i,v-j
        return inside*((1-a)*((1-b)*image[j,i]+b*image[n,i])+a*((1-b)*image[j,m]+b*image[n,m]))
    ax,ay=tip["axes"]
    x,y=x/ax,y/ay
    d=np.maximum(abs(x),abs(y)) if kind=="BOX" else np.sqrt(x*x+y*y)
    hard=min(1,max(0,tip["hard"]))
    if 1-hard<=step:
        return np.clip((1-d)/max(step,1e-6)+.5,0,1)
    t=np.clip((1-d)/(1-hard),0,1)
    return t if kind=="CONE" else t*t*(3-2*t)


@lru_cache(maxsize=8)
def _coordinates(size):
    # Share an immutable row of pixel indices across every dab of a stroke.
    a = np.arange(size,dtype=np.float64)
    a.flags.writeable = False
    return a


def stamp(out,center,radius,tip,ink,opacity,angle,image):
    """Interpolate premultiplied paint, or the three equal components of a mask."""
    size=len(out)
    x,y=center[0]*size-.5,center[1]*size-.5
    r=min(max(radius*size,.7),size*.5)
    extent=r*1.415 if tip["kind"] in {"BITMAP","BOX"} else r
    x0,x1=max(0,int(x-extent)),min(size,int(x+extent)+2)
    y0,y1=max(0,int(y-extent)),min(size,int(y+extent)+2)
    if x0>=x1 or y0>=y1 or opacity<=0:
        return
    axis=_coordinates(size)
    u,v=(axis[None,x0:x1]-x)/r,(axis[y0:y1,None]-y)/r
    if angle:
        c,s=math.cos(angle),math.sin(angle)
        u,v=c*u+s*v,c*v-s*u
    a=shape(u,v,tip,image,1/r)
    region=out[y0:y1,x0:x1]
    region+=(a*opacity)[:,:,None]*(ink-region)


def dabs(samples,size,width,opacity,tip):
    """Interpolate position, pressure and spacing without bridging UV gaps."""
    spacing = float(tip["spacing"])
    scale_min = float(tip["scale"])
    flow_min = float(tip["flow"])
    base = float(tip["angle"])
    half = float(width)*.5
    opacity = float(opacity)
    if not all(map(math.isfinite,(scale_min,flow_min,base,half,opacity,spacing,tip["hard"],*tip["axes"]))):
        raise ValueError("Non-finite brush setting")
    spacing = min(5.,max(.01,spacing))
    minimum = .7/size
    last = False
    for _,pt,scale,p in samples:
        if pt is None:
            last = False
            continue
        x,y = float(pt[0]),float(pt[1])
        p = float(p)
        radius = float(scale)*half*(scale_min+(1.-scale_min)*p)
        if not math.isfinite(x) or not math.isfinite(y) or not math.isfinite(radius):
            last = False
            continue
        radius = max(minimum,radius)
        amount = min(1.,max(0.,opacity*(flow_min+(1.-flow_min)*p)))
        step = max(minimum,spacing*2*radius)
        if last:
            dx,dy = x-old_x,y-old_y
            dist = math.hypot(dx,dy)
            if not math.isfinite(dist) or dist>max(radius,old_r)*6:
                last = False
        if not last:
            yield x,y,radius,amount,base
            carry = step
        elif dist>1e-12:
            theta = base+(math.atan2(dy,dx) if tip["follow"] else 0.)
            carry = min(carry,step)
            while carry<=dist:
                t = carry/dist
                r = old_r+(radius-old_r)*t
                flow = old_flow+(amount-old_flow)*t
                yield old_x+t*dx,old_y+t*dy,r,flow,theta
                carry += max(minimum,2*spacing*r)
            carry -= dist
        last = True
        old_x,old_y,old_r,old_flow = x,y,radius,amount


def line(out,samples,width,ink,opacity,tip,image,*,raster=None):
    """Emit dabs along successive ray hits, always preserving overlap order."""
    stream = dabs(samples,len(out),width,opacity,tip)
    if raster is not None and len(out)<=8192 and (image is None or max(image.shape)<=8192):
        return raster(out,stream,tip,ink,image)
    count = 0
    for x,y,r,flow,theta in stream:
        stamp(out,(x,y),r,tip,ink,flow,theta,image)
        count += 1
    return count
