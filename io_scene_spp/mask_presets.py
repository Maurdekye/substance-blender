"""Original, editable mask recipes and their shelf swatches."""
from math import pi

import numpy as np

from . import patterns, modes


def row(name,kind,blend="ADD",opacity=1,**kw):
    return dict(name=name,type=kind,blend=blend,opacity=opacity,visible=True,invert=False,**kw)


def pattern(name,kind,x=8,y=None,turn=0,blend="ADD",opacity=1,**kw):
    d = dict(kind=kind,scale=x,scale_y=x if y is None else y,angle=turn*pi/180,
             radius=3,width=.6,seed=0,balance=.5,contrast=0,offset_x=0,offset_y=0,
             invert_source=False)
    d.update(kw)
    return row(name,"pattern",blend,opacity,recipe=d)


def levels(black=0,white=1,gamma=1,ceiling=1):
    return row("Levels","levels","MIX",black=black,white=white,gamma=gamma,floor=0,ceiling=ceiling)


def preset(name,*steps):
    return dict(name=name,side=1024,invert=False,
                rows=[dict(name="Black mask",type="solid",value=0),*steps])


def grain(opacity):
    return pattern("Fine grain","NOISE",97,blend="OVERLAY",opacity=opacity,seed=14,contrast=.3)


STOCK = {
    "HEM":preset("Hem fade",
        pattern("Bottom to top","TILE_HEIGHT",invert_source=True),grain(.62),levels(.26,.9,.82)),
    "STITCH":preset("Topstitch",pattern("Stitches","STITCH",83,radius=10,width=.19)),
    "WEAR":preset("Frayed edge",pattern("Edge wear","WEAR",radius=44,seed=5),levels(.03,.54,.89)),
    "SUN":preset("Sun wash",
        pattern("Top light","TILE_HEIGHT"),pattern("Mottling","NOISE",6,blend="OVERLAY",opacity=.72,seed=8),
        levels(.27,.93,1.15)),
    "PIPING":preset("Piping",pattern("UV borders","BORDER",radius=11)),
    "FOLDS":preset("Creases",pattern("Folds","FOLDS",6,2,14,seed=2),grain(.71),levels(.18,.94)),
    "DOTS":preset("Halftone",pattern("Dots","DOTS",17,turn=45,width=.67)),
    "FLECK":preset("Speckles",pattern("Spots","NOISE",43,seed=22),levels(.67,.77,.9)),
    "PLAID":preset("Plaid",pattern("Warp","STRIPES",6,width=.58,opacity=.57),
        pattern("Weft","STRIPES",6,turn=90,width=.58,opacity=.57),
        pattern("Pinstripe","STRIPES",12,width=.07,blend="DIFFERENCE",opacity=.71)),
    "DOUBLE":preset("Twin seam",pattern("Outer seam","STITCH",80,radius=6,width=.32),
        pattern("Inner seam","STITCH",80,radius=14,width=.14,blend="LIGHTEN")),
    "STRIPE":preset("Racing",pattern("Wide stripe","STRIPES",4,turn=-32,width=.31),
        pattern("Narrow stripe","STRIPES",4,turn=-32,width=.073,offset_x=.076,blend="LIGHTEN")),
    "STARS":preset("Stars",pattern("Stars","STAR",7,turn=12,width=.87)),
    "TARTAN":preset("Argyle",pattern("Diamonds","CHECKER",4,turn=45),
        pattern("Slash","STRIPES",4,turn=45,width=.057,offset_x=.08,blend="DIFFERENCE"),
        pattern("Backslash","STRIPES",4,turn=-45,width=.057,offset_x=.08,blend="DIFFERENCE")),
    "KNIT":preset("Knit",pattern("Weave","WEAVE",23,turn=28),levels(.17,.83,.91)),
    "CLOUD":preset("Clouds",pattern("Mottle","NOISE",5,seed=23),grain(.37),levels(.33,.64,.93)),
    "GLOW":preset("Soft spot",pattern("Radial","RADIAL",1),levels(.03,.91,.72)),
}


def generate(d,size,target=None):
    kind = d["kind"]
    if kind in {"WHITE","BLACK"}:
        a = np.full((size,size),float(kind=="WHITE"),np.float32)
    else:
        a = patterns.pattern(kind,size,target,scale=(d["scale"],d["scale_y"]),
            offset=(d["offset_x"],d["offset_y"]),angle=d["angle"],seed=d["seed"],
            width=d["radius"]/size if kind in {"BORDER","WEAR","STITCH"} else d["width"],
            thread=d["width"] if kind=="STITCH" else .6)
    a = patterns.levels(a,d["balance"],d["contrast"])
    return 1-a if d["invert_source"] else a


def scaled(recipe,src,dst):
    d = recipe.copy()
    if d["kind"] in {"BORDER","WEAR","STITCH"}:
        d["radius"] = min(256,max(.1,d["radius"]*dst/src))
    return d


def inputs(data,planes):
    side = data["side"]
    offset = 0
    for step in data["rows"]:
        ink = None
        if step["type"]=="paint":
            count = 1+int(step["alpha"])
            n = count*side*side
            ink = np.frombuffer(planes,dtype=np.uint8,count=n,offset=offset).reshape(side,side,count)
            offset += n
        yield step,ink


def resize(values,size):
    """Area sampling for thumbnails and bilinear interpolation on enlargement."""
    src = len(values)
    if src==size:
        return values
    if src>size and src%size==0:
        return values.reshape(size,src//size,size,src//size,-1).mean(axis=(1,3),dtype=np.float32)
    x = np.clip((np.arange(size,dtype=np.float32)+.5)*src/size-.5,0,src-1)
    a = x.astype(np.int32)
    b = np.minimum(a+1,src-1)
    t = (x-a).astype(np.float32)[:,None]
    # Split rows for large swatches so interpolation stays bounded.
    out = np.empty((size,size,values.shape[-1]),np.float32)
    for i in range(0,size,96):
        r = slice(i,i+96)
        lines = (1-t[r,None])*values[a[r]]+t[r,None]*values[b[r]]
        out[r] = (1-t)*lines[:,a]+t*lines[:,b]
    return out


class Patch:
    """Rounded swatch with its own seam and normalized object coordinates."""
    def __init__(self,size,close=False):
        x = (np.arange(size,dtype=np.float32)+.5)/size
        y = x[:,None]
        u,v = np.abs(x-.5)-.32,np.abs(y-.5)-.32
        dist = .14 - np.hypot(np.maximum(u,0),np.maximum(v,0))-np.minimum(np.maximum(u,v),0)
        self.dist = dist
        def channel(a):
            return np.broadcast_to(np.clip((a-.04)/.92,0,1),dist.shape)
        border = abs(dist)
        if close:
            # Show a magnified rounded pocket corner. Draw a single interior seam.
            u,v = .52-x,.52-y
            inside = .35-np.hypot(np.maximum(u,0),np.maximum(v,0))-np.minimum(np.maximum(u,v),0)
            border = np.where(inside>=0,inside,1.)
        self.map_cache = {(size,"BORDER"):border,(size,"X"):channel(x),
                          (size,"Y"):channel(y),(size,"TILE_HEIGHT"):channel(y),(size,"Z"):channel(1-x)}


def thumb(data,planes):
    """Estimate the combined result at shelf scale, including alpha and live inputs."""
    n = 224
    close = any(step.get("recipe",{}).get("kind")=="STITCH" for step in data["rows"])
    patch = Patch(n,close)
    a = np.zeros((n,n),np.float32)
    for idx,(step,ink) in enumerate(inputs(data,planes)):
        if idx and not step["visible"]:
            continue
        amount = step.get("opacity",1.)
        if ink is not None:
            pixels = resize(ink,n)/np.float32(255)
            b = pixels[:,:,0]
            if step["alpha"]:
                amount = amount*pixels[:,:,1]
        elif step["type"]=="pattern":
            d = scaled(step["recipe"],data["side"],n)
            if close and d["kind"]=="STITCH":
                d["radius"] *= 12
                d["scale"] /= 12
            b = generate(d,n,patch)
        elif step["type"]=="levels":
            t = np.clip((a-step["black"])/max(1e-5,step["white"]-step["black"]),0,1)
            b = step["floor"]+(step["ceiling"]-step["floor"])*np.power(t,1/step["gamma"])
        else:
            b = np.full_like(a,step["value"])
        if step.get("invert"):
            b = 1-b
        a = np.clip(a+amount*(modes.values(step.get("blend","MIX"),a,b)-a),0,1)
    if data["invert"]:
        a = 1-a
    return np.rint(a.reshape(112,2,112,2).mean(axis=(1,3))*255).astype(np.uint8).tobytes()


def preview(data):
    a = thumb(STOCK[data],b"") if isinstance(data,str) else data
    n = 112
    a = np.frombuffer(a,np.uint8).reshape(n,n)/np.float32(255)
    d = Patch(n).dist*n
    outline = np.clip(1.-abs(d),0,1)
    alpha = np.clip(d+1,0,1)
    value = np.maximum(.06+.91*a,.35*outline)
    pixels = np.empty((n,n,4),np.float32)
    pixels[:,:,:3] = (alpha*value)[:,:,None]*np.array([.95,.98,1.],np.float32)
    pixels[:,:,3] = alpha
    return pixels
