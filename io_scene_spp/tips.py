"""Brush instructions observed in Painter projects and a standalone tip sampler."""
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


def stamp(out,center,radius,tip,ink,opacity,angle,image):
    """Interpolate premultiplied paint, or the three equal components of a mask."""
    size=len(out)
    x,y=center*size-.5
    r=min(max(radius*size,.7),size*.5)
    extent=r*1.415 if tip["kind"] in {"BITMAP","BOX"} else r
    x0,x1=max(0,int(x-extent)),min(size,int(x+extent)+2)
    y0,y1=max(0,int(y-extent)),min(size,int(y+extent)+2)
    if x0>=x1 or y0>=y1 or opacity<=0:
        return
    yy,xx=np.ogrid[y0:y1,x0:x1]
    u,v=(xx-x)/r,(yy-y)/r
    if angle:
        c,s=math.cos(angle),math.sin(angle)
        u,v=c*u+s*v,c*v-s*u
    a=shape(u,v,tip,image,1/r)
    region=out[y0:y1,x0:x1]
    region+=(a*opacity)[:,:,None]*(ink-region)


def line(out,samples,width,ink,opacity,tip,image):
    """Emit dabs along successive ray hits. Never bridge a gap across UV islands."""
    last=None
    spacing=min(5,max(.01,tip["spacing"]))
    size=len(out)
    hits=0
    carry=0.
    for idx,pt,scale,p in samples:
        if pt is None:
            last=None
            continue
        radius=max(.7/size,scale*width*.5*(tip["scale"]+(1-tip["scale"])*p))
        amount=min(1,max(0,opacity*(tip["flow"]+(1-tip["flow"])*p)))
        step=max(.7/size,spacing*2*radius)
        if last is not None:
            delta=pt-last
            dist=math.hypot(*delta)
            if dist>max(radius,old_r)*6:
                last=None
        if last is None:
            stamp(out,pt,radius,tip,ink,amount,tip["angle"],image)
            carry=step
            hits+=1
        elif dist>1e-12:
            theta=tip["angle"]+(math.atan2(delta[1],delta[0]) if tip["follow"] else 0.)
            carry=min(carry,step)
            while carry<=dist:
                t=carry/dist
                r=old_r+(radius-old_r)*t
                flow=old_flow+(amount-old_flow)*t
                stamp(out,last+t*delta,r,tip,ink,flow,theta,image)
                hits+=1
                carry+=max(.7/size,2*spacing*r)
            carry-=dist
        last,old_r,old_flow=pt,radius,amount
    return hits
