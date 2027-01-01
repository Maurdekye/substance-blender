"""Rasterize local surface trails through the active UVs with seam coverage."""
from dataclasses import dataclass
import numpy as np

from . import region_raster
from .path_curve import dot, length

MAX_PAIRS = 524288
MAX_RECTS = 96*1024*1024


def size_of(size):
    dims = np.array([size,size] if isinstance(size,int) else size,dtype=np.int32)
    if dims.shape!=(2,) or np.any(dims<1) or np.any(dims>4096):
        raise ValueError("Use a paint target up to 4096 pixels per side")
    return dims


@dataclass
class Patches:
    low: np.ndarray
    dims: np.ndarray
    a: np.ndarray
    b: np.ndarray
    base: np.ndarray
    dx: np.ndarray
    dy: np.ndarray
    r: np.ndarray
    gain: np.ndarray
    origin: np.ndarray
    planes: np.ndarray
    width: np.ndarray

    def __len__(self):
        return len(self.low)


def pairs(domain,marks,scale):
    """A bounding sphere around each short trace gives a conservative face set."""
    center = (marks.start+marks.end)*.5
    margin = np.minimum(.008,1.1/min(scale))
    radius = length(marks.end-marks.start)*.5+marks.radii.max(1)+margin
    tree = domain.all_faces()
    which,face = [],[]
    count = 0
    for i,(co,r) in enumerate(zip(center,radius)):
        rows = tree.find_nearest_range(co,r)
        if not rows:
            continue
        count += len(rows)
        if count>MAX_PAIRS:
            raise ValueError("Reduce particle size, density or viewport subdivisions")
        which.extend([i]*len(rows))
        face.extend(hit[2] for hit in rows)
        if len(face)>=16384:
            yield np.array(which,np.int32),np.array(face,np.int32)
            which,face = [],[]
    if face:
        yield np.array(which,np.int32),np.array(face,np.int32)


def patches(domain,marks,scale):
    """Map the world radius to UV rectangles and reject unrelated or back-facing faces."""
    mesh = domain.mesh
    count = 0
    for i,f in pairs(domain,marks,scale):
        use = ((mesh.part[f]==marks.part[i]) &
               (dot(mesh.face_normals[f],marks.normal[i])>.035))
        if not use.any():
            continue
        i,f = i[use],f[use]
        co = mesh.co[f]
        uv = mesh.uv[f]*scale
        a,b = co[:,1]-co[:,0],co[:,2]-co[:,0]
        cross = np.cross(a,b)
        dd = dot(cross,cross)
        u,v = uv[:,1]-uv[:,0],uv[:,2]-uv[:,0]
        det = u[:,0]*v[:,1]-u[:,1]*v[:,0]
        use = (dd>1.e-24)&(np.abs(det)>1.e-9)
        if not use.any():
            continue
        denom = np.where(use,dd,1.)[:,None]
        grad_a,grad_b = np.cross(b,cross)/denom,np.cross(cross,a)/denom
        axes = u[:,:,None]*grad_a[:,None,:]+v[:,:,None]*grad_b[:,None,:]
        denom = np.where(use,det,1.)[:,None]
        h = np.stack((v[:,1],-v[:,0]),axis=1)/denom
        k = np.stack((-u[:,1],u[:,0]),axis=1)/denom
        dx,dy = (a*h[:,j,None]+b*k[:,j,None] for j in (0,1))
        width = np.maximum(1.e-9,np.sqrt(length(np.cross(dx,dy))))
        r = marks.radii[i]
        start,end = marks.start[i],marks.end[i]
        origin = uv[:,0]
        p = origin+np.einsum("ijk,ik->ij",axes,start-co[:,0])
        q = origin+np.einsum("ijk,ik->ij",axes,end-co[:,0])
        pad = length(axes)*(r.max(1)+width*.55)[:,None]
        lo = np.maximum(uv.min(1),np.minimum(p,q)-pad)
        hi = np.minimum(uv.max(1),np.maximum(p,q)+pad)
        low = np.ceil(lo-.50001).clip(0,scale).astype(np.int32)
        high = np.floor(hi-.49999).clip(-1,scale-1).astype(np.int32)
        dims = high-low+1
        use &= (dims>0).all(1)
        if not use.any():
            continue
        count += int(dims[use].prod(1,dtype=np.int64).sum())
        if count>MAX_RECTS:
            raise ValueError("Too many overlapping marks. Lower particle size or density")
        yield Patches(low[use],dims[use],start[use],end[use],co[use,0],
                      dx[use],dy[use],r[use],marks.alpha[i[use]],origin[use],
                      np.concatenate((h[use],k[use]),axis=1),width[use])


def cpu(domain,marks,size,softness):
    scale = size_of(size)
    out = np.zeros(tuple(scale[::-1]),np.float32)
    for p in patches(domain,marks,scale):
        counts = p.dims.prod(1,dtype=np.int64)
        for i,y,x in region_raster.batches(p.dims,counts,131072):
            x,y = x+p.low[i,0],y+p.low[i,1]
            sx,sy = x+.5-p.origin[i,0],y+.5-p.origin[i,1]
            s = sx*p.planes[i,0]+sy*p.planes[i,1]
            t = sx*p.planes[i,2]+sy*p.planes[i,3]
            use = (s>=-1.e-6)&(t>=-1.e-6)&(s+t<=1.000001)
            if not use.any():
                continue
            i = i[use]
            local = p.base[i]-p.a[i]+sx[use,None]*p.dx[i]+sy[use,None]*p.dy[i]
            delta = p.b[i]-p.a[i]
            along = np.clip(dot(local,delta)/np.maximum(1.e-18,dot(delta,delta)),0.,1.)
            d = length(local-along[:,None]*delta)
            r = p.r[i,0]+along*(p.r[i,1]-p.r[i,0])
            gain = p.gain[i,0]+along*(p.gain[i,1]-p.gain[i,0])
            pixel = p.width[i]
            h = np.clip(.5+(r*(1.-.36*softness)-d)/np.maximum(pixel,.72*softness*r),0.,1.)
            h = h*h*(3.-2.*h)
            h *= np.minimum(1.,2.*r/pixel)*gain
            np.maximum.at(out,(y[use],x[use]),h.astype(np.float32))
    return out


def coverage(domain,marks,size,softness,accelerate=True):
    if accelerate:
        import bpy
        from . import particle_gpu
        if not bpy.app.background and bpy.context.window:
            try:
                return particle_gpu.bake(domain,marks,size,softness)
            except (AttributeError,ValueError,RuntimeError,MemoryError,ImportError,TypeError) as exc:
                print("Painter particle CPU fallback:",exc)
    guide = cpu(domain,marks,size,softness)
    if not guide.any():
        raise ValueError("These particles miss the first UV tile. Increase Size or resolution")
    return guide
