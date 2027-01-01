"""Read only explicit project bitmap references. Never follow file or network URLs."""
import re
import struct
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .textures import lz4, properties

FORMATS = {"BGRA8": ("u1",4), "RGBA16": ("<u2",4), "LUM8": ("u1",1),
           "LUM16": ("<u2",1), "RGBA16F": ("<f2",4)}
JP2 = b"\x00\x00\x00\x0cjP  \r\n\x87\n"


def sources(action,slot):
    """Some Painter versions store alpha and stencil as single objects."""
    value = action.get(slot)
    if isinstance(value,dict):
        return (value,)
    return value or ()


def resource(source):
    url = (source.get("bitmap") or {}).get("urlToBitmapRes", "")
    match = re.search(r"[?&]version=([a-f0-9]{40}\.image)(?:&|$)",url)
    return match[1] if match else None


def read(archive, resources, key):
    for _ in range(4):
        data = archive.dataset(resources[key])
        if not data.startswith(b".S4TID"):
            return data
        match = re.search(rb"([a-f0-9]{40}\.image)$",data)
        if not match:
            break
        key = match[1].decode("ascii")
    raise ValueError("Unsupported embedded image reference")


def jp2_pixels(data, count, w, h, channels):
    import bpy
    import OpenImageIO as oiio

    if not 0 < count <= 4096:
        raise ValueError("Unexpected tile count")
    out = np.empty((h,w,channels),dtype=np.uint16)
    covered = np.zeros((h,w),dtype=bool)
    offset = 0
    # Blender's bundled OpenImageIO Python binding expects a file name.
    # Use one private scratch tile with a fixed name, never the Painter URL.
    with TemporaryDirectory(prefix="spp-",dir=bpy.app.tempdir) as temp:
        tile = Path(temp)/"slice.jp2"
        for _ in range(count):
            x,y,r,t,n,_reserved = struct.unpack_from("<6I",data,offset)
            offset += 24
            if not (x<r<=w and y<t<=h and max(r-x,t-y)<=1024 and
                    48<=n<=16*1024*1024 and offset+n<=len(data)):
                raise ValueError("Invalid embedded tile")
            blob = data[offset:offset+n]
            offset += (n+7)//8*8
            ihdr = blob.find(b"ihdr",0,128)
            bands = struct.unpack_from('>H',blob,ihdr+12)[0]
            if (not blob.startswith(JP2) or ihdr<0 or
                struct.unpack_from(">II",blob,ihdr+4)!=(t-y,r-x)
                or (bands!=channels and (bands,channels)!=(3,4))
                or covered[y:t,x:r].any()):
                raise ValueError("Unexpected JPEG 2000 header or overlap")
            tile.write_bytes(blob)
            src = oiio.ImageInput.open(str(tile))
            if src is None:
                raise ValueError("JPEG 2000 decoder unavailable")
            try:
                spec = src.spec()
                if (spec.height,spec.width,spec.nchannels)!=(t-y,r-x,bands):
                    raise ValueError("Tile shape mismatch")
                pixels = src.read_image(format=oiio.UINT16)
                if pixels is None:
                    raise ValueError("JPEG 2000 tile failed to decode")
                out[y:t,x:r,:bands] = pixels.reshape(t-y,r-x,bands)
                if bands<channels:
                    out[y:t,x:r,3] = 65535
                covered[y:t,x:r] = True
            finally:
                src.close()
        if offset!=len(data) or not covered.all():
            raise ValueError("Incomplete JPEG 2000 image")
    return out


def decode(data, cap):
    """Return float RGBA in Blender pixel order with the resource's aspect ratio."""
    meta, p = properties(data)
    h,w = meta["height"],meta["width"]
    fmt = meta["format"]
    # Older brush resources use a numeric grayscale code and omit ICC size.
    legacy = meta["version"]=="v1" and fmt==4
    if legacy:
        fmt = "LUM16"
    if fmt not in FORMATS:
        raise ValueError("Unknown Painter image format")
    typ,channels = FORMATS[fmt]
    pitch = w*channels*np.dtype(typ).itemsize
    if not ((legacy or meta["version"]=="v2") and 0<min(w,h)<=max(w,h)<=8192 and
            pitch==meta["pitch"] and pitch*h==meta["dataSizeRaw"] and
            pitch*h<=256*1024*1024 and 1<=cap<=8192):
        raise ValueError("Unsupported resource layout")
    end = len(data)-meta.get("ICCdataSize",0)
    if end<=p:
        raise ValueError("Invalid image profile size")
    if meta["compression"]=="lz4" and meta["dataSizeLZ4"]==end-p:
        raw = lz4(memoryview(data)[p:end],pitch*h)
        pixels = np.frombuffer(raw,dtype=typ).reshape(h,w,channels)
    elif meta["compression"]=="jp2" and typ=="<u2":
        pixels = jp2_pixels(data[p:end],meta["tilesCount"],w,h,channels)
    else:
        raise ValueError("Unsupported image compression")

    scale = min(1,cap/max(w,h))
    oh,ow = max(1,round(h*scale)),max(1,round(w*scale))
    out = np.ones((oh,ow,4),dtype=np.float32)
    x = ((np.arange(ow)+.5)*w/ow).astype(int)
    y = h-1-((np.arange(oh)+.5)*h/oh).astype(int)
    for start in range(0,oh,128):
        chunk = pixels[y[start:start+128,None],x]
        if fmt=="BGRA8":
            chunk = chunk[:,:,[2,1,0,3]]
        if channels==1:
            out[start:start+128,:,:3] = chunk
        else:
            out[start:start+128] = chunk
    if typ!="<f2":
        out[:,:,:channels if channels>1 else 3] /= np.iinfo(typ).max
    if not np.isfinite(out).all():
        raise ValueError("Non-finite resource pixels")
    return out
