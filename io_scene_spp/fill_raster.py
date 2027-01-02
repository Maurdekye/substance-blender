"""Pixel coverage for replaying a uniform fill on recorded mesh faces."""
import numpy as np

from .region_raster import batches


def pixels(uv,indices,size,limit=98304):
    """Same center test as projection.fragments, without storing the weights.

    Each batch covers at most 'limit' candidate pixels, including large or
    off-tile triangles. Keep the arithmetic order at shared and grazing edges.
    """
    if not (0<size<=32768 and 0<limit<=1048576):
        raise ValueError("Unexpected replay dimensions")
    for start in range(0,len(indices),16384):
        tri = np.asarray(uv[indices[start:start+16384]],dtype=np.float64)*size-.5
        if not np.isfinite(tri).all():
            raise ValueError("The mesh contains invalid UVs")
        low = np.ceil(tri.min(axis=1)).clip(0,size).astype(np.int32)
        high = np.floor(tri.max(axis=1)).clip(-1,size-1).astype(np.int32)
        lengths = (high-low+1).clip(0)
        counts = lengths[:,0]*lengths[:,1]
        (x0,y0),(x1,y1),(x2,y2) = tri.transpose(1,2,0)
        ax,ay,bx,by = y1-y2,x2-x1,y2-y0,x0-x2
        det = ax*by+ay*(y0-y2)
        counts[np.abs(det)<1e-10] = 0
        for f,y,x in batches(lengths,counts,limit):
            x += low[f,0]
            y += low[f,1]
            dx,dy = x-x2[f],y-y2[f]
            a = (ax[f]*dx+ay[f]*dy)/det[f]
            b = (bx[f]*dx+by[f]*dy)/det[f]
            inside = (a>=-1e-7)&(b>=-1e-7)&(1-a-b>=-1e-7)
            if inside.any():
                yield (y[inside]*size+x[inside]).astype(np.int32)


def fill(target,out,faces,color):
    """Draw one action at once. Cache repeated selections within a pixel budget."""
    if not faces:
        return 0
    size = len(out)
    flat = out.reshape(-1,4)
    indices = np.fromiter(faces,dtype=np.int32,count=len(faces))
    key = size,indices.tobytes()
    saved = target.raster_cache.get(key)
    if saved is not None:
        flat[saved] = color
        return len(saved)
    # Streaming means a large UV island does not require a second full canvas.
    # Charge for the selection and entry overhead even if it misses the tile.
    pending = []
    count = 0
    cost = len(indices)+64
    for part in pixels(target.uv,indices,size):
        flat[part] = color
        count += len(part)
        if cost+count<=target.raster_budget:
            pending.append(part)
        else:
            pending.clear()
    if cost+count<=target.raster_budget:
        target.raster_cache[key] = np.concatenate(pending) if pending else np.empty(0,np.int32)
        target.raster_budget -= cost+count
    return count
