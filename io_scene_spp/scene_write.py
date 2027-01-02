"""Write a static, Y-up, normalized Painter scene from UV-mapped triangles."""
from dataclasses import dataclass
from struct import pack
import time

import numpy as np

from .scene import Surface
from .spp_assets import properties


@dataclass
class Part(Surface):
    tangents: object = None
    bitangents: object = None
    colors: object = None


def text(name):
    encoded = name.encode("utf-8")
    if len(encoded)>65535 or b"\0" in encoded:
        raise ValueError("Invalid model name")
    return pack("<I",len(encoded))+encoded


def record(payload):
    return pack("<Q",len(payload)+8)+payload


def table(items):
    return pack("<I",len(items))+b"".join(items)


def vectors(values,size,count):
    v = np.asarray(values,dtype="<f4")
    if v.shape!=(count,size) or not np.isfinite(v).all():
        raise ValueError("Invalid model coordinates")
    return pack("<I",count)+v.tobytes()


def surface(part,center,radius):
    n = len(part.vertices)
    uv = part.uv_sets
    if not n or not 1<=len(uv)<=8:
        raise ValueError("Expected one to eight UV maps")
    flags = 3 | ((1<<len(uv))-1)<<8
    if part.tangents is not None:
        flags |= 4
    if part.colors is not None:
        flags |= 0x10000
    data = bytearray(text(part.name)+pack("<III",4,part.material,flags))
    data.extend(vectors((part.vertices-center)/radius,3,n))
    data.extend(vectors(part.normals,3,n))
    if flags&4:
        data.extend(vectors(part.tangents,3,n))
        data.extend(vectors(part.bitangents,3,n))
    if flags&0x10000:
        data.extend(vectors(part.colors,4,n))
    triples = np.zeros((n,3),"<f4")
    for tex in uv:
        if tex.shape!=(n,2):
            raise ValueError("Inconsistent UV coordinates")
        triples[:,:2] = tex
        data.extend(pack("<I",2))
        data.extend(vectors(triples,3,n))
    t = part.triangles
    if (t.ndim!=2 or t.shape[1]!=3 or not len(t) or t.min()<0 or t.max()>=n or
            np.any(t==np.roll(t,1,axis=1))):
        raise ValueError("Invalid mesh triangles")
    faces = np.empty((len(t),5),"<u4")
    faces[:,0] = 1 if part.polygon_starts is None else part.polygon_starts
    faces[:,1] = 3
    faces[:,2:] = t
    data.extend(pack("<I",len(t)))
    data.extend(faces.tobytes())
    data.extend(pack("<I",0))  # static mesh, no bones
    return record(data)


def material(item):
    def prop(name,kind,value):
        return record(text(name)+pack("<4I",0,0,kind,len(value))+value)
    return record(table([
        prop("?mat.name",3,text(item.name)+b"\0"),
        prop("$clr.diffuse",1,pack("<3f",*item.diffuse)),
        prop("$mat.uvtilecompatible",4,pack("<I",0)),
        prop("$mat.uid",5,pack("<Q",item.uid)),
    ]))


def node(name,indices=(),children=(),meta=()):
    matrix = np.eye(4,dtype="<f4").tobytes()
    keys = table([text(k) for k,_ in meta])
    values = table([v for _,v in meta])
    return record(text(name)+matrix+pack("<II",len(children),len(indices))+
                  table([pack("<I",index) for index in indices])+table(children)+
                  pack("<H",1)+keys+values)


def metadata(center,radius,sets,channels):
    entries = [("IMPORT_CAMERAS",1,False),("IMPORT_TEXTURES",1,False),
               ("PRE_NORMALIZATION_SCENE_CENTER",83,center),
               ("PRE_NORMALIZATION_SCENE_RADIUS",38,radius),
               ("SPLIT_MATERIALS_PER_UDIM",1,False)]
    for item,n in zip(sets,channels):
        entries.append((f"UV_CHANNEL_BITMASK_{item.uid}",35,(1<<n)-1))
    entries.extend([("local_unversioned_keys",11,()),("originUrl",17,b""),
                    ("resource_version",12,b"Not Versioned")])
    data = properties(entries)
    data.extend(pack("<IIQ",1,1,int(time.time())))
    data.extend(bytes.fromhex("48bad102f6786fd372f65a8d42ca73c4"))
    return data


def encode(parts,materials):
    if not 1<=len(parts)<=10000 or not 1<=len(materials)<=4096:
        raise ValueError("Expected 1 to 10000 mesh parts and 1 to 4096 texture sets")
    if not all(0<=p.material<len(materials) and len(p.vertices) for p in parts):
        raise ValueError("Missing mesh material or positions")
    channels = [0]*len(materials)
    for p in parts:
        channels[p.material] = max(channels[p.material],len(p.uv_sets))
    lo = np.min([p.vertices.min(axis=0) for p in parts],axis=0).astype(np.float64)
    hi = np.max([p.vertices.max(axis=0) for p in parts],axis=0).astype(np.float64)
    center = ((lo+hi)*.5).astype("<f4")
    radius = np.float32(np.max(hi-lo)*.5)
    if not np.isfinite(radius) or radius<=0:
        raise ValueError("The model has no usable extent")
    root = node("RootNode",children=[node(p.name,[i]) for i,p in enumerate(parts)],meta=[
        ("ASSBIN_VERSION_MAJOR",pack("<Ii",1,1)),
        ("ASSBIN_VERSION_MINOR",pack("<Ii",1,7)),
        ("ALG_PRE_NORMALIZATION_CENTER",pack("<I3f",5,*center)),
        ("ALG_PRE_NORMALIZATION_RADIUS",pack("<If",3,radius))])
    stamp = time.asctime(time.gmtime()).encode("ascii")
    raw = bytearray(b"ASSIMP.binary-dump."+stamp+b"\n"+pack("<5I",1,7,0,17,0))
    raw.extend(b"scene.assbin".ljust(384,b"\0"))
    raw.extend(pack("<f",1)+b"\xcd"*60)
    raw.extend(pack("<QI",0,8))
    raw.extend(root)
    raw.extend(pack("<I",len(parts)))
    for p in parts:
        raw.extend(surface(p,center,radius))
        if len(raw)>256*1024**2-1024**2:
            raise ValueError("Model too large for this writer. Export fewer objects or reduce subdivision")
    raw.extend(table([material(m) for m in materials]))
    raw.extend(bytes(16))
    if len(raw)>256*1024**2:
        raise ValueError("Embedded model exceeds 256 MiB")
    raw[512:520] = pack("<Q",len(raw)-512)
    return raw,metadata(center,radius,materials,channels)
