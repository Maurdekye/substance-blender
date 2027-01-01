"""Round-trip known fixed-width records and compare cached previews to a box filter."""
from pathlib import Path
import struct
import sys

import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from io_scene_spp import document, graph, textures


def rejected(fn, *args):
    try:
        fn(*args)
    except (ValueError, IndexError, struct.error):
        return
    raise AssertionError("Unexpected success")


def compare(name, fields, payload, count):
    fast = document.Document(payload)
    slow = document.Document(payload)
    fast.version = slow.version = 1
    assert fast.records((name,fields),count,1) == [slow.fields(name,fields,1) for _ in range(count)]
    assert fast.pos == slow.pos == len(payload) and fast.budget == slow.budget
    rejected(document.Document(payload[:-1]).records,(name,fields),count,1)
    rejected(document.Document(payload).records,(name,fields),count,101)


compare("DataStrokeKey", [("position",2),("time",1),("type",9)],
        struct.pack("<3fi",.25,.75,.5,-3)*17,17)
compare("DataTimelineKey", [("type",9),("value",1),("x",1)],
        struct.pack("<iff",2,.25,.5)*21,21)
compare("DataStrokeKey", [("time",1),("position",2)],
        struct.pack("<3f",1,.25,.75)*4,4)

assert textures.lz4(b"\x50hello",5) == b"hello"
assert textures.lz4(b"\x40more\x04\x00\x50again",13) == b"moremoreagain"
assert textures.lz4(b"\x26ab\x02\x00\x50again",17) == b"ab"*6+b"again"
seq = b"\x1fx\x01\x00"+b"\xff"*100+b"\x03\x50again"
n = 1+19+255*100+3
assert textures.lz4(memoryview(seq),n+5) == b"x"*n+b"again"
rejected(textures.lz4,seq,n+4)
rejected(textures.lz4,b"\x10z\x00\x00",5)
rejected(textures.lz4,b"\xf0\xff",10)
rejected(textures.lz4,b"\x30xy",3)
rejected(textures.lz4,b"\x40more",5)

rng = np.random.default_rng(81)
original = graph.packed
try:
    graph.packed = lambda name,rgba,**options: rgba
    for dtype in (np.uint8,np.float16):
        for channels in (2,4):
            data = rng.integers(0,256,(128,256,channels),dtype=np.uint8)
            if dtype == np.float16:
                data = rng.normal(size=data.shape).astype(dtype)
            for step in (2,4,8,16,32):
                shape = (128//step,step,256//step,step,channels)
                expected = data.reshape(shape).mean(axis=(1,3),dtype=np.float32)
                if dtype == np.uint8:
                    expected = np.rint(expected)
                expected = graph.convert("expected",1,expected.astype(dtype),256,False)
                actual = graph.convert("actual",1,data,256//step,False)
                assert np.array_equal(expected,actual), (dtype,channels,step)
finally:
    graph.packed = original
print("PASS point schemas, block decoding and interleaved box filter")
