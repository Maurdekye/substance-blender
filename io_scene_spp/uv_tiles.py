"""Separate paint canvases with local UVs and one original set assignment."""
import numpy as np

from .textures import channel_flag


ORIGIN = (0,0)
ATTR = "spp_uv_tile"


def valid(xy):
    return (len(xy)==2 and all(isinstance(k,(int,np.integer)) for k in xy)
            and 0<=xy[0]<10 and 0<=xy[1]<100)


def cache_key(point):
    """Infer the decimal cache name from the tile's column and row.

    The four observed folders match an older 64-bit Boost-style combine step.
    Validate the complete set of predicted names before using this inference.
    """
    if not valid(point):
        raise ValueError("Expected UV tiles between 1001 and 2000")
    u,v = map(int,point)
    factor = 0xc6a4a7935bd1e995
    mask = (1<<64)-1
    row = (v*factor)&mask
    row = ((row^(row>>47))*factor)&mask
    return str(((u^row)*factor+0xe6546b64)&mask)


def number(xy):
    u,v = xy
    return 1001+u+10*v


def location(mat):
    xy = tuple(mat.get(ATTR,ORIGIN))
    if not valid(xy):
        raise ValueError("This material has an unrecognized UV tile")
    return xy


def identity(mat):
    return mat.spp_uid,location(mat)


def coordinates(data,entries):
    points = [tuple(t["indices"]) for t in data.get("uvTiles",())]
    if not data.get("useUVTiles") or not points or len(points)!=len(set(points)):
        raise ValueError("Ambiguous UV tile layout. Turn off Separate UV tiles")
    if any(not valid(p) for p in points):
        raise ValueError("Use tiles from 1001 through 2000 or turn off Separate UV tiles")
    if {cache_key(p) for p in points}!=set(entries):
        raise ValueError("Missing or unknown UV tile caches. Turn off Separate UV tiles")
    return sorted(points,key=number)


def layout(project,dest,split):
    """Keep original slots in place. Append only the additional tile materials."""
    base = [(i,slots,ORIGIN,project.cache.get(project.materials[i].uid,{})) for i,slots in dest.items()]
    if not split:
        return base
    archive = project.archive
    root = archive.group(archive.root)
    groups = archive.group(root["texture-cache"]) if "texture-cache" in root else {}
    extra = []
    for j,(i,slots) in enumerate(dest.items()):
        uid = project.materials[i].uid
        data = project.sets[uid]
        tiles = data.get("uvTiles",())
        if not tiles or len(tiles)==1 and tuple(tiles[0]["indices"])==ORIGIN:
            continue
        entries = archive.group(groups[str(uid)]) if str(uid) in groups else {}
        for rank,point in enumerate(coordinates(data,entries)):
            maps = archive.group(entries[cache_key(point)])
            cache = {channel_flag(int(k),project.indexed):addr for k,addr in maps.items() if k.isdecimal()}
            if rank:
                extra.append((i,[],point,cache))
            else:
                base[j] = (i,slots,point,cache)
    return base+extra


def recording(parts,point):
    """Retain original parts and triangle indices for action replay with tile-local UVs."""
    from dataclasses import replace
    offset = np.asarray(point,np.float32)
    return [replace(part,uv_sets=[part.uv_sets[0]-offset,*part.uv_sets[1:]])
            if part.uv_sets else part for part in parts]


def faces(mesh):
    starts = np.empty(len(mesh.polygons),np.int32)
    mesh.polygons.foreach_get("loop_start",starts)
    counts = np.diff(np.append(starts,len(mesh.loops)))
    slots = np.empty(len(starts),np.int32)
    mesh.polygons.foreach_get("material_index",slots)
    return starts,counts,slots


def localize(mesh,tables):
    """Each face stays intact and is assigned to a slot by its UV center."""
    if not tables:
        return
    if not mesh.uv_layers or not mesh.polygons:
        raise ValueError("Separate UV tiles requires a UV mesh")
    uv = mesh.uv_layers[0].uv
    values = np.empty((len(mesh.loops),2),np.float32)
    uv.foreach_get("vector",values.ravel())
    starts,counts,slots = faces(mesh)
    center = np.add.reduceat(values,starts,axis=0,dtype=np.float64)/counts[:,None]
    if not np.isfinite(center).all():
        raise ValueError("Invalid UV coordinates")
    tile = np.floor(center)
    offsets = np.zeros_like(center,dtype=np.float32)
    original = slots.copy()
    for first,table in tables.items():
        which = original==first
        missing = which.copy()
        for point,slot in table.items():
            use = which & (tile[:,0]==point[0]) & (tile[:,1]==point[1])
            slots[use] = slot
            offsets[use] = point
            missing[use] = False
        if missing.any():
            raise ValueError("Faces outside the saved UV tiles. Turn off Separate UV tiles")
    values -= np.repeat(offsets,counts,axis=0)
    tiled = np.repeat(np.isin(original,tuple(tables)),counts)
    if np.any((values[tiled]<-1e-5)|(values[tiled]>1.00001)):
        raise ValueError("A face crosses a UV tile boundary. Turn off Separate UV tiles")
    mesh.polygons.foreach_set("material_index",slots)
    uv.foreach_set("vector",values.ravel())
    mesh.update()


def restore(mesh,values,tiles):
    """Return the first UV map to project space before writing the source vertices."""
    if not tiles:
        return
    points = np.asarray(tiles,np.int32)
    if points.shape!=(len(mesh.materials),2) or any(not valid(x) for x in points):
        raise ValueError("Unknown material tile mapping")
    _,counts,slots = faces(mesh)
    values += np.repeat(points[slots],counts,axis=0)


def merge(base,first,second):
    """Merge two independent tile results without discarding new rows from either.

    Original rows must have the same hierarchy and order. New rows are already
    restricted to their own tiles. Original edits must be isolated in the source.
    """
    original = {r["uid"] for r in base}
    result = []
    a,b = iter(first),iter(second)
    for row in base:
        pair = []
        for records in (a,b):
            for r in records:
                if r["uid"] not in original:
                    result.append(r)
                    continue
                if r["uid"]!=row["uid"]:
                    raise ValueError("Tile edits changed the order of original layers")
                pair.append(r)
                break
            else:
                raise ValueError("Missing original layer in one UV tile")
        x,y = pair
        if row.get("subStack") is not None:
            children = merge(row["subStack"]["items"],x["subStack"]["items"],y["subStack"]["items"])
            x = dict(x,subStack=row["subStack"])
            y = dict(y,subStack=row["subStack"])
        else:
            children = None
        if x!=row and y!=row and x!=y:
            raise ValueError("Two tiles edited the same original layer")
        chosen = x if x!=row else y
        if children is not None:
            chosen = dict(chosen,subStack=dict(row["subStack"],items=children))
        result.append(chosen)
    for records in (a,b):
        for r in records:
            if r["uid"] in original:
                raise ValueError("Repeated original layer in one UV tile")
            result.append(r)
    return result
