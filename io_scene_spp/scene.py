"""Painter's Assimp-derived binary scene format. See docs/format.md."""
from dataclasses import dataclass
import struct

import numpy as np


@dataclass
class Surface:
    name: str
    material: int
    vertices: np.ndarray
    normals: object
    uv_sets: list
    triangles: np.ndarray
    polygon_starts: object = None


@dataclass
class Material:
    name: str
    uid: int
    diffuse: tuple


class Reader:
    def __init__(self, data, pos=0):
        self.data, self.pos = data, pos

    def take(self, n):
        start = self.pos
        self.pos += n
        if self.pos > len(self.data):
            raise ValueError("Truncated scene record")
        return self.data[start:self.pos]

    def u32(self):
        return int.from_bytes(self.take(4), "little")

    def record(self):
        length = int.from_bytes(self.take(8), "little")
        if length < 8:
            raise ValueError("Bad scene record length")
        return Reader(self.take(length-8))

    def string(self):
        length = self.u32()
        if length > 65536:
            raise ValueError("Oversized scene name")
        return bytes(self.take(length)).decode("utf-8","replace")

    def vectors(self, size=3):
        n = self.u32()
        arr = np.frombuffer(self.take(n*size*4), dtype="<f4").reshape(n,size)
        if not np.isfinite(arr).all():
            raise ValueError("Non-finite scene coordinates")
        return arr

    def surface(self):
        name = self.string()
        primitive, mat, flags = self.u32(), self.u32(), self.u32()
        if primitive != 4 or not flags & 1:
            raise ValueError("Expected a triangulated mesh with positions")
        vertices = self.vectors()
        normals = self.vectors() if flags & 2 else None
        if flags & 4:
            self.vectors()
            self.vectors()
        for i in range(8):
            if flags & (0x10000 << i):
                self.vectors(4)
        uv_sets = []
        for i in range(8):
            if flags & (0x100 << i):
                self.u32()  # Assimp UV dimensions, stored as triples regardless
                uv_sets.append(self.vectors()[:,:2])
        if any(len(uv)!=len(vertices) for uv in uv_sets) or (
                normals is not None and len(normals)!=len(vertices)):
            raise ValueError("Inconsistent mesh attribute lengths")
        n = self.u32()
        faces = np.frombuffer(self.take(n*20), dtype="<u4").reshape(n,5)
        tri = faces[:,2:]
        if (self.u32() != 0 or self.pos != len(self.data) or n == 0 or np.any(faces[:,1]!=3)
                or tri.max() >= len(vertices) or np.any(tri==np.roll(tri,1,axis=1))):
            raise ValueError(f"Invalid or unsupported mesh faces in {name}")
        return Surface(name,mat,vertices,normals,uv_sets,tri,faces[:,0])

    def material(self):
        props = {}
        for _ in range(self.u32()):
            prop = self.record()
            name = prop.string()
            prop.take(12)
            props[name] = prop.take(prop.u32())
        label = Reader(props["?mat.name"]).string()
        uid, = struct.unpack("<Q",props["$mat.uid"])
        diffuse = struct.unpack("<fff",props["$clr.diffuse"]) if "$clr.diffuse" in props else (0.8,)*3
        return Material(label,uid,diffuse)


def scene(data):
    if not data.startswith(b"ASSIMP.binary-dump"):
        raise ValueError("Unknown embedded model format")
    r = Reader(memoryview(data),524)
    r.record()  # Node hierarchy. Positions are already in Painter model space.
    count = r.u32()
    if not 1 <= count <= 10000:
        raise ValueError("Unsupported mesh count")
    surfaces = []
    for _ in range(count):
        surfaces.append(r.record().surface())
    count = r.u32()
    if not 1 <= count <= 4096:
        raise ValueError("Unsupported material count")
    materials = [r.record().material() for _ in range(count)]
    if any(s.material>=count for s in surfaces):
        raise ValueError("Missing mesh material")
    return surfaces, materials
