"""Portable Blender mask presets. Fixed schema, no embedded paths or scripts."""
import json
import math
import struct
import zlib

from . import modes, smart_fields

MAGIC = b"SBMASK\x01\n"
MAX_HEADER = 256 * 1024
MAX_FILE = 64 * 1024 * 1024
MAX_RAW = 128 * 1024 * 1024
MAX_STEPS = 128
MAX_SIDE = 4096

BLENDS = {"MIX","MULTIPLY","ADD","SUBTRACT","SCREEN","DARKEN","LIGHTEN","DIFFERENCE",
          *(key for key, *_ in modes.MASK_EXTRA)}
GENERATORS = {"BLACK","WHITE","BORDER","WEAR","STITCH","X","Y","Z","GRADIENT","TILE_HEIGHT",
              "RADIAL","DOTS","STRIPES","TILES","CHECKER","STAR","NOISE","FOLDS","WEAVE"} | smart_fields.MESH | smart_fields.NOISE
RANGES = {"radius":(.1,256),"scale":(.01,2048),"scale_y":(.01,2048),
          "angle":(-1000,1000),"width":(.01,1),"balance":(0,1),"contrast":(-1,1),
          "offset_x":(-1000,1000),"offset_y":(-1000,1000)}
LEVELS = ("black","white","gamma","floor","ceiling")


def check(condition):
    if not condition:
        raise ValueError("Invalid smart mask data")


def label(value):
    check(type(value) is str and value.strip() and len(value.encode("utf-8")) <= 512
          and not any(ord(c)<32 or ord(c)==127 for c in value))


def number(value,lo=0,hi=1):
    check(type(value) in (int,float) and lo<=value<=hi and math.isfinite(value))


def recipe(d):
    check(type(d) is dict and set(d)-{"tri_blend"}=={"kind","seed","invert_source",*RANGES})
    check(type(d["kind"]) is str and d["kind"] in GENERATORS)
    if "tri_blend" in d:
        check(d["kind"] in smart_fields.WRAP)
        number(d["tri_blend"])
    check(type(d["invert_source"]) is bool)
    check(type(d["seed"]) is int and 0<=d["seed"]<=2147483647)
    for key,bounds in RANGES.items():
        number(d[key],*bounds)


def validate(data):
    """Return the expected expanded size of all grayscale and alpha planes."""
    check(type(data) is dict and set(data)=={"name","side","invert","rows"})
    label(data["name"])
    side = data["side"]
    check(type(side) is int and 1<=side<=MAX_SIDE and type(data["invert"]) is bool)
    rows = data["rows"]
    check(type(rows) is list and 1<=len(rows)<=MAX_STEPS+1)
    size = 0
    for index,row in enumerate(rows):
        check(type(row) is dict and "name" in row and "type" in row)
        label(row["name"])
        keys = {"name","type"}
        if index:
            keys.update(("blend","opacity","visible","invert"))
            check(keys<=row.keys() and type(row["blend"]) is str and row["blend"] in BLENDS)
            number(row["opacity"])
            check(type(row["visible"]) is bool and type(row["invert"]) is bool)
        kind = row["type"]
        if kind=="paint":
            keys.add("alpha")
            check(type(row.get("alpha")) is bool and (index or not row["alpha"]))
            size += side * side * (2 if row["alpha"] else 1)
        elif kind=="solid":
            keys.add("value")
            number(row.get("value"))
        elif kind=="pattern":
            keys.add("recipe")
            recipe(row.get("recipe"))
        elif kind=="levels" and index:
            keys.update(LEVELS)
            for name in LEVELS:
                number(row.get(name),.01 if name=="gamma" else 0,20 if name=="gamma" else 1)
        else:
            raise ValueError("Unknown smart mask effect")
        check(set(row)==keys)
    if size>MAX_RAW:
        raise ValueError("Mask images exceed 128 MiB. Save fewer steps or use a smaller mask")
    return size


def encode(data,planes):
    expected = validate(data)
    header = json.dumps(data,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode("utf-8")
    check(len(header)<=MAX_HEADER)
    payload = bytearray(MAGIC+struct.pack("<I",len(header))+header)
    compressor = zlib.compressobj(4)
    if isinstance(planes,(bytes,bytearray,memoryview)):
        planes = [planes]
    for plane in planes:
        expected -= len(plane)
        check(expected>=0)
        payload.extend(compressor.compress(plane))
        if len(payload)>MAX_FILE:
            raise ValueError("Compressed mask exceeds 64 MiB")
    check(expected==0)
    payload.extend(compressor.flush())
    if len(payload)>MAX_FILE:
        raise ValueError("Compressed mask exceeds 64 MiB")
    return payload


def decode(payload):
    check(12<=len(payload)<=MAX_FILE and payload.startswith(MAGIC))
    n = struct.unpack_from("<I",payload,8)[0]
    check(0<n<=MAX_HEADER and 12+n<len(payload))
    try:
        data = json.loads(payload[12:12+n].decode("utf-8"))
        size = validate(data)
        reader = zlib.decompressobj()
        planes = reader.decompress(memoryview(payload)[12+n:],size+1)
        check(len(planes)==size and reader.eof and not reader.unused_data and not reader.unconsumed_tail)
    except (UnicodeError,RecursionError,zlib.error,OverflowError,ValueError) as exc:
        raise ValueError("Cannot read this smart mask. Check the file and its version") from exc
    return data,planes


def read(path):
    with open(path,"rb") as src:
        payload = src.read(MAX_FILE+1)
    if len(payload)>MAX_FILE:
        raise ValueError("Choose a .sbmask file up to 64 MiB")
    data,planes = decode(payload)
    return payload,data,planes
