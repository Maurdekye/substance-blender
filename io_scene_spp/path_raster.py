"""Bake a continuous strip in surface space across separate UV islands."""
import math
import numpy as np

from . import region_raster
from .path_curve import dot, length, unit


def settings(width=.03,depth=.45,feather=0.,fit="AUTO",repeat=1,aspect=1.,align="START",
             mirror=False,flip=False,offset=0.,stroke="RIBBON",spacing=.6,opacity=1.,
             pressure_width=True,pressure_flow=False):
    if (fit not in {"AUTO","COUNT","STRETCH","NATURAL","ONCE"} or
            align not in {"START","CENTER","END"} or stroke not in {"RIBBON","DABS"}):
        raise ValueError("Unknown path style")
    def bounded(n,lo,hi):
        if not isinstance(n,(int,float)) or not math.isfinite(n) or not lo-1.e-8<=n<=hi+1.e-8:
            raise ValueError("Invalid path parameter")
        return float(min(hi,max(lo,n)))
    return dict(width=bounded(width,.0001,1.),depth=bounded(depth,.01,4.),
                feather=bounded(feather,0.,.5),fit=fit,repeat=int(bounded(repeat,1,512)),
                aspect=bounded(aspect,.02,32.),align=align,mirror=bool(mirror),flip=bool(flip),
                offset=bounded(offset,-10.,10.),stroke=stroke,spacing=bounded(spacing,.02,5.),
                opacity=bounded(opacity,0.,1.),pressure_width=bool(pressure_width),
                pressure_flow=bool(pressure_flow))


def mapping(curve,style,resolution):
    h,w = resolution
    width = style["width"]
    count = style["repeat"]
    step = width*max(w,1)/max(h,1)*style["aspect"]
    fit = style["fit"]
    if fit=="STRETCH":
        step = curve.total
    elif fit=="AUTO":
        step = curve.total/max(1,round(curve.total/step))
    elif fit=="COUNT":
        step = curve.total/count
    if style["stroke"]=="DABS":
        step = width*style["spacing"]
        if curve.closed:
            step = curve.total/max(1,round(curve.total/step))
    align = {"START":0.,"CENTER":.5,"END":1.}[style["align"]]
    shift = curve.total-step
    if style["stroke"]=="DABS":
        shift = 0. if curve.closed else curve.total%step
    offset = shift*align-style["offset"]*step
    return step,offset


def sample(pixels,u,v):
    """Bilinear color or scalar. Avoid transparent color haloes."""
    if pixels.ndim==3:
        from .projection import sample as rgba
        return rgba(pixels,np.column_stack((u,v)),alpha=True).astype("f")
    h,w = pixels.shape
    ix,iy = np.clip(u*w-.5,0,w-1),np.clip(v*h-.5,0,h-1)
    x,y = ix.astype(np.int32),iy.astype(np.int32)
    fx,fy = ix-x,iy-y
    nx,ny = np.minimum(w-1,x+1),np.minimum(h-1,y+1)
    return ((1-fy)*(pixels[y,x]*(1-fx)+pixels[y,nx]*fx)+
            fy*(pixels[ny,x]*(1-fx)+pixels[ny,nx]*fx)).astype("f")


def texels(image,s,v,style,step,offset,closed,total,scale=1.):
    if style["flip"]:
        v = 1.-v
    if style["stroke"]=="DABS":
        d = style["width"]
        # Only overlapping stamps need to be sampled, independent of path length.
        first = np.ceil((s-d*.5-offset)/step)
        ink = np.zeros(s.shape,"f")
        for j in range(math.floor(d/step)+2):
            center = (first+j)*step+offset
            u = (s-center)/(d*scale)+.5
            ok = (0.<=u)&(u<=1.)
            if not closed:
                ok &= (center>=-1.e-7)&(center<=total+1.e-7)
            if not ok.any():
                continue
            value = sample(image,u[ok],v[ok])
            if image.ndim==3:
                value = value[:,3]
            ink[ok] = np.maximum(ink[ok],value)
        return ink
    raw = (s-offset)/step
    if style["fit"] in {"ONCE","STRETCH"}:
        ok = (raw>=-1.e-6)&(raw<=1.+1.e-6)
        value = sample(image,raw.clip(0.,1.),v)
        value[~ok] = 0.
        return value
    tile = np.floor(raw)
    u = raw-tile
    if style["mirror"]:
        u = np.where((tile.astype(int)&1)==1,1.-u,u)
    return sample(image,u,v)


def options(surface,curve,scale,style):
    """Map a world-space capsule to conservative per-face UV bounds."""
    radius = style["width"]*.5
    reach = math.hypot(radius,style["width"]*style["depth"])
    box = reach*1.15
    co = surface.co
    upper = curve.xyz.max(0)+box
    lower = curve.xyz.min(0)-box
    cand = np.flatnonzero((surface.part==curve.part)&
        (co.min(1)<=upper).all(1)&(co.max(1)>=lower).all(1))
    if len(cand)==0:
        return
    uv = surface.uv[cand]*scale-.5
    lo,hi = np.ceil(uv.min(1)).clip(0,scale),np.floor(uv.max(1)).clip(-1,scale-1)
    points = co[cand]
    a,b = points[:,1]-points[:,0],points[:,2]-points[:,0]
    ab = np.cross(a,b)
    dd = dot(ab,ab)
    axis_a = np.cross(b,ab)/np.maximum(dd,1.e-26)[:,None]
    axis_b = np.cross(ab,a)/np.maximum(dd,1.e-26)[:,None]
    u,v = uv[:,1]-uv[:,0],uv[:,2]-uv[:,0]
    grad = u[:,:,None]*axis_a[:,None,:]+v[:,:,None]*axis_b[:,None,:]
    det = u[:,0]*v[:,1]-u[:,1]*v[:,0]
    valid = (dd>1.e-24)&(np.abs(det)>1.e-9)&(lo<=hi).all(1)
    denom = np.where(valid,det,1.)[:,None]
    dx = (a*v[:,1,None]-b*u[:,1,None])/denom
    dy = (b*u[:,0,None]-a*v[:,0,None])/denom
    pixel = np.minimum(radius*.65,np.maximum(length(dx),length(dy)))
    margin = reach+pixel
    expand = length(grad)*margin[:,None]+.66
    aabb_lo = points.min(1)-margin[:,None]
    aabb_hi = points.max(1)+margin[:,None]
    normals = surface.face_normals[cand]
    if len(cand)*len(curve.s)>400_000_000:
        raise ValueError("Reduce mesh subdivisions or split this path")
    total = pending = 0
    groups = []
    for k,(p,q) in enumerate(zip(curve.xyz,curve.xyz[1:])):
        front = dot(normals,curve.normals[k]+curve.normals[k+1])>.04
        ids = np.flatnonzero(valid & front &
            (aabb_lo<=np.maximum(p,q)).all(1)&(aabb_hi>=np.minimum(p,q)).all(1))
        if not len(ids):
            continue
        base = uv[ids,0]
        start = base+np.einsum("ijk,ik->ij",grad[ids],p-points[ids,0])
        end = base+np.einsum("ijk,ik->ij",grad[ids],q-points[ids,0])
        mi = np.maximum(lo[ids],np.ceil(np.minimum(start,end)-expand[ids]))
        ma = np.minimum(hi[ids],np.floor(np.maximum(start,end)+expand[ids]))
        ok = (ma>=mi).all(1)
        if not ok.any():
            continue
        count = int(ok.sum())
        total += count
        pending += count
        if total>3_000_000:
            raise ValueError("This path overlaps too many faces. Reduce its width or depth")
        groups.append((ids[ok],np.full(count,k,np.int32),mi[ok].astype(np.int32),
                       (ma[ok]-mi[ok]+1).astype(np.int32)))
        if pending>=32768:
            yield (tuple(np.concatenate(a) for a in zip(*groups)),cand,uv,dx,dy)
            groups.clear()
            pending = 0
    if groups:
        yield (tuple(np.concatenate(a) for a in zip(*groups)),cand,uv,dx,dy)


def quality(surface,curve,scale,style):
    """On sparse UVs, sample several subpixels before reducing coverage."""
    tris = surface.co[curve.faces]
    uv = surface.uv[curve.faces]*scale
    a,b = tris[:,1]-tris[:,0],tris[:,2]-tris[:,0]
    u,v = uv[:,1]-uv[:,0],uv[:,2]-uv[:,0]
    det = u[:,0]*v[:,1]-u[:,1]*v[:,0]
    denom = np.where(np.abs(det)>1.e-10,det,1.)[:,None]
    dx = (a*v[:,1,None]-b*u[:,1,None])/denom
    dy = (b*u[:,0,None]-a*v[:,0,None])/denom
    px = np.hypot(dot(dx,curve.side),dot(dy,curve.side))
    width = style["width"]*(curve.pressure if style["pressure_width"] else 1.)
    pixels = width/np.maximum(px,1.e-12)
    low = np.percentile(pixels,15)
    return 8 if low<.8 else 4 if low<2.5 else 2 if low<6. else 1


def layout(surface,curve,scale,style,factor):
    """Restrict supersampling to covered regions and bound memory on scattered islands."""
    while factor>1:
        groups = []
        low,high = scale*factor,np.zeros(2,np.int64)
        tested = 0
        for group in options(surface,curve,scale*factor,style):
            _,_,start,dims = group[0]
            low = np.minimum(low,start.min(axis=0))
            high = np.maximum(high,(start+dims).max(axis=0))
            tested += int(np.prod(dims,axis=1,dtype=np.int64).sum())
            if tested>4*1024**2:
                break
            groups.append(group)
        origin = low.astype(np.int64)//factor
        size = (high+factor-1)//factor-origin
        if groups and tested<=4*1024**2 and 0<np.prod(size)*factor**2<=4*1024**2:
            return factor,tuple(origin),tuple(size*factor),groups
        factor //= 2
    return 1,(0,0),tuple(scale.astype(np.int64)),options(surface,curve,scale,style)


def resolve(values,origin,size,n):
    """Do not darken thin colored stamp edges when averaging with transparent pixels."""
    y,x = values.shape[0]//n,values.shape[1]//n
    extras = values.shape[2:]
    if extras:
        values[:,:,:3] *= values[:,:,3:]
    crop = values.reshape(y,n,x,n,*extras).mean(axis=(1,3))
    if extras:
        crop[:,:,:3] /= np.maximum(1.e-8,crop[:,:,3:])
    full = np.zeros((size[1],size[0],*extras),"f")
    xx,yy = origin
    full[yy:yy+y,xx:xx+x] = crop
    return full


def rasterize(surface,curve,size,style,image=None,smooth=False):
    """Project the nearest visible span. Width and depth travel in object-relative units."""
    width,height = (size,size) if isinstance(size,int) else size
    if not 1<=min(width,height)<=max(width,height)<=4096:
        raise ValueError("Use a path image up to 4096 px per side")
    if image is not None:
        image = np.asarray(image,np.float32)
        if (image.ndim not in (2,3) or image.ndim==3 and image.shape[2]!=4 or
                not 0<min(image.shape[:2])<=max(image.shape[:2])<=4096 or not np.isfinite(image).all()):
            raise ValueError("Choose a readable path image up to 4096 px per side")
    colored = image is not None and image.ndim==3 and style["stroke"]=="RIBBON"
    scale = np.array((width,height),np.float64)
    samples = quality(surface,curve,scale,style) if smooth else 1
    samples,origin,(w,h),groups = layout(surface,curve,scale,style,samples)
    result = np.zeros((h,w,4) if colored else (h,w),"f")
    nearest = np.full((h,w),np.inf,"f")
    radius = style["width"]*.5
    depth = style["width"]*style["depth"]
    step,offset = mapping(curve,style,image.shape[:2] if image is not None else (1,1))
    direction = np.diff(curve.xyz,axis=0)
    lengths = np.diff(curve.s)
    tangent = direction/lengths[:,None]
    tested = 0
    for group,cand,uv,dx,dy in groups:
        faces,segs,low,dims = group
        counts = np.prod(dims,axis=1,dtype=np.int64)
        tested += int(counts.sum())
        if tested>256*1024**2:
            raise ValueError("Too many overlapping pixels. Reduce the path depth, width or image size")
        x0,y0 = uv[:,0].T
        x1,y1 = uv[:,1].T
        x2,y2 = uv[:,2].T
        ax,ay,bx,by = y1-y2,x2-x1,y2-y0,x0-x2
        det = ax*by-ay*bx
        for idx,y,x in region_raster.batches(dims,counts,98304):
            x += low[idx,0]
            y += low[idx,1]
            f = faces[idx]
            a = (ax[f]*(x-x2[f])+ay[f]*(y-y2[f]))/det[f]
            b = (bx[f]*(x-x2[f])+by[f]*(y-y2[f]))/det[f]
            valid = (a>=-1.e-6)&(b>=-1.e-6)&(a+b<=1.000001)
            if not valid.any():
                continue
            x,y,f,k = x[valid],y[valid],f[valid],segs[idx[valid]]
            if samples>1:
                x -= origin[0]*samples
                y -= origin[1]*samples
            weights = np.column_stack((a[valid],b[valid],1-a[valid]-b[valid]))
            pos = np.einsum("ijk,ij->ik",surface.co[cand[f]],weights)
            delta = pos-curve.xyz[k]
            along = dot(delta,tangent[k])
            t = (along/lengths[k]).clip(0.,1.)
            off = delta-direction[k]*t[:,None]
            n = unit(curve.normals[k]*(1.-t[:,None])+curve.normals[k+1]*t[:,None])
            z = dot(n,off)
            score = dot(off,off)
            edge = np.sqrt(np.maximum(0.,score-z*z))
            # Project each UV texel along and across the stroke separately.
            # A nonuniform object scale must not alter a perpendicular edge.
            side = unit(np.cross(n,tangent[k]))
            cross_px = np.hypot(dot(dx[f],side),dot(dy[f],side)).clip(1.e-10,radius*.65)
            antialias = np.hypot(dot(dx[f],tangent[k]),dot(dy[f],tangent[k])).clip(1.e-10,radius*.65)
            force = curve.pressure[k]*(1.-t)+curve.pressure[k+1]*t
            width_factor = np.maximum(.0001,force) if style["pressure_width"] else 1.
            soft = np.maximum(cross_px,style["feather"]*style["width"]*width_factor)
            amount = np.clip((radius*width_factor-edge)/soft+.5,0.,1.)
            if style["pressure_width"]:
                amount *= np.minimum(1.,2.*radius*force/cross_px)
            if style["pressure_flow"]:
                amount *= force
            # Keep a zero-alpha end cap as the nearest span. Otherwise the next
            # segment bleeds around it when the brush is longer than a chord.
            inside = amount>0.
            if not curve.closed and style["stroke"]!="DABS":
                amount *= np.where(k==0,np.clip(along/antialias+.5,0.,1.),1.)
                amount *= np.where(k==len(lengths)-1,np.clip((lengths[k]-along)/antialias+.5,0.,1.),1.)
            score = score.astype("f")
            valid = (np.abs(z)<=depth)&inside&(score<nearest[y,x])
            if not valid.any():
                continue
            chosen = np.flatnonzero(valid)
            np.minimum.at(nearest,(y[chosen],x[chosen]),score[chosen])
            chosen = chosen[score[chosen]==nearest[y[chosen],x[chosen]]]
            x,y,k = x[chosen],y[chosen],k[chosen]
            weight = amount[chosen].astype("f")*style["opacity"]
            if image is None:
                result[y,x] = weight
                continue
            signed = dot(off[chosen],side[chosen])
            if style["stroke"]!="DABS":
                # Around a chord end two spans can be equally close. Use the
                # surface distance on either, keeping the transverse ink continuous.
                signed = np.copysign(edge[chosen],signed)
            scale_width = width_factor[chosen] if style["pressure_width"] else width_factor
            v = np.clip(.5+signed/(style["width"]*scale_width),0.,1.)
            along = along[chosen]
            s = curve.s[k]+np.clip(along,0.,lengths[k])
            if not curve.closed and style["stroke"]=="DABS":
                s = np.where((k==0)&(along<0.),along,s)
                s = np.where((k==len(lengths)-1)&(along>lengths[k]),curve.s[k]+along,s)
            pixels = texels(image,s,v,style,step,offset,curve.closed,curve.total,scale_width)
            if colored:
                pixels[:,3] *= weight
                result[y,x] = pixels
            else:
                result[y,x] = pixels*weight
    if not np.isfinite(nearest).any():
        raise ValueError("No path pixels hit the active UV tile. Check UVs, width and projection depth")
    if samples>1:
        result = resolve(result,origin,(width,height),samples)
    return np.clip(result,0.,1.,out=result)
