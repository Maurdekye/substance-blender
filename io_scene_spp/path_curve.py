"""Editable curves on a normalized, evaluated surface. No Blender data is held."""
from dataclasses import dataclass
import json
import math

import numpy as np


MAX_KNOTS = 256
MAX_SEGMENTS = 2048


def dot(a,b):
    return np.einsum("...i,...i->...",a,b)


def length(a):
    return np.sqrt(np.maximum(dot(a,a),0.))


def unit(a):
    return a/np.maximum(length(a)[...,None],1.e-12)


def unit_at(a,b,weight):
    return unit(a+(b-a)*weight[...,None])


@dataclass
class Point:
    face: int
    weights: tuple
    sharp: bool = False
    incoming: tuple = ()
    outgoing: tuple = ()
    pressure: float = 1.

    def data(self):
        return [int(self.face),[float(x) for x in self.weights],bool(self.sharp),
                list(self.incoming),list(self.outgoing),float(self.pressure)]

    @classmethod
    def load(cls,data,face_count):
        if (not isinstance(data,(list,tuple)) or len(data) not in (5,6) or type(data[0]) is not int
                or not 0<=data[0]<face_count or type(data[2]) is not bool):
            raise ValueError("A path point refers to a different surface")
        i,weights,corner,a,b = data[:5]
        pressure = data[5] if len(data)>5 else 1.
        if not isinstance(pressure,(float,int)) or not 0.<=pressure<=1.:
            raise ValueError("Invalid path pressure")
        for vector,size,limit in ((weights,(3,),1.001),(a,(0,3),4.),(b,(0,3),4.)):
            if (not isinstance(vector,(tuple,list)) or len(vector) not in size or
                    not all(isinstance(v,(float,int)) and math.isfinite(v) and abs(v)<=limit for v in vector)):
                raise ValueError("Invalid point or handle")
        if abs(sum(weights)-1.)>1.e-4 or min(weights)<-.001:
            raise ValueError("Invalid surface weights")
        return cls(i,tuple(weights),corner,tuple(a),tuple(b),float(pressure))


def serialize(surface,points,style):
    if not 2<=len(points)<=MAX_KNOTS:
        raise ValueError("A path needs 2–256 points")
    return json.dumps({"version":1,"surface":surface.key,"style":style,
                       "points":[p.data() for p in points]},separators=(",",":"),allow_nan=False)


def read(surface,raw):
    if not isinstance(raw,str) or len(raw)>262144:
        raise ValueError("Unexpected path size")
    try:
        data = json.loads(raw)
    except (ValueError,RecursionError):
        raise ValueError("Cannot read saved path") from None
    if not isinstance(data,dict) or data.get("version")!=1 or not isinstance(data.get("style"),dict):
        raise ValueError("Unexpected path version")
    if data.get("surface")!=surface.key:
        raise ValueError("The material faces or UVs changed. Use the original mesh to edit this path")
    knots = data.get("points")
    if not isinstance(knots,list) or not 2<=len(knots)<=MAX_KNOTS:
        raise ValueError("Invalid control point count")
    return [Point.load(p,len(surface.co)) for p in knots],data["style"]


def controls(surface,points,closed):
    """Local tangents are independent of object placement, pose and view direction."""
    if not 2<=len(points)<=MAX_KNOTS or (closed and len(points)<3):
        raise ValueError("Use at least two points, or three for a closed path")
    p = np.stack([surface.position(k) for k in points])
    part = surface.part[points[0].face]
    if any(surface.part[k.face]!=part for k in points):
        raise ValueError("A path must stay on one connected mesh part")
    prev = np.roll(p,1,axis=0)
    nxt = np.roll(p,-1,axis=0)
    if not closed:
        prev[0] = 2.*p[0]-p[1]
        nxt[-1] = 2.*p[-1]-p[-2]
    a,b = p-prev,nxt-p
    la,lb = length(a),length(b)
    if min(la.min(),lb.min())<1.e-6:
        raise ValueError("Two path points coincide")
    # Centripetal tangents limit overshoot across unequal intervals.
    ta,tb = np.sqrt(la)[:,None],np.sqrt(lb)[:,None]
    t = (a/ta*tb+b/tb*ta)/(ta+tb)
    left = -ta*t/3.
    right = tb*t/3.
    for i,k in enumerate(points):
        if k.sharp:
            left[i],right[i] = -a[i]/3.,b[i]/3.
        if k.incoming:
            left[i] = surface.vector(k,k.incoming)
        if k.outgoing:
            right[i] = surface.vector(k,k.outgoing)
    return p,p+left,p+right


def evaluate(p,start,end,q,t):
    """Cubic Bezier segment, with one row per sample."""
    u = 1.-t
    return (u**3)*p+3.*u*t*(u*start+t*end)+(t**3)*q


@dataclass
class Curve:
    xyz: object
    normals: object
    uv: object
    pressure: object
    faces: object
    side: object
    s: object
    owners: object
    part: int
    closed: bool

    @property
    def total(self):
        return float(self.s[-1])


def build(surface,points,closed=False,step=.009):
    """Approximate a curve with short chords, projecting samples back onto the part."""
    p,left,right = controls(surface,points,closed)
    indices = np.arange(len(p) if closed else len(p)-1)
    following = (indices+1)%len(p)
    spans = length(right[indices]-p[indices])+length(left[following]-right[indices])+length(
        p[following]-left[following])
    step = max(.0005,min(.05,float(step)),float(spans.sum())/(MAX_SEGMENTS-len(points)))
    counts = np.maximum(1,np.ceil(spans/step).astype(int))
    if counts.sum()>MAX_SEGMENTS:
        raise ValueError("Reduce the number or length of the path segments")
    owner = np.repeat(indices,counts)
    j = (owner+1)%len(p)
    t = ((np.arange(len(owner))-(np.cumsum(counts)-counts)[owner])/counts[owner])[:,None]
    positions = evaluate(p[owner],right[owner],left[j],p[j],t)
    part = int(surface.part[points[0].face])
    knots = []
    for pos,i,v in zip(positions,owner,t[:,0]):
        if not v:
            knots.append(points[i])
        else:
            knots.append(surface.nearest(pos,part))
    knots.append(points[0] if closed else points[-1])
    faces = np.array([k.face for k in knots],np.int32)
    weights = np.stack([k.weights for k in knots])
    xyz = np.einsum("ijk,ij->ik",surface.co[faces],weights)
    normals = unit(np.einsum("ijk,ij->ik",surface.normals[faces],weights))
    uv = np.einsum("ijk,ij->ik",surface.uv[faces],weights)
    keep = np.flatnonzero(length(np.diff(xyz,axis=0))>1.e-7)
    if len(keep)<1:
        raise ValueError("The path is too short")
    selected = np.r_[keep,len(xyz)-1]
    xyz,normals,uv = xyz[selected],normals[selected],uv[selected]
    delta = np.diff(xyz,axis=0)
    distances = length(delta)
    if distances.max()>max(.045,step*4.):
        raise ValueError("The path crosses a gap. Add a point where the surface bends")
    tangents = unit(delta)
    direction = unit(np.vstack([tangents[0],tangents[1:]+tangents[:-1],tangents[-1]]))
    if closed:
        direction[0] = direction[-1] = unit(tangents[0]+tangents[-1])
    side = unit(np.cross(normals,direction))
    pressure = np.asarray([v.pressure for v in points])
    if not ((pressure>=0)&(pressure<=1.)).all():
        raise ValueError("Invalid path pressure")
    levels = pressure[owner]*(1.-t[:,0])+pressure[j]*t[:,0]
    levels = np.r_[levels,pressure[0 if closed else -1]][selected]
    return Curve(xyz,normals,uv,levels,faces[selected],side,np.r_[0.,np.cumsum(distances)],owner[keep],part,closed)
