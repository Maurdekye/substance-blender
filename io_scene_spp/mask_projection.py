"""Local projections of uniform, image and shape fills into a source mask."""
import math

import numpy as np
from mathutils import Euler

from . import padding, projection, region_raster


def settings(action,kind,**values):
    uv = action.get("uvTransformation") or action.get("uvTransformation0") or {}
    return dict(kind=kind,projection=action.get("projection",0),
                center=action.get("dddPosition",(0,0,0)),span=action.get("dddSize",(1,1,1)),
                euler=action.get("dddEulerAngles",(0,0,0)),depth=action.get("depthCulling",False),
                wrap=action.get("uvSamplingWrap",0),repeat=bool(action.get("dddWrap",1)),
                scale=uv.get("scaleFactors") or uv.get("scale") or (1,1),
                angle=uv.get("rotation",0),offset=uv.get("translation",(0,0)),**values)


def position_field(target,size):
    if (cached:=getattr(target,"project_positions",None)) is not None and len(cached)==size:
        return cached
    points = np.empty((size,size,3),np.float32)
    for i in range(3):
        points[:,:,i] = region_raster.positions(target.uv,target.co[:,:,i],size,outside=np.nan)
    # Extend island edges slightly for texture filtering.
    occupied = np.isfinite(points[:,:,0])
    if not occupied.all():
        padding.apply(points,padding.border(occupied,min(12,max(2,size//128))))
    target.project_positions = points
    return points


def projected(settings,target,size,base,*,image=None):
    """Composite where the fill lands. Separate projections can share one mask."""
    result = base.copy()
    proj = settings["projection"]
    if proj:
        field = position_field(target,size)
        rotation = np.asarray(Euler(settings["euler"],"XYZ").to_matrix(),np.float32)
        center = np.asarray(settings["center"],np.float32)
        span = np.asarray(settings["span"],np.float32)
        if not np.isfinite(span).all() or np.min(abs(span))<1e-8:
            raise ValueError("Invalid projection dimensions")
    uv = (np.arange(size,dtype=np.float32)+.5)/size-.5
    wrap = settings["wrap"] if not proj or settings["repeat"] else 0
    cos,sin = math.cos(settings["angle"]),math.sin(settings["angle"])
    sx,sy = settings["scale"]
    ox,oy = settings["offset"]
    for start in range(0,size,128):
        part = result[start:start+128]
        if proj:
            local = ((field[start:start+128]-center)@rotation)/span
            valid = np.isfinite(local).all(axis=2)
            local[~valid] = 0
            x,y,z = np.moveaxis(local,2,0)
            if proj==4:
                radius = np.hypot(x,z)
                if settings["depth"]:
                    valid &= radius<=1
                # A zero cylindrical angle faces +X in the normalized space.
                x = np.arctan2(-z,x)/(2*math.pi)
                y = y*.5
            else:
                if settings["depth"]:
                    valid &= abs(z)<=1
                x,y = x*.5,y*.5
        else:
            x,y = uv[None,:],uv[start:start+128,None]
            valid = np.ones(part.shape,bool)
        u,v = x-ox,y-oy
        u,v = (u*cos+v*sin)*sx+.5,(v*cos-u*sin)*sy+.5
        for bit,axis in enumerate((u,v)):
            if wrap&(1<<bit):
                axis %= 1
            else:
                valid &= (axis>=0)&(axis<=1)
        if not valid.any():
            continue
        kind = settings["kind"]
        if kind=="UNIFORM":
            part[valid] = settings["value"]
            continue
        if kind=="IMAGE":
            sample = projection.sample(image,np.column_stack([u[valid],v[valid]]))
            mono = sample[:,:3]@np.array([.2126,.7152,.0722],np.float32)
            part[valid] += sample[:,3]*settings["opacity"]*(mono-part[valid])
            continue
        if kind=="ROUND":
            distance = np.hypot(u-.5,v-.5)*2
            tone = np.clip((1-distance**2)/max(1.-settings["hardness"]**2,.001),0.,1.)
        elif kind=="GRADIENT":
            tone = v
        elif kind=="TILE":
            nx,ny = settings["tiles"]
            px,py = u*nx,v*ny
            radius = settings["width"]*.5
            if settings["variation"]:
                ix,iy = np.floor(px),np.floor(py)
                rng = np.random.default_rng(settings["seed"]&0xffffffff)
                grid = rng.random((256,256),dtype=np.float32)
                radius = radius*(1-settings["variation"]*grid[iy.astype(int)%256,ix.astype(int)%256])
            dx,dy = abs(px%1-.5),abs(py%1-.5)
            style = settings["style"]
            edge = np.hypot(dx,dy) if style in {2,3} else np.maximum(dx,dy)
            width = max(.00001,settings["bevel"] if style==9 else .5*max(nx,ny)/size)
            tone = np.clip((radius-edge)/width+(0 if style==9 else .5),0,1)
        else:
            raise ValueError("Unhandled projected fill")
        part[valid] = (1.-tone[valid]) if settings.get("invert") else tone[valid]
    return result
