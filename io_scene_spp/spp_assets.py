"""Embedded bitmap resources, texture-set cache bytes and Qt value records."""
from hashlib import sha1
from struct import pack, unpack_from
import time

import numpy as np

from .archive_write import New, Source
from .textures import FORMATS


def sized(data):
    return pack(">I",len(data))+data


def string(value):
    return sized(value.encode("utf-16-be"))


def properties(entries):
    result = bytearray(pack(">I",len(entries)))
    for key,kind,value in entries:
        result.extend(string(key))
        result.extend(pack(">IB",kind,0))
        if kind==1:
            result.extend(pack(">?",value))
        elif kind in (2,3):
            result.extend(pack(">I",value))
        elif kind in (4,5,35):
            result.extend(pack(">Q",value))
        elif kind==10:
            result.extend(string(value))
        elif kind==11:
            result.extend(pack(">I",len(value)))
            for s in value:
                result.extend(string(s))
        elif kind in (12,17):
            result.extend(sized(value))
        elif kind==38:
            result.extend(pack(">d",value))
        elif kind==83:
            result.extend(pack(">ddd",*value))
        else:
            raise ValueError("Unexpected resource metadata type")
    return result


def length(n):
    return b"\xff"*(n//255)+bytes([n%255])


def compress(pixels):
    """Encode an LZ4 block. Group long solid runs and store textured spans literally.

    Compare whole pixels in bounded batches. Unaligned rows and noisy images
    remain valid blocks without depending on a native compressor.
    """
    pixels = np.ascontiguousarray(pixels)
    width = pixels.dtype.itemsize*(pixels.shape[2] if pixels.ndim==3 else 1)
    if width not in (1,2,4,8,16) or not pixels.size:
        raise ValueError("Unsupported pixel layout")
    data = memoryview(pixels).cast("B")
    packed = np.frombuffer(data,dtype=np.dtype("V"+str(width)))
    out = bytearray()
    start = 0
    # LZ4 requires at least five trailing literals and the last match must
    # start twelve or more bytes from the end.
    for i in range(0,len(packed),1<<20):
        block = packed[i:i+(1<<20)]
        match = block[1:]==block[:-1]
        if not match.any():
            continue
        boundaries = np.flatnonzero(np.diff(match,prepend=False,append=False)).reshape(-1,2)
        boundaries = boundaries[boundaries[:,1]-boundaries[:,0]>=max(3,24//width)]
        for lo,hi in boundaries:
            pos = (i+int(lo)+1)*width
            end = min((i+int(hi)+1)*width,len(data)-5)
            size = end-pos
            if size<8 or pos+12>len(data):
                continue
            literals = pos-start
            out.append((min(literals,15)<<4)+min(size-4,15))
            if literals>=15:
                out.extend(length(literals-15))
            out.extend(data[start:pos])
            out.extend(pack("<H",width))
            if size>=19:
                out.extend(length(size-19))
            start = end
    n = len(data)-start
    out.append(min(n,15)<<4)
    if n>=15:
        out.extend(length(n-15))
    out.extend(data[start:])
    return out


def quantize(values,dtype):
    if not np.isfinite(values).all():
        raise ValueError("Cannot export non-finite paint")
    dtype = np.dtype(dtype)
    if dtype.kind=="f":
        if np.abs(values).max()>np.finfo(dtype).max:
            raise ValueError("Value outside the target image precision")
        return values.astype(dtype,copy=False)
    return np.rint(values.astype(np.float32,copy=False).clip(0,1)*np.iinfo(dtype).max).astype(dtype)


def image(values,high=False):
    """Input rows are bottom up. RGB is encoded color or non-color data."""
    h,w = values.shape[:2]
    if not 0<min(h,w)<=max(h,w)<=8192:
        raise ValueError("Bitmap dimensions outside export limits")
    alpha = False
    if values.ndim==2:
        fmt = "LUM16" if high else "LUM8"
        buf = quantize(values[::-1],"<u2" if high else "u1")
    elif values.ndim==3 and values.shape[2] in (3,4):
        fmt = "RGBA16" if high else "BGRA8"
        buf = np.empty((h,w,4),dtype="<u2" if high else "u1")
        buf[:,:,:3] = quantize(values[::-1,:,:3] if high else values[::-1,:,2::-1],buf.dtype)
        if values.shape[2]==4:
            buf[:,:,3] = quantize(values[::-1,:,3],buf.dtype)
            alpha = bool((buf[:,:,3]!=np.iinfo(buf.dtype).max).any())
        else:
            buf[:,:,3] = np.iinfo(buf.dtype).max
    else:
        raise ValueError("Expected grayscale, RGB or RGBA")
    if buf.nbytes>256*1024*1024-2**21:
        raise ValueError("Bitmap exceeds the supported size. Use a smaller resolution")
    block = compress(buf)
    data = properties([("ICCdataSize",3,0),("alphaFormat",2,1 if alpha else 2),
        ("colorSpace",2,0),("compression",10,"lz4"),("dataSizeLZ4",5,len(block)),
        ("dataSizeRaw",5,buf.nbytes),("flags",3,0),("format",10,fmt),
        ("height",3,h),("pitch",4,buf.nbytes//h),("version",10,"v2"),("width",3,w)])
    data.extend(block)
    return data


def cache(values,fmt):
    """Store already resolved, bottom-up channel values at full coverage."""
    dtype,n = FORMATS[fmt]
    h,w = values.shape[:2]
    if not 0<min(w,h)<=max(w,h)<=8192:
        raise ValueError("Invalid saved map dimensions")
    out = np.ones((h,w,n),dtype=dtype)
    if out.dtype.kind=="u":
        out[:,:,-1] = np.iinfo(out.dtype).max
    if values.ndim==2:
        out[:,:,:-1] = quantize(values,dtype)[:,:,None]
    elif n==4 and values.shape[2]==3:
        out[:,:,:3] = quantize(values,dtype)
    else:
        raise ValueError("Unexpected saved channel layout")
    block = compress(out)
    data = properties([("bufferSize",3,out.nbytes),("compression",10,"lz4"),
        ("height",3,h),("internalFormat",2,fmt),("version",10,"v1"),("width",3,w)])
    data.extend(pack(">I",len(block)))
    data.extend(block)
    return data


def add_image_urls(toc,urls,category="Alg::ResourceImage"):
    """Preserve unrelated resource categories and append project-local URLs."""
    pos = 0

    def number():
        nonlocal pos
        n, = unpack_from(">I",toc,pos)
        pos += 4
        if n>1_000_000:
            raise ValueError("Oversized Painter resource table")
        return n

    def text():
        nonlocal pos
        size = number()
        pos += size
        if pos>len(toc) or size%2:
            raise ValueError("Invalid Painter resource URL")
        return toc[pos-size:pos].decode("utf-16-be")

    count = number()
    span = None
    for _ in range(count):
        key = text()
        start = pos
        n = number()
        for i in range(n):
            text()
        if key==category:
            if span:
                raise ValueError("Duplicate image table")
            span = start,n,pos
    if pos!=len(toc):
        raise ValueError("Unsupported Painter resource table")
    additions = b"".join(string(s) for s in urls)
    if span:
        offset,n,end = span
        return (toc[:offset]+pack(">I",n+len(urls))+toc[offset+4:end]+additions+toc[end:])
    return pack(">I",count+1)+toc[4:]+string(category)+pack(">I",len(urls))+additions


class Assets:
    def __init__(self,archive,tree,version):
        self.archive = archive
        self.tree = tree
        self.version = version
        self.urls = {}
        self.vectors = {}
        self.size = 0

    def add(self,values,high=False):
        data = image(values,high)
        # The 40 hex digits provide a project-local version identifier.
        # Painter's own version-generation process has not been established.
        return self._add(data,".image",self.urls)

    def add_vector(self,data):
        return self._add(data,".svg",self.vectors)

    def _add(self,data,ext,urls):
        token = sha1(data,usedforsecurity=False).hexdigest()
        key = token+ext
        if key in urls:
            return urls[key]
        resources = self.tree.setdefault("resources",{})
        meta = resources.setdefault(".alg_meta",{})
        if key in resources or key in meta:
            existing = resources.get(key)
            if not isinstance(existing,Source) or self.archive.dataset(existing.addr)!=data:
                raise ValueError("Resource version conflict")
            # Reuse a matching project resource which was exported earlier.
            return "/Blender "+token[:12]+"?version="+key
        self.size += len(data)
        if self.size>1024**3:
            raise ValueError("More than 1 GiB of new resources. Save one set or reduce resolution")
        url = "/Blender "+token[:12]+"?version="+key
        urls[key] = url
        resources[key] = New(data,True)
        props = properties([("local_unversioned_keys",11,()),("originUrl",10,""),
            ("relative_shelf_path",10,"/"),("resource_usage",5,16),
            ("resource_version",12,key.encode("ascii"))])
        if self.version>=81:
            # Versioned image metadata in class-table projects has a type footer.
            props.extend(pack("<IIQ",1,1,int(time.time())))
            props.extend(bytes.fromhex("48bad102f6786fd372f65a8d42ca73c4"))
        meta[key] = New(props)
        return url

    def finish(self):
        if self.urls or self.vectors:
            source = self.tree.get("resources.toc")
            if isinstance(source,New):
                data = source.data
            else:
                data = self.archive.dataset(source.addr,32*1024*1024) if source else bytes(4)
            for urls,category in ((self.urls,"Alg::ResourceImage"),(self.vectors,"Alg::ResourceVectorial")):
                if urls:
                    data = add_image_urls(data,list(urls.values()),category)
            self.tree["resources.toc"] = New(data)
