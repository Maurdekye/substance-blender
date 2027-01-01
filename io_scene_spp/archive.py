"""Minimal read-only HDF5 subset for Painter, based on the HDF Group file format spec.
Only v0 superblocks, symbol tables, 1D byte data and v3 layouts. Never follows links.
"""
import mmap
import struct
from contextlib import contextmanager


@contextmanager
def open_project(path):
    with open(path, "rb") as f:
        if f.read(8) != b"\x89HDF\r\n\x1a\n":
            raise ValueError("Not an HDF5 Painter project")
        with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as buf:
            yield Archive(buf)


class Archive:
    def __init__(self, buf):
        self.buf = buf
        self.steps = 500_000
        if self.read(8, 1) != b"\0" or self.read(13, 2) != b"\x08\x08" or self.u64(24):
            raise ValueError("Unsupported HDF5 superblock")
        if self.u64(40) > len(buf):
            raise ValueError("Truncated HDF5 file")
        self.root = self.u64(64)

    def read(self, pos, size):
        if pos < 0 or size < 0 or pos + size > len(self.buf):
            raise ValueError("HDF5 record outside file")
        return self.buf[pos:pos+size]

    def u64(self, pos):
        return int.from_bytes(self.read(pos, 8), "little")

    def step(self):
        self.steps -= 1
        if self.steps < 0:
            raise ValueError("Excessive HDF5 structure")

    def messages(self, addr):
        version, count, size = struct.unpack("<BxH4xI", self.read(addr, 12))
        if version != 1:
            raise ValueError("Unsupported HDF5 object header")
        pending = [(addr+16, size)]
        while pending:
            pos, size = pending.pop()
            end = pos + size
            while pos < end:
                self.step()
                tag, size, flags = struct.unpack("<HHB", self.read(pos, 5))
                pos += 8
                if count == 0 or pos+size > end or flags & 2:
                    raise ValueError("Invalid or shared HDF5 message")
                count -= 1
                if tag == 16:
                    pending.append(struct.unpack("<QQ", self.read(pos, size)))
                elif tag:
                    yield tag, self.read(pos, size)
                pos += size
        if count:
            raise ValueError("Incomplete object header")

    def leaves(self, tree, kind, depth=0):
        self.step()
        magic, node_type, level, count = struct.unpack("<4sBBH", self.read(tree, 8))
        if magic != b"TREE" or node_type != kind or depth > 16:
            raise ValueError("Invalid HDF5 tree")
        key_size = 24 if kind else 8
        for i in range(count):
            self.step()
            key = tree + 24 + i*(key_size+8)
            child = self.u64(key+key_size)
            if level:
                yield from self.leaves(child, kind, depth+1)
            else:
                yield key, child

    def group(self, addr, strict=False):
        table = dict(self.messages(addr)).get(17)
        if table is None:
            raise ValueError("Expected an HDF5 symbol table")
        tree, heap = struct.unpack("<QQ", table)
        if self.read(heap, 4) != b"HEAP":
            raise ValueError("Invalid HDF5 heap")
        length, start = self.u64(heap+8), self.u64(heap+24)
        result = {}
        for _, node in self.leaves(tree, 0):
            magic, count = struct.unpack("<4s2xH", self.read(node, 8))
            if magic != b"SNOD":
                raise ValueError("Invalid HDF5 symbol node")
            for j in range(count):
                self.step()
                offset, obj, cache = struct.unpack("<QQI", self.read(node+8+40*j, 20))
                if cache not in (0, 1):
                    if strict:
                        raise ValueError("Cannot export groups containing links")
                    continue
                pos = start + offset
                end = self.buf.find(b"\0", pos, min(pos+4096, start+length))
                if end < 0:
                    raise ValueError("Invalid HDF5 symbol")
                name = self.read(pos, end-pos).decode("utf-8")
                if name in result:
                    raise ValueError("Duplicate HDF5 symbol")
                result[name] = obj
        return result

    def dataset(self, addr, limit=256*1024*1024):
        msgs = dict(self.messages(addr))
        shape, layout = msgs[1], msgs[8]
        if (shape[:2] != b"\x01\x01" or layout[0] != 3 or
                11 in msgs or 7 in msgs or msgs[3][4:8] != b"\x01\0\0\0"):
            raise ValueError("Unsupported HDF5 dataset")
        n, = struct.unpack_from("<Q", shape, 8)
        if n > limit:
            raise ValueError("Dataset exceeds import budget")
        if n == 0:
            return b""
        if layout[1] == 1:
            pos, length = struct.unpack_from("<QQ", layout, 2)
            if length != n:
                raise ValueError("Wrong contiguous length")
            return self.read(pos, n)
        if layout[1:3] != b"\x02\x02":
            raise ValueError("Unsupported HDF5 layout")
        tree, chunk, width = struct.unpack_from("<QII", layout, 3)
        if not chunk or width != 1:
            raise ValueError("Invalid HDF5 chunk size")
        out = bytearray(n)
        filled = 0
        for key, pos in self.leaves(tree, 1):
            length, flags, offset, extra = struct.unpack("<IIQQ", self.read(key, 24))
            if offset != filled or length != chunk or flags or extra or offset >= n:
                raise ValueError("Unexpected HDF5 chunk")
            filled = min(n, offset+length)
            out[offset:filled] = self.read(pos, filled-offset)
        if filled != n:
            raise ValueError("Missing HDF5 chunks")
        return out
