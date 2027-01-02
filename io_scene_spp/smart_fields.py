"""Reusable mesh inputs and deterministic texture fields for mask presets."""

import numpy as np


INPUTS = (("CONVEX","Raised edges"),("CAVITY","Recesses"),("BENDS","All edges"),
          ("AO","Ambient occlusion"),("THICKNESS","Thickness"),
          ("FACING_X","Normals • right"),("FACING_Y","Normals • up"),("FACING_Z","Normals • front"))
TEXTURES = (("GRUNGE","Grunge"),("SCRATCHES","Fine scratches"),
            ("SPOTS","Spots"),("DRIPS","Drips"),("SCUFFS","Scuffed paint"),
            ("FIBERS","Fine fibers"),("MOTTLE","Mottling"))
MESH = frozenset(k for k,_ in INPUTS)
NOISE = frozenset(k for k,_ in TEXTURES)
CURVES = {"CONVEX","CAVITY","BENDS"}
WRAP = NOISE | {"NOISE","WEAVE","FOLDS"}


def field(target,size,usage,component=0):
    """Prefer an assigned mesh map. Cache the substitute for this operation only."""
    from . import mesh_maps
    if not target:
        raise ValueError("This pattern needs a UV mesh")
    if not hasattr(target,"smart_maps"):
        target.smart_maps = {}
    cache = target.smart_maps
    key = (usage,component,size)
    if key not in cache:
        mat = getattr(target,"mat",None)
        if not mat and hasattr(target,"mesh") and target.slot<len(target.mesh.materials):
            mat = target.mesh.materials[target.slot]
        image = getattr(target,"smart_sources",{}).get(usage)
        if not image:
            image = next((m.image for m in reversed(getattr(mat,"spp_mesh_maps",()))
                          if m.usage==usage and m.image),None)
        if image:
            values = mesh_maps.resized(image,size)[:,:,component].copy()
        elif hasattr(target,"dist"):
            values = patch(target,size,usage,component)
        else:
            values = estimate(target,size,usage,component)
        values = np.clip(values,0.,1.).astype(np.float32,copy=False)
        while cache and (sum(a.size for a in cache.values())+values.size)>24_000_000:
            cache.pop(next(iter(cache)))
        cache[key] = values
    return cache[key]


def patch(target,size,usage,component):
    """An analytic rounded panel and a recessed seam for the shelf swatch."""
    from . import patterns
    d = target.dist
    top = patterns.mesh_maps(target,size,"Y")
    x = patterns.mesh_maps(target,size,"X")
    line = top-.18-.4*x
    seam = np.exp(-np.square(line/.035))
    if usage==1:
        return 1.-.7*seam-.18*np.maximum(0.,1.-np.abs(d)/.1)
    if usage==2:
        return .5+.45*np.exp(-np.square((d-.02)/.04))-.42*seam
    if usage==3:
        return (x,top,np.clip(.6+3*d-.22*seam,0,1))[component]
    if usage==4:
        return (x,top,.64-.09*seam+np.minimum(.07,d))[component]
    return np.clip(d*3.8,0,1)*(1.-.25*seam)


def estimate(target,size,usage,component):
    """Derive convexity and direction on the mesh. Bound automatic ray sampling."""
    from . import mesh_bake, padding, patterns, region_raster
    if usage in {1,5}:
        # Use the existing offline baker on a small mesh-map grid and retain
        # the result across changes of preview size and mask parameters.
        if hasattr(target,"mesh"):
            if not hasattr(target,"smart_rays"):
                target.smart_rays = {}
            if usage not in target.smart_rays:
                n = min(160,max(96,size))
                maps = mesh_bake.bake(target.mesh,target.slot,n,{usage},samples=6)
                tex = maps[usage]
                v = tex[:,:,0].copy()
                valid = tex[:,:,3]>.5
                padding.apply(v,padding.border(valid,5))
                if usage==1:
                    v[~valid & (v==0.)] = 1.
                    v = patterns.blur(v,.7)
                target.smart_rays[usage] = v
            from .mask_presets import resize
            return resize(target.smart_rays[usage][:,:,None],size)[:,:,0]
        return np.full((size,size),float(usage==1),np.float32)
    if not hasattr(target,"smart_normals"):
        if hasattr(target,"mesh"):
            co,indices,active,uv,normals = mesh_bake.coordinates(target.mesh,target.slot)
            normals = normals[:,:,(0,2,1)]
            normals[:,:,2] *= -1
        else:
            xyz = target.co
            n = np.cross(xyz[:,1]-xyz[:,0],xyz[:,2]-xyz[:,0])
            normals = np.broadcast_to(mesh_bake.normalize(n)[:,None,:],xyz.shape)
        target.smart_normals = normals
    normals = target.smart_normals
    if usage==4:
        # Normalize all texture sets in the same object frame. For adjacent
        # UV islands the same 3D point must yield the same texture coordinates.
        if not hasattr(target,"smart_bounds"):
            if hasattr(target,"mesh"):
                xyz = np.empty((len(target.mesh.vertices),3),np.float32)
                target.mesh.vertices.foreach_get("co",xyz.ravel())
                xyz = xyz[:,(0,2,1)]
                xyz[:,2] *= -1
            else:
                xyz = target.co.reshape(-1,3)
            lo,hi = xyz.min(0),xyz.max(0)
            target.smart_bounds = ((hi+lo)*.5,max(1e-7,float((hi-lo).max())))
        center,span = target.smart_bounds
        vertices = .5+(target.co[:,:,component]-center[component])/span
    elif usage==2:
        if not hasattr(target,"smart_curvature"):
            coords = target.co.reshape(-1,3)
            ids = np.arange(len(coords),dtype=np.int32).reshape(-1,3)
            target.smart_curvature = mesh_bake.curvature(coords,ids,normals)[:,:,0]
        vertices = target.smart_curvature
    else:
        vertices = .5+.5*normals[:,:,component]
    result = region_raster.positions(target.uv,vertices,size,outside=np.nan)
    valid = np.isfinite(result)
    if not valid.all() and valid.any():
        padding.apply(result,padding.border(valid,min(10,max(2,size//128))))
    return np.nan_to_num(result,copy=False,nan=.5)


def mesh_pattern(d,size,target):
    from . import patterns
    kind = d["kind"]
    radius = min(72.,max(.0,d["radius"]-.1))
    if kind in CURVES:
        signed = field(target,size,2)-.5
        if kind=="BENDS":
            a = np.abs(signed)
        elif kind=="CAVITY":
            a = np.maximum(0.,-signed)
        else:
            a = np.maximum(0.,signed)
        a = np.clip(a*2,0,1)
        if radius:
            reach = max(1,round(radius))
            broad = patterns.spread(a,reach,True)
            a = np.maximum(a,patterns.blur(broad,max(.5,reach*.62)))
        return a
    if kind in {"THICKNESS","AO"}:
        a = field(target,size,1 if kind=="AO" else 5)
    else:
        a = field(target,size,3,"XYZ".index(kind[-1]))
    return patterns.blur(a,radius)


def texture(d,size):
    """Synthesize original, seeded marks in UV space. Work in bounded strips."""
    from . import patterns
    kind = d["kind"]
    sx,sy = d["scale"],d["scale_y"]
    width = d["width"]
    seed = d["seed"]
    grid = np.random.default_rng(seed).random((257,257,4),dtype=np.float32)
    c,s = np.cos(d["angle"]),np.sin(d["angle"])
    out = np.empty((size,size),np.float32)
    u = (np.arange(size,dtype=np.float32)+.5)/size-.5-d["offset_x"]
    for i in range(0,size,96):
        v = (np.arange(i,min(size,i+96),dtype=np.float32)[:,None]+.5)/size-.5-d["offset_y"]
        x = ((u*c+v*s)*sx+.5).astype(np.float32)
        y = ((v*c-u*s)*sy+.5).astype(np.float32)
        if kind=="GRUNGE":
            large = patterns.noise(x*.59,y*.59,seed)
            middle = patterns.noise(x+large*2.2,y-large*1.1,seed+1)
            fine = patterns.noise(x*5.7,y*5.7,seed+2)
            value = (.35*large+.44*middle+.21*fine-.5)*(1.+3.*width)+.5
        elif kind=="MOTTLE":
            roundness = patterns.noise(x,y,seed)
            speckles = patterns.noise(x*3.,y*3.,seed+1)
            value = .5+(roundness*.65+speckles*.35-.5)*(1.6+2.3*width)
        elif kind=="FIBERS":
            # Cross two strands of oriented noise with independent warping.
            drift = patterns.noise(x*.22,y*.22,seed)
            u1 = patterns.noise(x*.16,y+drift*2.,seed+1)
            u2 = patterns.noise((x-y)*.61,(x+y)*.15-drift*.7,seed+2)
            value = (.6*u1+.4*u2-.5)*2.5+width
        elif kind=="DRIPS":
            bend = patterns.noise(x*.3,y*1.4,seed)-.5
            px = x+bend*.56
            drops = patterns.noise(px*2.,y*.32,seed+1)
            streak = patterns.noise(px*5.,y*.28,seed+2)
            value = (drops*.74+streak*.26-.68+width*.32)*5.+.5
        else:
            ix,iy = np.floor(x),np.floor(y)
            a,b,turn,tone = np.moveaxis(grid[iy.astype(np.int32)%257,ix.astype(np.int32)%257],2,0)
            dx,dy = x-ix-.2-.6*a,y-iy-.2-.6*b
            aa = max(.0001,min(.5,max(sx,sy)/size))
            if kind in {"SCRATCHES","SCUFFS"}:
                angle = (turn-.5)*1.85
                co,si = np.cos(angle),np.sin(angle)
                along = dx*co+dy*si
                cross = dy*co-dx*si
                half = (.13+.25*tone)
                taper = np.clip(1.-(along/half)**2,0,1)
                distance = np.abs(cross-.06*along*along)
                value = np.clip((width*.075*taper-distance)/aa+.5,0,1)*taper
            else:
                radius = (.07+.42*tone)*width
                distance = np.hypot(dx,dy)
                value = np.clip((radius-distance)/aa+.5,0,1)
            value *= .33+.67*turn
            if kind=="SCUFFS":
                grain = patterns.noise(x*.29,y*.29,seed)
                streaks = patterns.noise(x*.47,y*2.5,seed+1)
                value = .5+(grain*.55+streaks*.45-.5)*2.25+value*.85
        out[i:i+96] = np.clip(value,0.,1.)
    return out


def triplanar(image,target,blend):
    """Project the same pattern onto three object planes, weighted by normals."""
    from . import projection
    size = len(image)
    xyz = [field(target,size,4,k) for k in range(3)]
    normals = [field(target,size,3,k) for k in range(3)]
    exponent = 1.+15.*blend*blend
    result = np.empty_like(image)
    band = max(1,131072//size)
    for i in range(0,size,band):
        block = slice(i,i+band)
        weights = np.stack([np.abs(2*a[block]-1) for a in normals])
        # Relative weights avoid raising near-zero components to a high power.
        weights /= np.maximum(1e-7,weights.max(0))
        weights **= exponent
        total = weights.sum(0)
        weights[2,total<1.e-6] = 1.
        value = np.zeros_like(total)
        for k,(u,v) in enumerate(((2,1),(0,2),(0,1))):
            if not np.any(weights[k]):
                continue
            uv = np.stack((xyz[u][block],xyz[v][block]),axis=-1).reshape(-1,2)
            pixels = projection.sample(image[:,:,None],uv).reshape(value.shape)
            value += pixels*weights[k]
        result[block] = value/np.where(total<1.e-6,1.,total)
    return result
