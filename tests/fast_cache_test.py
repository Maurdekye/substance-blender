"""Functional comparison for the portable and optional texture readers."""
from pathlib import Path
import sys

import numpy as np
root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from io_scene_spp import fast_cache as fast, spp_assets, textures


def validate(source,expected):
    size = len(expected)
    assert textures.lz4_python(source,size)==expected
    assert textures.lz4(memoryview(source),size)==expected
    if fast.DIGEST:
        assert fast.read(memoryview(source),size)==expected


validate(b"\x50paint",b"paint")
validate(b"\x15a\x01\x00\x50hello",b"a"*10+b"hello")
validate(b"\x3fabc\x03\x00\x05\x50final",b"abc"*9+b"final")
validate(b"\x4ffilm\x04\x00\xff\x00\x50final",b"film"*69+b"fi"+b"final")
for size in (15,269,270,525,4095,65536,1048576):
    literal = bytes((size%255,))*size
    n = size-15
    prefix = b"\xf0"+b"\xff"*(n//255)+bytes((n%255,))
    validate(prefix+literal,literal)
rng = np.random.default_rng(439)
for dtype in (np.uint8,np.uint16,np.float16,np.float32):
    for channels in (1,2,4):
        raw = rng.random((256,320,channels),dtype=np.float32)
        data = (raw*255).astype(dtype)
        data[:96,:,:] = 0
        data[175:202] = data[0,0]
        data[-1] = data[129,35]
        validate(spp_assets.compress(data),data.tobytes())
if fast.DIGEST:
    import platform
    if sys.platform=="win32" and platform.machine().upper() in {"AMD64","X86_64"}:
        assert not fast._FAILED
    # Invalid or incomplete blocks are never returned as image data.
    for block,size in ((b"",3),(b"\x30xy",3),(b"\x10x\x00\x00",5),
                       (b"\xf0",1),(b"\x10x\x01",5),(b"\x40abcd",3),
                       (b"\x20aa\x05\x00",6),(b"\x1fx\x01\x00",20)):
        try:
            fast.read(block,size)
        except ValueError:
            continue
        raise AssertionError("Incomplete texture accepted")
    # An incomplete upgrade, missing DLL or digest mismatch must fall back
    # to the same portable reader without preventing access to the file.
    original = fast.DIGEST
    try:
        fast.DIGEST = "0"*64
        assert fast.read(prefix+literal,len(literal)) is None and fast._FAILED
        assert textures.lz4(prefix+literal,len(literal))==literal
    finally:
        fast.DIGEST = original
        fast._FAILED = False
print("PASS texture reader, extension counts, overlapping runs and real encoded blocks")
