"""Write the HDF5 subset used by supported Painter projects.

The HDF Group's File Format Specification, version 3, describes the
superblock, symbol tables, v1 object headers and the two kinds of B-tree.
No installed HDF5 library is needed. Only ordinary local byte datasets are
accepted. Unknown structures cause a refusal before the result is published.
"""
from dataclasses import dataclass
import os
from pathlib import Path
from struct import pack
from tempfile import NamedTemporaryFile
import time

from .archive import open_project
from .spp_checksum import checksum

_NONE = (1 << 64) - 1
_CHUNK = 65536
_BYTE = bytes.fromhex("100100000100000000000800")
_UINT64 = bytes.fromhex("100100000800000000004000")
_SHAPE = bytes((1,1,1,0,0,0,0,0))
_MAGIC = b"\x89HDF\r\n\x1a\n"


def padded(data):
    return data + bytes(-len(data)%8)


def attribute(name,dtype,n):
    key = name.encode("ascii")+b"\0"
    return (pack("<BBHHH",1,0,len(key),len(dtype),24)+padded(key)+padded(dtype)+
            _SHAPE+pack("<QQ",n,n))


_MARKER = attribute("m3_x64_128",_UINT64,2)
_SANITY = attribute("sanity_flags",_BYTE,1)+bytes(8)


@dataclass(frozen=True)
class Source:
    addr: int
    digest: bytes
    timestamp: bytes
    chunked: bool


@dataclass(frozen=True)
class New:
    data: object
    chunked: bool = False


def contents(archive):
    """Read only metadata. Copy large payloads one at a time in write_tree."""
    visited = set()

    def read(addr,depth):
        if depth>32 or addr in visited:
            raise ValueError("Linked or overly nested groups cannot be saved")
        visited.add(addr)
        entries = list(archive.messages(addr))
        messages = dict(entries)
        if len(entries)!=len(messages):
            raise ValueError("Unexpected repeated HDF5 messages")
        if 17 in messages:
            expected = {17} if depth else {17,12}
            if set(messages)!=expected or (not depth and messages[12]!=_SANITY):
                raise ValueError("Unsupported project group attributes or status")
            return {name:read(child,depth+1)
                    for name,child in archive.group(addr,strict=True).items()}
        if (set(messages)!={1,3,5,8,12,18} or messages[3]!=padded(_BYTE) or
                len(messages[12])!=len(_MARKER)+16 or messages[12][:-16]!=_MARKER or
                messages[1][:8]!=_SHAPE or len(messages[18])!=8):
            raise ValueError("Unsupported project dataset attributes")
        layout = messages[8]
        if layout[:2] not in (b"\x03\x01",b"\x03\x02"):
            raise ValueError("Cannot write this project dataset layout")
        return Source(addr,messages[12][-16:],messages[18],layout[1]==2)
    return read(archive.root,0)


def message(tag,data,fixed=False):
    data = padded(data)
    return pack("<HHB3x",tag,len(data),int(fixed))+data


def object_header(*messages):
    body = b"".join(messages)
    return pack("<BxHII4x",1,len(messages),1,len(body))+body


def groups(n,capacity):
    """Distribute the entries so that non-root nodes stay at least half full."""
    nodes = max(1,(n+capacity-1)//capacity)
    for j in range(nodes):
        yield j*n//nodes,(j+1)*n//nodes


class Builder:
    def __init__(self,stream,archive):
        self.stream = stream
        self.archive = archive
        self.modified = pack("<II",1,int(time.time()))
        self.written = 0

    def put(self,data):
        address = self.stream.tell()
        self.stream.write(data)
        return address

    def tree(self,kind,keys,children):
        """One more boundary key than child. Link siblings at every level."""
        capacity = 64 if kind else 32
        width = 24 if kind else 8
        size = 24+capacity*(8+width)+width
        level = 0
        while True:
            first = self.stream.tell()
            slices = list(groups(len(children),capacity))
            refs = []
            upper = [keys[0]]
            for j,(lo,hi) in enumerate(slices):
                left = first+(j-1)*size if j else _NONE
                right = first+(j+1)*size if j+1<len(slices) else _NONE
                node = bytearray(pack("<4sBBHQQ",b"TREE",kind,level,hi-lo,left,right))
                node.extend(keys[lo])
                for i in range(lo,hi):
                    node.extend(pack("<Q",children[i]))
                    node.extend(keys[i+1])
                refs.append(self.put(node.ljust(size,b"\0")))
                upper.append(keys[hi])
            if len(refs)==1:
                return refs[0]
            children,keys = refs,upper
            level += 1

    def dataset(self,entry):
        if isinstance(entry,Source):
            data = self.archive.dataset(entry.addr,512*1024*1024)
            stamp = entry.timestamp
            check = entry.digest
            self.written += len(data)
            if self.written>len(self.archive.buf):
                raise ValueError("Overlapping project dataset sizes")
        elif isinstance(entry,New):
            data = entry.data
            stamp = self.modified
            check = pack(">QQ",*checksum(data))
        else:
            raise TypeError("Expected a project byte dataset")
        n = len(data)
        chunked = entry.chunked
        if chunked:
            keys,addresses = [],[]
            for offset in range(0,n,_CHUNK):
                keys.append(pack("<IIQQ",_CHUNK,0,offset,0))
                block = data[offset:offset+_CHUNK]
                addresses.append(self.put(block.ljust(_CHUNK,b"\0")))
            keys.append(pack("<IIQQ",0,0,len(addresses)*_CHUNK,1))
            tree = self.tree(1,keys,addresses) if addresses else _NONE
            layout = pack("<BBBQII",3,2,2,tree,_CHUNK,1)
        else:
            address = self.put(data) if n else _NONE
            layout = pack("<BBQQ",3,1,address,n)
        addr = self.put(object_header(
            message(1,_SHAPE+pack("<QQ",n,_NONE if chunked else n)),
            message(3,_BYTE,True),
            message(5,bytes((2,3 if chunked else 2,2,1)),True),
            message(8,layout),
            message(18,stamp),
            message(12,_MARKER+check)))
        return addr,0,0,0

    def group(self,entries,root=False):
        if len(entries)>65536:
            raise ValueError("Excessive group size")
        names = bytearray(8)
        table = []
        for key in sorted(entries):
            if not key or len(key.encode("utf8"))>4095 or "/" in key or "\0" in key or key in (".",".."):
                raise ValueError("Invalid HDF5 entry name")
            value = entries[key]
            ptr = self.group(value) if isinstance(value,dict) else self.dataset(value)
            table.append((len(names),ptr))
            names.extend(padded(key.encode("utf8")+b"\0"))
        # Local heap starts with the empty string. One free block follows.
        end = len(names)
        names.extend(pack("<QQ16x",1,32))
        heap = self.stream.tell()
        self.put(pack("<4s4xQQQ",b"HEAP",len(names),end,heap+32))
        self.put(names)
        keys = [pack("<Q",0)]
        children = []
        if table:
            for lo,hi in groups(len(table),8):
                node = bytearray(pack("<4sBxH",b"SNOD",1,hi-lo))
                for off,ptr in table[lo:hi]:
                    node.extend(pack("<QQI4xQQ",off,*ptr))
                children.append(self.put(node.ljust(328,b"\0")))
                keys.append(pack("<Q",table[hi-1][0]))
        branch = self.tree(0,keys,children)
        messages = [message(17,pack("<QQ",branch,heap))]
        if root:
            messages.append(message(12,_SANITY))
        addr = self.put(object_header(*messages))
        return addr,1,branch,heap

    def write_tree(self,root):
        self.put(bytes(96))
        ptr = self.group(root,True)
        length = self.stream.tell()
        self.stream.seek(0)
        self.put(_MAGIC+pack("<5xBBxHHIQQQQ",8,8,4,16,0,0,_NONE,length,_NONE))
        self.put(pack("<QQI4xQQ",0,*ptr))
        self.stream.seek(length)


def save_copy(source,output,write,verify):
    """Publish a verified new file in the chosen directory without replacing anything."""
    output = Path(output)
    if output.suffix.lower()!=".spp" or (source is not None and Path(source).resolve()==output.resolve()):
        raise ValueError("Choose a new .spp file")
    if output.exists():
        raise FileExistsError("Choose a new name. Existing projects are never overwritten")
    tmp = None
    try:
        with NamedTemporaryFile(prefix=".spp-",suffix=".tmp",dir=output.parent,delete=False) as stream:
            tmp = Path(stream.name)
            write(stream)
            stream.flush()
            os.fsync(stream.fileno())
        with open_project(tmp) as result:
            verify(result)
        if os.name=="nt":
            # Windows rename fails if the target appeared during export.
            os.rename(tmp,output)
            tmp = None
        else:
            os.link(tmp,output)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
