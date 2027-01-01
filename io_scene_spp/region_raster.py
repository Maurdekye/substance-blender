"""Rasterize first-tile UV coverage in bounded batches of pixel candidates."""
import numpy as np


def batches(lengths,counts,limit):
    """Flatten triangle rectangles in face order without materializing the full mesh."""
    which = np.flatnonzero(counts)
    if not len(which):
        return
    sizes = counts[which]
    ends = np.cumsum(sizes,dtype=np.int64)
    starts = ends-sizes
    for left in range(0,int(ends[-1]),limit):
        right = min(int(ends[-1]),left+limit)
        i = ends.searchsorted(left,side="right")
        j = ends.searchsorted(right,side="left")+1
        reps = np.minimum(ends[i:j],right)-np.maximum(starts[i:j],left)
        ids = np.repeat(which[i:j],reps)
        local = np.arange(left,right)-np.repeat(starts[i:j],reps)
        y,x = np.divmod(local,lengths[ids,0])
        yield ids,y,x


def masks(uv,width,height=None,antialias=False,limit=196608):
    """Return one value per pixel. Subpixel samples are unioned across faces."""
    height = width if height is None else height
    if not (1 <= width <= 4096 and 1 <= height <= 4096) or limit < 1:
        raise ValueError("Use a paint image up to 4096 px per side")
    out = np.zeros((height,width),np.uint8)
    uv = np.asarray(uv,dtype=np.float64).reshape(-1,3,2)
    if not np.isfinite(uv).all():
        raise ValueError("The mesh has invalid UVs")
    offsets = ((.25,.25),(.75,.25),(.25,.75),(.75,.75)) if antialias else ((.5,.5),)
    size = np.array([width,height])
    for start in range(0,len(uv),65536):
        tri = uv[start:start+65536]*size
        a = tri[:,0]
        b,c = tri[:,1]-a,tri[:,2]-a
        det = b[:,0]*c[:,1]-b[:,1]*c[:,0]
        low = np.ceil(tri.min(axis=1)-(1-offsets[0][0])).clip(0,size).astype(np.int32)
        high = np.floor(tri.max(axis=1)-offsets[0][0]).clip(-1,size-1).astype(np.int32)
        lengths = (high-low+1).clip(0)
        counts = lengths[:,0]*lengths[:,1]
        counts[np.abs(det)<1e-10] = 0
        for ids,y,x in batches(lengths,counts,limit):
            x += low[ids,0]
            y += low[ids,1]
            px,py = x-a[ids,0],y-a[ids,1]
            sign = np.sign(det[ids])
            area = np.abs(det[ids])
            eps = area*1e-7
            u0 = (px*c[ids,1]-py*c[ids,0])*sign
            v0 = (py*b[ids,0]-px*b[ids,1])*sign
            code = np.zeros(len(x),np.uint8)
            for k,(dx,dy) in enumerate(offsets):
                u = u0+(dx*c[ids,1]-dy*c[ids,0])*sign
                v = v0+(dy*b[ids,0]-dx*b[ids,1])*sign
                inside = (u>=-eps)&(v>=-eps)&(u+v<=area+eps)
                code[inside] |= 1<<k
            if antialias:
                np.bitwise_or.at(out,(y,x),code)
            else:
                out[y[inside],x[inside]] = 1
    if antialias:
        return np.array([int(i).bit_count()*.25 for i in range(16)],np.float32)[out]
    return out.astype(np.float32)


def positions(uv,values,size,*,outside=0):
    """Interpolate a scalar on many small triangles without a Python call per face.

    Match projection.fragments at shared edges. The final face wins on overlapping UVs.
    Large triangles stay on the strip rasterizer to avoid expanding repeated indices.
    """
    from .projection import fragments
    uv = np.asarray(uv)
    if not 1<=size<=4096 or not np.isfinite(uv).all():
        raise ValueError("Choose a valid UV map and a size up to 4096 px")
    out = np.full((size,size),outside,np.float32)
    tri = uv*size-.5
    low = np.ceil(tri.min(axis=1)).clip(0,size).astype(np.int32)
    high = np.floor(tri.max(axis=1)).clip(-1,size-1).astype(np.int32)
    lengths = np.maximum(high-low+1,0)
    counts = lengths[:,0]*lengths[:,1]
    x0,y0 = tri[:,0].T
    x1,y1 = tri[:,1].T
    x2,y2 = tri[:,2].T
    ax,ay,bx,by = y1-y2,x2-x1,y2-y0,x0-x2
    det = ax*by-ay*bx
    counts[np.abs(det)<1e-10] = 0
    # For a low-poly model, uniform one-face strips use less memory.
    if len(uv)<384 or counts.sum()>len(uv)*512:
        for face in np.flatnonzero(counts):
            for y,x,w in fragments(uv[face],size):
                out[y,x] = w@values[face]
        return out
    for ids,y,x in batches(lengths,counts,131072):
        x += low[ids,0]
        y += low[ids,1]
        dx,dy = x-x2[ids],y-y2[ids]
        a = (ax[ids]*dx+ay[ids]*dy)/det[ids]
        b = (bx[ids]*dx+by[ids]*dy)/det[ids]
        c = 1-a-b
        hit = (a>=-1e-7)&(b>=-1e-7)&(c>=-1e-7)
        i = ids[hit]
        out[y[hit],x[hit]] = a[hit]*values[i,0]+b[hit]*values[i,1]+c[hit]*values[i,2]
    return out
