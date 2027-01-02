"""Painter's Assimp-derived binary scene format. See docs/format.md."""
from dataclasses import dataclass, field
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
    color_sets: dict = field(default_factory=dict,kw_only=True)
    basis: tuple = field(default=(),kw_only=True)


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
        basis = (self.vectors(),self.vectors()) if flags & 4 else ()
        colors = {}
        for i in range(8):
            if flags & (0x10000 << i):
                colors[i] = self.vectors(4)
        uv_sets = []
        for i in range(8):
            if flags & (0x100 << i):
                self.u32()  # Assimp UV dimensions, stored as triples regardless
                uv_sets.append(self.vectors()[:,:2])
        if any(len(a)!=len(vertices) for a in (*uv_sets,*basis,*colors.values())) or (
                normals is not None and len(normals)!=len(vertices)):
            raise ValueError("Inconsistent mesh attribute lengths")
        n = self.u32()
        faces = np.frombuffer(self.take(n*20), dtype="<u4").reshape(n,5)
        tri = faces[:,2:]
        if (self.u32() != 0 or self.pos != len(self.data) or n == 0 or np.any(faces[:,1]!=3)
                or tri.max() >= len(vertices) or np.any(tri==np.roll(tri,1,axis=1))):
            raise ValueError(f"Invalid or unsupported mesh faces in {name}")
        return Surface(name,mat,vertices,normals,uv_sets,tri,faces[:,0],color_sets=colors,basis=basis)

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


def normalization(data):
    """Optional pre-normalization center and half-extent on the Assimp root node."""
    r = Reader(memoryview(data),524).record()
    r.string()
    r.take(64)
    children,meshes = r.u32(),r.u32()
    if children>10000 or meshes>10000 or r.u32()!=meshes:
        return
    r.take(meshes*4)
    if r.u32()!=children:
        return
    for _ in range(children):
        r.record()
    if r.take(2)!=b"\x01\0":
        return
    count = r.u32()
    if not 2<=count<=64:
        return
    keys = [r.string() for _ in range(count)]
    if len(set(keys))!=count or r.u32()!=count:
        return
    center = radius = None
    for key in keys:
        kind = r.u32()
        size = {1:4,3:4,5:12,6:64}.get(kind)
        if size is None:
            return
        raw = r.take(size)
        if key=="ALG_PRE_NORMALIZATION_CENTER" and kind==5:
            center = struct.unpack("<3f",raw)
        if key=="ALG_PRE_NORMALIZATION_RADIUS" and kind==3:
            radius, = struct.unpack("<f",raw)
    if center is not None and radius is not None and 1.e-10<radius<1.e10 and all(
            abs(k)<1.e12 for k in center):
        # The Blender-space translation of the Assimp Y-up model.
        return (center[0],-center[2],center[1]),radius
