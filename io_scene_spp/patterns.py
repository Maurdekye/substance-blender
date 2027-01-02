"""Local mask generators and grayscale filters. These are Blender-side approximations."""
import numpy as np

from . import region_raster


def levels(a,balance=.5,contrast=0):
    return np.clip((a-.5+balance-.5)/max(1-contrast,.001)+.5,0,1)


def box(a,r):
    if not r:
        return a
    r=min(int(r),len(a))
    for _ in range(2):
        padded=np.pad(a,((0,0),(r+1,r)),mode='edge')
        s=padded.cumsum(1,dtype=np.float64)
        a=((s[:,r*2+1:]-s[:,:-r*2-1])/(2*r+1)).astype(np.float32).T
    return a.copy()


def blur(a,r):
    # Fractional radius on the smallest maps, three separable passes.
    if r<=0:
        return a
    if r<1:
        return a+(box(a,1)-a)*r
    for _ in range(3):
        a=box(a,max(1,round(r*.6)))
    return a


def spread(a,r,grow):
    """Separable min/max filter, logarithmic in the requested radius."""
    op=np.maximum if grow else np.minimum
    for _ in range(2):
        done=0
        while done<r:
            d=min(2*done+1,r-done)
            b=np.pad(a,((0,0),(d,d)),mode="edge")
            a=op(op(b[:,:-2*d],b[:,2*d:]),a)
            done+=d
        a=a.T
    return a.copy()


def filtered(a,kind,radius=2,balance=.5,contrast=0):
    r=max(1,round(radius))
    if kind=="BLUR":
        return blur(a,radius)
    if kind=="GROW":
        return spread(a,r,True)
    if kind=="SHRINK":
        return spread(a,r,False)
    if kind=="OUTLINE":
        return spread(a,r,True)-spread(a,r,False)
    if kind=="HIGHPASS":
        return np.clip(.5+a-blur(a,radius),0,1)
    if kind=="LEVELS":
        return levels(a,balance,contrast)
    if kind=="INVERT":
        return 1-a
    raise ValueError("Unknown mask filter")


def noise(x,y,seed):
    """Continuous seeded value noise with four octaves."""
    out=np.zeros(np.broadcast_shapes(x.shape,y.shape),np.float32)
    grid=np.random.default_rng(seed & 0xffffffff).random((257,257),dtype=np.float32)
    # Negative cells wrap through 255. Their far edge must be the same as
    # the near edge of cell zero or a translated pattern gets a visible cross.
    grid[-1,:] = grid[0,:]
    grid[:,-1] = grid[:,0]
    for weight in (8/15,4/15,2/15,1/15):
        i,j=np.floor(x),np.floor(y)
        dx,dy=x-i,y-j
        dx*=dx*(3-2*dx)
        dy*=dy*(3-2*dy)
        a,b=i.astype(np.int32)%256,j.astype(np.int32)%256
        top=grid[b,a]*(1-dx)+grid[b,a+1]*dx
        bottom=grid[b+1,a]*(1-dx)+grid[b+1,a+1]*dx
        out+=weight*(top+(bottom-top)*dy)
        x,y=x*2,y*2
    return out


def boundary(uv):
    """One representative per UV edge with triangles on just one side.

    Two mirrored copies of an island can have identical UVs. Edge multiplicity
    alone would remove the outer seam along with the interior diagonals.
    """
    rounded = np.round(uv.reshape(-1,2),6)
    if not np.isfinite(rounded).all():
        raise ValueError("The mesh has invalid UVs")
    _,indices = np.unique(rounded,axis=0,return_inverse=True)
    ids = indices.reshape(-1,3)
    prev = np.roll(ids,1,axis=1)
    lo = np.minimum(ids,prev)
    hi = np.maximum(ids,prev)
    a,b = uv[:,1]-uv[:,0],uv[:,2]-uv[:,0]
    orient = a[:,0]*b[:,1]-a[:,1]*b[:,0]
    valid = np.flatnonzero((lo!=hi)&(np.abs(orient[:,None])>1e-15))
    keys = (lo.astype(np.uint64)<<32)|hi.astype(np.uint64)
    _,which,group,counts = np.unique(keys.ravel()[valid],return_index=True,
                                     return_inverse=True,return_counts=True)
    side = ((ids<prev)^(orient[:,None]<0)).ravel()[valid]
    left = np.bincount(group.reshape(-1)[side],minlength=len(counts))
    return valid[which[(left==0)|(left==counts)]]


def edge_pixels(out,uv):
    """Evenly sample line segments without allocating a mesh-sized image for each edge."""
    size = len(out)
    which = boundary(uv)
    a = uv[which//3,which%3]
    b = uv[which//3,(which%3-1)%3]
    lengths = np.linalg.norm(a-b,axis=1)
    counts = np.clip(1+lengths*size*2,2,3*size).astype(np.int32)
    # Repeat rows from ordered runs of samples along the segments.
    spans = np.stack((counts,np.ones_like(counts)),axis=1)
    steps = (b-a)/(counts[:,None]-1).astype(a.dtype)
    for ids,_,idx in region_raster.batches(spans,counts,131072):
        xy = a[ids]+steps[ids]*idx[:,None].astype(a.dtype)
        end = idx==counts[ids]-1
        xy[end] = b[ids[end]]
        pixels = np.floor(xy*size)
        pixels = pixels[((pixels>=0)&(pixels<=size)).all(1)].clip(0,size-1).astype(np.int32)
        out[pixels[:,1],pixels[:,0]] = 0


def mesh_maps(target,size,axis):
    """Rasterized position or distance to topological UV borders."""
    if not hasattr(target,"map_cache"):
        target.map_cache={}
    key=(size,axis)
    if key in target.map_cache:
        return target.map_cache[key]
    if axis=="BORDER":
        out=np.empty((size,size),np.float32)
        out.fill(size*2)
        edge_pixels(out,target.uv)
        # Chamfer distance, with both orthogonal and diagonal neighbors.
        x=np.arange(size,dtype=np.float32)
        for _ in range(2):
            for i,row in enumerate(out):
                if i:
                    prev=out[i-1]
                    np.minimum(row,prev+1,out=row)
                    np.minimum(row[1:],prev[:-1]+1.414214,out=row[1:])
                    np.minimum(row[:-1],prev[1:]+1.414214,out=row[:-1])
                np.minimum(row,np.minimum.accumulate(row-x)+x,out=row)
                np.minimum(row,np.minimum.accumulate((row+x)[::-1])[::-1]-x,out=row)
            out=out[::-1]
        out/=size
    elif axis=="TILE_HEIGHT":
        from . import padding
        # Distinct body parts can reuse exactly the same UVs at different heights.
        # Normalize the remaining painted range after resolving those overlaps.
        out=region_raster.positions(target.uv,target.co[:,:,1],size,outside=np.nan)
        visible=np.isfinite(out)
        if not visible.any():
            raise ValueError("No visible UV pixels in the first tile")
        low,high=np.nanmin(out),np.nanmax(out)
        if high-low<1e-7:
            # Flat UV sheets have no object-space height.
            out[:]=((np.arange(size,dtype=np.float32)+.5)/size)[:,None]
        else:
            out-=low
            out/=high-low
            out[~visible]=0
            padding.apply(out,padding.border(visible,min(8,max(2,size//128))))
    else:
        p=target.co[:,:,{"X":0,"Y":1,"Z":2}[axis]]
        p=(p-p.min())/max(np.ptp(p),1e-8)
        out=region_raster.positions(target.uv,p,size)
    if len(target.map_cache)<4:
        target.map_cache[key]=out
    return out


def pattern(kind,size,target=None,scale=(1,1),angle=0,offset=(0,0),width=.5,seed=0,thread=.6,
            center=.5,out_low=0.,out_high=1.):
    from . import smart_fields
    if kind in smart_fields.MESH:
        return smart_fields.mesh_pattern(dict(kind=kind,radius=3),size,target)
    if kind in smart_fields.NOISE:
        return smart_fields.texture(dict(kind=kind,scale=scale[0],scale_y=scale[1],
                                    angle=angle,offset_x=offset[0],offset_y=offset[1],
                                    seed=seed,width=width),size)
    if kind=="STITCH":
        distance=mesh_maps(target,size,"BORDER")
        # Place dashes along the dominant boundary tangent.
        dy,dx=np.gradient(distance)
        u=(np.arange(size,dtype=np.float32)+.5)/size
        along=np.where(abs(dx)>abs(dy),u[:,None],u)
        line=np.clip((width*(.28/.6)*thread-abs(width-distance))*size+.65,0,1)
        return line*((along*scale[0])%1<.72)
    if kind=="WEAR":
        distance=mesh_maps(target,size,"BORDER")
        grain=pattern("NOISE",size,scale=(65,65),seed=seed)
        return np.clip(1-distance/max(.001,width)+grain-.5,0,1)*grain
    if kind=="BORDER":
        distance=mesh_maps(target,size,"BORDER")
        return np.clip((width-distance)*size+.5,0,1)
    if kind in ("X","Y","Z","TILE_HEIGHT"):
        return mesh_maps(target,size,kind).copy()
    if kind in ("WHITE","CONCRETE"):
        # Average a subpixel grain field before reducing to the working size.
        # This keeps the assigned height offset even at very small amplitudes.
        noise_tile=np.random.default_rng(int(seed)&0xffffffff).random((256,256),dtype=np.float32)
        footprint=max(1.,max(abs(s) for s in scale)*256./size)
    a=np.empty((size,size),np.float32)
    u=(np.arange(size,dtype=np.float32)+.5)/size-.5-offset[0]
    c,s=float(np.cos(angle)),float(np.sin(angle))
    for start in range(0,size,128):
        v=(np.arange(start,min(size,start+128),dtype=np.float32)[:,None]+.5)/size-.5-offset[1]
        x=(u*c+v*s)*scale[0]+.5
        y=(v*c-u*s)*scale[1]+.5
        fx,fy=x%1-.5,y%1-.5
        if kind=="CHECKER":
            value=((fx>0)^(fy>0)).astype(np.float32)
        elif kind=="DOTS":
            value=(fx*fx+fy*fy<.25*width*width)
        elif kind=="STRIPES":
            value=abs(fx)<width*.5
        elif kind=="TILES":
            value=(np.maximum(abs(fx),abs(fy))<width*.5)
        elif kind=="STAR":
            r=np.hypot(fx,fy)
            theta=(np.arctan2(fx,fy)+np.pi/5)%(2*np.pi/5)-np.pi/5
            value=r*(np.cos(theta)+3.07768*np.sin(abs(theta)))<width*.5
        elif kind=="GRADIENT":
            value=x%1
        elif kind=="RADIAL":
            value=np.maximum(0,1-2*np.hypot(fx,fy))
        elif kind=="NOISE":
            value=noise(x,y,seed)
        elif kind in ("WHITE","CONCRETE"):
            ix,iy=((t%1*256).astype(np.int32)%256 for t in (x,y))
            grain=(noise_tile[iy,ix]-.5)/footprint
            if kind=="CONCRETE":
                grain=.14*grain+.26*(noise(x*36,y*36,seed)-.5)+.1*(noise(x*8,y*8,seed)-.5)
            raw=np.clip(center+grain*width,0.,1.)
            value=out_low+(out_high-out_low)*raw
        elif kind=="FOLDS":
            value=np.exp(-abs(noise(x,y,seed)-.5)*20)
        elif kind=="WEAVE":
            value=.5+.25*np.sin(x*2*np.pi)*np.sign(fy)+.25*np.sin(y*2*np.pi)*np.sign(fx)
        else:
            raise ValueError("Unknown mask pattern")
        a[start:start+len(v)]=value
    return a


def mask_pixels(a):
    image=np.ones((*a.shape,4),np.float32)
    image[:,:,:3]=a[:,:,None]
    return image
