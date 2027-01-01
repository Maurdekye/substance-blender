"""Test the smart mask schema, strict bounds, resize and original shelf swatches."""
from pathlib import Path
import copy
import json
import struct
import sys
import zlib

import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from io_scene_spp import mask_file as codec, mask_presets as presets


def bad(data,planes=b""):
    header = json.dumps(data).encode()
    return codec.MAGIC + struct.pack("<I",len(header))+header+zlib.compress(planes)


def reject(payload):
    try:
        codec.decode(payload)
    except ValueError:
        return
    raise AssertionError("Accepted invalid data")


chips = set()
for key,data in presets.STOCK.items():
    payload = codec.encode(data,[])
    assert codec.decode(payload)==(data,b"")
    assert codec.encode(*codec.decode(payload))==payload
    preview = presets.preview(key)
    assert preview.shape==(112,112,4) and np.isfinite(preview).all()
    assert 0<=preview.min() and preview.max()<=1 and preview[:,:,0].max()>.25
    chips.add(preview.tobytes())
    reject(payload+b"trailing")
    reject(payload[:11])
    reject(payload[:-1])
    reject(payload[:6]+b"\x02"+payload[7:])
    reject(bad(data,b"x"*1000000))

assert len(chips)==len(presets.STOCK)
base = {"type":"paint","alpha":False,"name":"Base"}
data = dict(name="Test é",rows=[base,presets.row("Ink","paint","MIX",alpha=True)],side=19,invert=True)
planes = np.random.default_rng(5).integers(0,256,(19,19,3),np.uint8).tobytes()
payload = codec.encode(data,[planes[:19**2],planes[19**2:]])
assert codec.decode(payload)==(data,planes)
assert len(presets.thumb(data,planes))==112**2
for step,pix in presets.inputs(data,planes):
    for size in (5,19,32,128,256):
        out = presets.resize(pix,size)
        assert out.shape==(size,size,pix.shape[-1])
        assert np.all(np.isfinite(out)) and out.min()>=0 and out.max()<=255.001
        if size==19:
            assert np.array_equal(out,pix)
for patch in (dict(side=4097),dict(side=0),dict(side=True),dict(rows=[]),dict(rows=[base]*130),
              dict(invert=1),dict(name=""),dict(name="\0bad"),dict(name="a"*513),dict(extra=1)):
    reject(bad({**data,**patch},planes))
for patch in (dict(type="link"),dict(type=[]),dict(type="levels"),dict(blend="none"),
              dict(blend=[]),dict(opacity=float("nan")),dict(opacity=3.),dict(anchor="x"),
              dict(image="fake.png"),dict(visible=0),dict(alpha=1),dict(name=["a"])):
    d = copy.deepcopy(data)
    d["rows"][1].update(patch)
    reject(bad(d,planes))
for patch in (dict(kind="MISSING"),dict(angle=float("inf")),dict(seed=-1),dict(radius=-2),
              dict(invert_source="False"),dict(file="secret")):
    d = copy.deepcopy(presets.STOCK["STITCH"])
    d["rows"][1]["recipe"].update(patch)
    reject(bad(d))
reject(bad({**data,"side":4096,"rows":[base]+data["rows"][1:]*5}))
reject(bad(data,planes[:-1]))
reject(bad(data,planes+b"0"))
reject(codec.MAGIC + struct.pack("<I",1)+b"[\0\0")
print("PASS",len(chips),"unique smart swatches, schema, exact payload size, corruption and resize")
