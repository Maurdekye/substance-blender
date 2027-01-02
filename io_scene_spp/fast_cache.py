"""Optional accelerator for Painter textures and strokes on Windows x64."""
from hashlib import sha256
from pathlib import Path
import struct
import sys

DIGEST = ""  # Filled only in the optional Windows x64 archive.
NAME = "spp_lz4.dll"
_FAILED = False


def library():
    """Load one checked build, or request the portable path."""
    global _FAILED
    if not DIGEST or _FAILED or sys.platform!="win32" or struct.calcsize("P")!=8:
        return None
    try:
        import ctypes as c
        filename = Path(__file__).resolve().parent/"native"/NAME
        if not filename.is_file() or filename.stat().st_size>2*1024*1024:
            _FAILED = True
            return None
        if sha256(filename.read_bytes()).hexdigest()!=DIGEST:
            _FAILED = True
            return None
        return c.CDLL(str(filename),winmode=0x800)  # dependency search restricted to System32
    except (OSError,ImportError):
        _FAILED = True
        return None


def release(module):
    # Keep the add-on replaceable during the same Blender session.
    import _ctypes
    _ctypes.FreeLibrary(module._handle)


def read(source,size):
    global _FAILED
    module = library()
    if module is None:
        return None
    try:
        import ctypes as c
        if type(size) is not int or not 0<size<=512*1024*1024:
            raise ValueError("Unexpected texture size")
        unpack = getattr(module,"spp_lz4_block_v1",None)
        if unpack is None:
            _FAILED = True
            return None
        unpack.argtypes = (c.c_char_p,c.c_size_t,c.c_void_p,c.c_size_t)
        unpack.restype = c.c_int
        # Accept bytes and read-only memoryview slices without relying on
        # NumPy buffer layout. The C entry point takes an explicit length.
        data = bytes(source)
        dest = bytearray(size)
        buf = (c.c_ubyte*size).from_buffer(dest)
        ok = unpack(data,len(data),buf,size)
        if not ok:
            raise ValueError("Invalid compressed texture")
        return dest
    finally:
        release(module)
