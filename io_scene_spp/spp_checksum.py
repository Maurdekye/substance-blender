"""The non-cryptographic MurmurHash3 x64/128 checksum used on Painter datasets.

Implements Austin Appleby's public-domain algorithm. The HDF5 attribute holds
two unsigned 64-bit words. It is a consistency check, not authentication.
"""
from struct import Struct

_U64 = (1 << 64) - 1
_BLOCK = Struct("<QQ")
_C = 0x87c37b91114253d5
_D = 0x4cf5ad432745937f


def _final(x):
    x = ((x ^ (x>>33)) * 0xff51afd7ed558ccd) & _U64
    x = ((x ^ (x>>33)) * 0xc4ceb9fe1a85ec53) & _U64
    return x ^ (x>>33)


def checksum(data):
    size = len(data)
    if not size:
        return 0,0
    memory = memoryview(data)
    rest = size & 15
    tail = size-rest
    mask = _U64
    h = k = 0xf13a0239
    a,b = _C,_D
    for x,y in _BLOCK.iter_unpack(memory[:tail]):
        x = (x*a)&mask
        h ^= (((x<<31)|(x>>33))*b)&mask
        h = (((((h<<27)&mask)|(h>>37))+k)*5 + 0x52dce729)&mask
        y = (y*b)&mask
        k ^= (((y<<33)|(y>>31))*a)&mask
        k = (((((k<<31)&mask)|(k>>33))+h)*5 + 0x38495ab5)&mask
    if rest:
        x = int.from_bytes(memory[tail:tail+8],"little")*a&mask
        y = int.from_bytes(memory[tail+8:],"little")*b&mask
        h ^= (((x<<31)|(x>>33))*b)&mask
        k ^= (((y<<33)|(y>>31))*a)&mask
    h = ((h^size)+(k^size))&mask
    k = ((k^size)+h)&mask
    h,k = _final(h),_final(k)
    return (h+k)&mask, (h+2*k)&mask
