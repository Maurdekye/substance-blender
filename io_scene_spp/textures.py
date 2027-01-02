"""Read Painter's channel cache and decode raw LZ4 blocks without dependencies."""
import struct
import numpy as np

# Internal GL format -> (dtype, number of components)
FORMATS = {35907: ("u1",4), 33323: ("u1",2), 33327: ("<f2",2), 34842: ("<f2",4),
           32856: ("u1",4), 33328: ("<f4",2), 33324: ("<u2",2), 32859: ("<u2",4)}
CHANNELS = {1:"Base Color", 2:"Height", 8:"Opacity", 16:"Emissive", 128:"Roughness",
            8192:"Metallic", 4194304:"Normal", 8388608:"Ambient Occlusion"}


def channel_flag(value, indexed):
    if not indexed:
        return value
    if not 0<=value<128:
        raise ValueError("Invalid channel index")
    return 1 << value


def cache_sets(archive, root, indexed=False):
    if "texture-cache" not in root:
        return {}
    result = {}
    for uid, addr in archive.group(root["texture-cache"]).items():
        if not uid.isdecimal():
            continue
        entries = archive.group(addr)
        if len(entries)==1:
            addr = next(iter(entries.values()))
        elif "3864292196" in entries:
            # Common origin entry seen in single-tile and multi-tile caches.
            addr = entries["3864292196"]
        else:
            continue
        channels = archive.group(addr)
        result[int(uid)] = {channel_flag(int(k),indexed):v for k,v in channels.items() if k.isdecimal()}
    return result


def properties(data):
    p = 0

    def number(width=4):
        nonlocal p
        n, = struct.unpack_from(">Q" if width==8 else ">I",data,p)
        p += width
        return n

    def string():
        nonlocal p
        n = number()
        if n>1024 or n%2 or p+n>len(data):
            raise ValueError("Invalid channel header")
        p += n
        return data[p-n:p].decode("utf-16-be")

    props = {}
    count = number()
    if count > 64:
        raise ValueError("Oversized channel header")
    for _ in range(count):
        name, kind = string(),number()
        p += 1
        if kind not in (2,3,4,5,10):
            raise ValueError("Unknown channel property")
        props[name] = string() if kind==10 else number(8 if kind in (4,5) else 4)
    return props,p


def header(data):
    props,p = properties(data)
    length, = struct.unpack_from(">I",data,p)
    p += 4
    if props["compression"] != "lz4" or p+length != len(data) or props["version"] != "v1":
        raise ValueError("Unsupported channel compression")
    return props,p


def lz4(source, size):
    if size>=65536:
        from . import fast_cache
        decoded = fast_cache.read(source,size)
        if decoded is not None:
            return decoded
    return lz4_python(source,size)


def lz4_python(source, size):
    if not 0 < size <= 512*1024*1024:
        raise ValueError("Unexpected texture size")
    dst = bytearray()
    i = written = 0
    limit = len(source)
    while i < limit:
        token = source[i]
        i += 1
        literals = token >> 4
        if literals == 15:
            while True:
                value = source[i]
                i += 1
                literals += value
                if value < 255:
                    break
        if literals:
            end = i+literals
            written += literals
            if end > limit or written > size:
                raise ValueError("Invalid literal length")
            dst += source[i:end]
            i = end
        if i == limit:
            break
        distance = source[i] | (source[i+1]<<8)
        i += 2
        match = (token & 15)+4
        if match == 19:
            while True:
                value = source[i]
                i += 1
                match += value
                if value < 255:
                    break
        at = written-distance
        written += match
        if not distance or at < 0 or written > size:
            raise ValueError("Invalid LZ4 match")
        if match <= distance:
            dst += dst[at:at+match]
        elif match <= 4096:
            dst += (dst[at:] * ((match+distance-1)//distance))[:match]
        else:
            # Repeating pattern for overlapping matches, bounded temporary memory.
            while match:
                length = min(match, len(dst)-at, 1048576)
                dst += dst[at:at+length]
                match -= length
    if len(dst) != size:
        raise ValueError("Incomplete texture")
    return dst


def pixels(data):
    props, offset = header(data)
    w,h = props["width"],props["height"]
    typ,components = FORMATS[props["internalFormat"]]
    size = w*h*components*np.dtype(typ).itemsize
    if not (0 < w <= 8192 and 0 < h <= 8192 and size==props["bufferSize"]):
        raise ValueError("Unsupported channel dimensions")
    raw = lz4(memoryview(data)[offset:],size)
    return np.frombuffer(raw, dtype=typ).reshape(h,w,components)
