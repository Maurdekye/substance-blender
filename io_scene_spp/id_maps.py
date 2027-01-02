"""Color ID baking on the currently selected texture set."""
import numpy as np

from . import region_mesh, region_raster


SOURCES = [
    ("AUTO","Automatic","Prefer varying vertex colors, then named parts, then UV islands"),
    ("VERTEX","Vertex color","Interpolate the active point or corner color across the mesh"),
    ("MATERIAL","Material color","Flat viewport diffuse color of this material slot"),
    ("PART","Mesh parts","One swatch per saved part or connected piece"),
    ("MESH","Connected pieces","One swatch per connected piece, ignoring UV seams"),
    ("ISLAND","UV islands","One swatch per UV island"),
]
PALETTES = [
    ("HUE","Hue shift","Evenly spaced colors around the hue wheel"),
    ("RANDOM","Random","A repeatable set of distinct RGB values"),
    ("GRAY","Grayscale","Even steps from black to white"),
]


def colors(count,mode):
    """Separate neighbors even when an avatar contains hundreds of small components."""
    if not 1<=count<=2_000_000:
        raise ValueError("Invalid number of regions")
    if mode=="GRAY":
        if count>256:
            raise ValueError("More than 256 parts. Choose Random for distinct IDs")
        return np.repeat(np.linspace(0,1,count,dtype=np.float32)[:,None],3,axis=1)
    if mode=="RANDOM" or count>1530:
        # An odd stride permutes all 24-bit colors without keeping a table.
        values = np.arange(count,dtype=np.uint32)*0x9E3779+0xA34539
        return ((values[:,None]>>np.array([16,8,0]))&255).astype(np.float32)/255
    phase = (np.arange(count,dtype=np.float64)[:,None]*(6/count)+[0,4,2])%6
    out = np.clip(np.abs(phase-3)-1,0,1)
    if count>2:
        # Jump to a distant hue instead of assigning near-identical IDs to neighbors.
        import math
        stride = max(1,int(.381966*count))
        while math.gcd(count,stride)>1:
            stride += 1
        out = out[(np.arange(count,dtype=np.int64)*stride)%count]
    return out.astype(np.float32)


def vertex(mesh,geo):
    attr = mesh.color_attributes.active_color
    if not attr or attr.domain not in {"POINT","CORNER"} or not len(attr.data):
        return None
    raw = np.empty((len(attr.data),4),np.float32)
    attr.data.foreach_get("color_srgb",raw.ravel())
    ids = np.empty((len(mesh.loop_triangles),3),np.int32)
    mesh.loop_triangles.foreach_get("vertices" if attr.domain=="POINT" else "loops",ids.ravel())
    vals = raw[ids[geo.indices],:3]
    if not np.isfinite(vals).all():
        raise ValueError("The active color attribute has invalid values")
    return np.clip(vals,0,1)


def flat(geo,labels,palette,size):
    if len(palette)<1:
        raise ValueError("No colors found to bake")
    indices = np.repeat(np.asarray(labels,np.float32)[:,None],3,axis=1)
    index = region_raster.positions(geo.uv,indices,size,outside=-1)
    active = index>=-.5
    np.rint(index,out=index)
    out = np.zeros((size,size,4),np.float32)
    out[:,:,:3] = palette[index.clip(0,len(palette)-1).astype(np.int32)]
    out[~active,:3] = 0
    out[:,:,3] = active
    return out


def bake(obj,slot,size,source="AUTO",palette="HUE"):
    """Return encoded swatches, with zero alpha outside the first UV tile's surface."""
    mesh = obj.data
    geo = region_mesh.Mesh(mesh,slot)
    if source in {"AUTO","VERTEX"}:
        values = vertex(mesh,geo)
        if source=="VERTEX" and values is None:
            raise ValueError("This mesh has no active vertex colors. Choose Mesh parts or UV islands")
        if values is not None and (source=="VERTEX" or
                np.ptp(values.reshape(-1,3),axis=0).max()>.5/255):
            source = "VERTEX"
    if source=="VERTEX":
        rgba = np.zeros((size,size,4),np.float32)
        for k in range(3):
            rgba[:,:,k] = region_raster.positions(geo.uv,values[:,:,k],size,outside=-1)
        rgba[:,:,3] = rgba[:,:,0]>=-.5
        np.clip(rgba,0,1,out=rgba)
    elif source=="MATERIAL":
        mat = obj.material_slots[slot].material
        rgb = np.asarray(mat.diffuse_color[:3],np.float32).clip(0,1)
        rgb = np.where(rgb<=.0031308,12.92*rgb,1.055*rgb**(1/2.4)-.055)
        rgba = flat(geo,np.zeros(len(geo.uv),np.int32),rgb[None],size)
    else:
        if source=="AUTO":
            parts = geo.group("PART")
            source = "PART" if np.ptp(parts) else "ISLAND"
        keys,labels = np.unique(geo.group(source),return_inverse=True)
        rgba = flat(geo,labels,colors(len(keys),palette),size)
    if not rgba[:,:,3].any():
        raise ValueError("No visible Color IDs. Check the active UV map and resolution")
    return rgba,next(label for key,label,_ in SOURCES if key==source)


def find(mat):
    """Honor the user's selection, otherwise prefer the most recently baked ID."""
    maps = mat.spp_mesh_maps
    for j in [mat.spp_mesh_index,*reversed(range(len(maps)))]:
        if 0<=j<len(maps) and maps[j].usage==0 and maps[j].image:
            return j
    return -1
