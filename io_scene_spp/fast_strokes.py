"""Batch brush dabs into a local CPU sampler when the Windows build includes one."""
from contextlib import contextmanager
from itertools import islice
import math

import numpy as np

from . import fast_cache

BATCH = 256


@contextmanager
def engine():
    """Keep the library in use only during a single mask or channel replay."""
    lib = fast_cache.library()
    if lib is None:
        yield None
        return
    try:
        import ctypes as c
        batch = getattr(lib,"spp_dabs_v1",None)
        if batch is None:
            yield None
            return
        ptr,num = c.c_void_p,c.c_size_t
        batch.argtypes = (ptr,num,num,ptr,num,c.c_int,c.c_double,c.c_double,c.c_double,
                          ptr,num,ptr,num,num,num)
        batch.restype = c.c_int
        def raster(out,stream,tip,ink,image):
            if not batch:
                raise RuntimeError("The stroke sampler is no longer active")
            return apply(batch,out,stream,tip,ink,image)
        yield raster
    finally:
        batch = None
        fast_cache.release(lib)


def apply(call,out,stream,tip,ink,image):
    if (out.dtype!=np.float32 or not out.flags.c_contiguous or not out.flags.writeable or
            not out.flags.aligned or out.shape!=(len(out),len(out),4) or not 0<len(out)<=8192):
        raise ValueError("Use a square float RGBA paint canvas")
    color = np.require(ink,dtype=np.float32,requirements=["C","A"])
    if color.shape!=(4,) or np.shares_memory(out,color):
        raise ValueError("Expected an independent RGBA color")
    kind = {"CONE":1,"BOX":2,"BITMAP":3}.get(tip["kind"],0)
    mask = None
    iw = ih = length = 0
    if image is not None:
        mask = np.require(image,dtype=np.float32,requirements=["C","A"])
        if mask.ndim!=2 or not 0<min(mask.shape)<=max(mask.shape)<=8192 or np.shares_memory(mask,out):
            raise ValueError("Invalid brush tip")
        ih,iw = mask.shape
        length = mask.size
    ax,ay = tip["axes"]
    hard = min(1.,max(0.,float(tip["hard"])))
    emitted = 0
    it = iter(stream)
    while True:
        items = [(x,y,r,opacity,math.cos(angle),math.sin(angle))
                 for x,y,r,opacity,angle in islice(it,BATCH)]
        if not items:
            return emitted
        dabs = np.asarray(items,dtype=np.float64,order="C")
        if dabs.shape!=(len(items),6):
            raise ValueError("Expected scalar brush controls")
        ok = call(out.ctypes.data,out.size,len(out),color.ctypes.data,color.size,
                  kind,hard,ax,ay,dabs.ctypes.data,dabs.size,
                  mask.ctypes.data if mask is not None else None,length,iw,ih)
        if not ok:
            raise ValueError("Invalid brush stroke")
        emitted += len(items)
