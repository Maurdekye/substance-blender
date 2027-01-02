"""Read embedded vector inputs and keep editable artwork independent of disk."""
from base64 import b64decode, b64encode
from functools import lru_cache
import json
from pathlib import Path
import re
import struct

import numpy as np

from . import vector_shapes as draw

SOURCE = "spp_vector_source"
OPTIONS = "spp_vector_settings"
ART = "spp_vector_art"
DEFAULTS = dict(board=1, resolution="AUTO", custom=(1024,1024), square=True,
                crop=None, exclude=(), show_hidden=False, read="A")
KEY = re.compile(r"[?&]version=([a-f0-9]{40}\.(?:ai|svg))(?:&|$)")


def vector_key(src):
    if src.get("_class")=="DataSourceVectorial":
        match = KEY.search(src.get("urlToVectorialRes",""))
        if match:
            return match[1]
    return None


def source(item):
    if item and isinstance(item.get(SOURCE),str):
        return item
    if item:
        image = item.get(ART)
        return image if hasattr(image,"get") else None
    return None


def vector(item):
    item = source(item)
    return bool(item and OPTIONS in item and SOURCE in item)


def disk(path):
    path = Path(path)
    ext = path.suffix.lower().lstrip(".")
    if ext not in {"ai","svg"}:
        raise ValueError("Choose SVG or PDF-compatible AI artwork")
    with path.open("rb") as stream:
        data = stream.read(draw.MAX_BYTES+1)
    return data,ext,path.stem[:48] or "Vector",()


def packed(item):
    item = source(item)
    if not item or not isinstance(item.get(SOURCE),str) or len(item[SOURCE])>draw.MAX_BYTES*4//3+8:
        raise ValueError("Invalid packed vector")
    settings = item.get(OPTIONS,"")
    if not isinstance(settings,str) or len(settings)>200000:
        raise ValueError("Invalid vector settings")
    try:
        options = json.loads(settings)
        data = b64decode(item[SOURCE],validate=True)
        names = tuple(options.get("names",()))
        if len(names)>128 or not all(isinstance(n,str) and len(n)<=128 for n in names):
            raise ValueError("Invalid artboard names")
        values = {k:options.get(k,v) for k,v in DEFAULTS.items()}
        if (options["ext"] not in ("svg","ai") or not isinstance(options["label"],str) or
                values["resolution"] not in ("AUTO","ASSET","CUSTOM") or values["read"] not in ("A","LUMA") or
                type(values["board"]) is not int or type(values["square"]) is not bool or
                type(values["show_hidden"]) is not bool or
                len(values["custom"])!=2 or not all(type(x) is int and 1<=x<=4096 for x in values["custom"]) or
                not all(type(x) is int and 0<=x<8192 for x in values["exclude"])):
            raise ValueError("Invalid vector parameters")
        if values["crop"] is not None:
            if len(values["crop"])!=4 or not all(type(x) in (int,float) for x in values["crop"]):
                raise ValueError("Invalid vector crop")
            draw.checked(values["crop"])
        return (data,options["ext"],options["label"][:48],names),values
    except (AttributeError,TypeError,KeyError,ValueError,RecursionError,OverflowError) as exc:
        raise ValueError("Cannot read packed vector settings") from exc


@lru_cache(maxsize=3)
def document(data,ext,names=()):
    doc = draw.read(data,ext)
    if len(names)==len(doc.boards):
        for board,name in zip(doc.boards,names):
            if name:
                board.name = name
    return doc


def board_for(art,options):
    doc = document(art[0],art[1],art[3])
    i = options["board"]-1
    if not 0<=i<len(doc.boards):
        raise ValueError("Select an available artboard")
    return doc.boards[i]


def render(art,options,automatic,limit=4096,preview=0):
    board = board_for(art,options)
    size = draw.dimensions(board,options["resolution"],automatic,options["custom"])
    scale = min(limit/max(size),1.) if not preview else preview/max(size)
    size = tuple(max(1,round(n*scale)) for n in size)
    return draw.render(board,size,options["square"],options["crop"],options["exclude"],
                       show_hidden=options["show_hidden"])


def make(art,options,values,shelf=False):
    from . import graph, thumbs
    data,ext,label,names = art
    image = graph.packed("Vector • "+label,values,color=True,alpha=True)
    image[SOURCE] = b64encode(data).decode("ascii")
    image[OPTIONS] = json.dumps(dict(options,ext=ext,label=label,names=names),separators=(",",":"))
    if shelf:
        image.use_fake_user = True
        image["_spp_user_stamp"] = True
    thumbs.record_asset(image,values)
    return image


def coverage(values,options):
    if options["read"]=="A":
        return values[:,:,3].copy()
    return (values[:,:,:3]@np.array([.2126,.7152,.0722],np.float32))*values[:,:,3]


def brush(art,options,values,image):
    from . import preset_import, preset_read
    cfg = dict(width=.24,spacing=1.05,opacity=1.,flow=1.,pressure_size=False,
               pressure_flow=False,scatter=0.,rotation=0.,angle_jitter=0.,follow=False)
    spec = preset_read.Brush(art[2],"","STAMP","DRAW","DataSourceVectorial",{},cfg,
                             bitmap=coverage(values,options))
    result = preset_import.create(spec,max(values.shape[:2]),None)
    result[ART] = image
    return result


def _names(library,key):
    # The first metadata property in the observed AI sample is a Qt
    # string list of artboard identifiers. Never follow the recorded origin URL.
    from .spp_assets import string
    if not key.endswith(".ai") or ".alg_meta" not in library.resources:
        return ()
    try:
        meta = library.archive.group(library.resources[".alg_meta"])
        if key not in meta:
            return ()
        data = library.archive.dataset(meta[key],1024*1024)
        header = string("artboard_ids")+struct.pack(">IB",11,0)
        if data[4:4+len(header)]!=header:
            return ()
        p = 4+len(header)
        count, = struct.unpack_from(">I",data,p)
        if count>128:
            return ()
        p += 4
        names = []
        for _ in range(count):
            n, = struct.unpack_from(">I",data,p)
            p += 4
            if n>256 or n%2 or p+n>len(data):
                return ()
            names.append(data[p:p+n].decode("utf-16-be"))
            p += n
        return tuple(names)
    except (ValueError,KeyError,struct.error,UnicodeError):
        return ()


def load(library,src,key,label,role):
    # Account for both the encoded artwork and the raster before rendering.
    data = bytes(library.archive.dataset(library.resources[key],draw.MAX_BYTES))
    library.vector_bytes += len(data)
    if library.vector_bytes>64*1024*1024:
        raise ValueError("Project vector budget reached")
    names = _names(library,key)
    art = data,key.split(".")[-1],label,names
    doc = document(data,art[1],names)
    options = dict(DEFAULTS,square=bool(src.get("fitToSquare",True)))
    if src.get("artBoardId"):
        if src["artBoardId"] not in names:
            raise ValueError("Unknown artboard ID")
        options["board"] = names.index(src["artBoardId"])+1
    if src.get("subsetId") or src.get("viewRectOverride"):
        raise ValueError("Unsupported project scope or manual crop")
    override = src.get("resolutionOverride") or {}
    if override.get("mode",0)!=0 or override.get("log2Offset",0)!=0:
        raise ValueError("Unsupported project size override")
    if doc.warnings:
        raise ValueError(doc.warnings[0])
    size = min(library.cap,512) if role in ("Brush tip","Stencil") else library.cap
    library.cost += size*size
    if library.cost>160_000_000:
        raise ValueError("Bitmap import budget reached")
    values = render(art,options,size)
    image = make(art,options,values)
    image["spp_vector_key"] = key
    library.report.write(f"\n{label} • {len(doc.boards)} artboard(s), {size} px vector preview")
    return image


def resized(item,size):
    """A rebuild at a larger size can go back to the packed curves."""
    art,options = packed(item)
    if options["resolution"]!="AUTO" or tuple(item.size)==(size,size):
        return item
    return make(art,options,render(art,options,size))
