"""Create portable, private comparison inputs for a trusted Painter installation."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
from struct import pack
from zlib import compress, crc32

import numpy as np


def write_png(path,pixels):
    """Lossless 8-bit test input. Blender array rows start at the bottom."""
    def chunk(tag,data):
        return pack(">I",len(data))+tag+data+pack(">I",crc32(tag+data))
    pixels = np.rint(np.clip(pixels,0,1)*255).astype(np.uint8)
    h,w = pixels.shape[:2]
    count = pixels.shape[2] if pixels.ndim==3 else 1
    header = pack(">IIBBBBB",w,h,8,{1:0,3:2,4:6}[count],0,0,0)
    scan = b"".join(b"\0"+r.tobytes() for r in pixels[::-1])
    with path.open("xb") as f:
        f.write(b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",header)+chunk(b"IDAT",compress(scan))+chunk(b"IEND",b""))


def fingerprint(path):
    h = sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(2**20),b""):
            h.update(block)
    return h.hexdigest()


def save_case(parent,source,blender,name,uid,paint,mask,expected):
    case = Path(parent)/fingerprint(source)
    case.mkdir(parents=True,exist_ok=False)
    for src,dest in ((source,"source.spp"),(blender,"blender.spp")):
        with src.open("rb") as i,(case/dest).open("xb") as o:
            shutil.copyfileobj(i,o,length=2**20)
    write_png(case/"stamp.png",paint)
    write_png(case/"mask.png",mask[:,:,0])
    write_png(case/"expected.png",expected)
    files = {p.name:fingerprint(p) for p in case.iterdir()}
    assert files["source.spp"]==case.name
    info = {"set":name,"uid":str(uid),"layer":"Round trip • Paint","sha256":files}
    with (case/"case.json").open("x",encoding="utf8") as f:
        json.dump(info,f,ensure_ascii=False,indent=2)
    print("CASE",case.name,flush=True)
    return case
