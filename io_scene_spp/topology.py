"""Recover polygon boundaries in the triangulated project mesh.

In the sampled meshes, a 1 in the word before the triangle's vertex count
starts a polygon. Only join runs whose oriented edges make a single boundary.
The source triangulation stays available for camera and UV stroke replay.
"""
import numpy as np

POLYGON = ".spp_polygon"
PART = ".spp_part"


def boundary(triangles):
    """Return one oriented perimeter, or None for a non-disk or inconsistent winding."""
    edges = set()
    vertices = set()
    for a, b, c in triangles:
        for i, j in ((a, b), (b, c), (c, a)):
            if (i, j) in edges:
                return
            if (j, i) in edges:
                edges.remove((j, i))
            else:
                edges.add((i, j))
            vertices.add(i)
    if len(vertices) != len(triangles) + 2 or len(edges) != len(vertices):
        return
    following = dict(edges)
    start = triangles[0, 0]
    result = [start]
    for _ in range(len(edges) - 1):
        nxt = following.pop(result[-1], None)
        if nxt is None or nxt == start:
            return
        result.append(nxt)
    if following.get(result[-1]) == start:
        return result


def pairs(first, second):
    """Orient each quad with the recorded diagonal at vertices zero and two."""
    a = np.asarray(first)
    b = np.asarray(second)
    shared = (a[:, :, None] == b[:, None, :])
    valid = shared.sum((1, 2)) == 2
    row = np.arange(len(a))
    i = np.argmin(shared.any(axis=2), axis=1)
    j = np.argmin(shared.any(axis=1), axis=1)
    quad = np.stack((a[row, (i+2) % 3], a[row, i], a[row, (i+1) % 3], b[row, j]), axis=1)
    valid &= (quad[:, 0] == b[row, (j+1) % 3]) & (quad[:, 2] == b[row, (j+2) % 3])
    return quad, valid


def polygon_ids(triangles, markers):
    count = len(triangles)
    if (markers is None or len(markers) != count or not count or markers[0] != 1
            or not np.isin(markers, (0, 1)).all()):
        return np.arange(1, count + 1, dtype=np.int32)
    starts = np.flatnonzero(markers)
    lengths = np.diff(np.append(starts, count))
    breaks = markers.astype(np.int32, copy=True)
    ix = starts[lengths == 2]
    if ix.size:
        _, valid = pairs(triangles[ix], triangles[ix + 1])
        breaks[ix[~valid] + 1] = 1
    for k in np.flatnonzero(lengths > 2):
        a, n = starts[k], lengths[k]
        if n > 64 or boundary(triangles[a:a+n]) is None:
            breaks[a:a+n] = 1
    return breaks.cumsum(dtype=np.int32)


def layout(parts, restore=False):
    """Build Blender loop arrays without changing any shared source surfaces."""
    vertex_base = polygon_base = removed = 0
    groups, part_numbers, triangles = [], [], []
    for j, part in enumerate(parts, 1):
        tri = part.triangles
        ids = polygon_ids(tri, getattr(part, "polygon_starts", None))
        _, keep = np.unique(tri, axis=0, return_index=True)
        keep.sort()
        removed += len(tri) - len(keep)
        groups.append(ids[keep] + polygon_base)
        triangles.append(tri[keep] + vertex_base)
        part_numbers.append(np.full(len(keep), j, dtype=np.int32))
        vertex_base += len(part.vertices)
        polygon_base += len(tri)
    tri = np.concatenate(triangles).astype(np.int32)
    polygon = np.concatenate(groups)
    parts = np.concatenate(part_numbers)
    count = len(tri)
    if not restore:
        return tri.ravel(), np.arange(0, 3 * count, 3, dtype=np.int32), polygon, parts, removed
    starts = np.flatnonzero(np.r_[True, np.diff(polygon) != 0])
    lengths = np.diff(np.append(starts, count))
    # A duplicated triangle removed above may have changed a run.
    double = starts[lengths == 2]
    quad, valid = pairs(tri[double], tri[double + 1])
    double = double[valid]
    quad = quad[valid]
    sizes = np.full(count, 3, np.int32)
    sizes[double] = 4
    sizes[double+1] = 0
    larger = {}
    for k in np.flatnonzero(lengths > 2):
        a, n = starts[k], lengths[k]
        rim = boundary(tri[a:a+n])
        if rim:
            larger[a] = rim
            sizes[a] = len(rim)
            sizes[a+1:a+n] = 0
    include = sizes > 0
    offsets = sizes.cumsum(dtype=np.int32) - sizes
    loops = np.empty(int(sizes.sum()), np.int32)
    single = sizes == 3
    loops[offsets[single, None] + np.arange(3)] = tri[single]
    loops[offsets[double, None] + np.arange(4)] = quad
    for a, rim in larger.items():
        loops[offsets[a]:offsets[a]+len(rim)] = rim
    return loops, offsets[include], polygon[include], parts[include], removed


def write(mesh, name, values):
    field = mesh.attributes.new(name, "INT", "FACE")
    field.data.foreach_set("value", np.ascontiguousarray(values, dtype=np.int32))


def face_ids(mesh, slot):
    """One original face index for each of the material's loop triangles."""
    mesh.calc_loop_triangles()
    ids = np.empty(len(mesh.loop_triangles), np.int32)
    mesh.loop_triangles.foreach_get("polygon_index", ids)
    slots = np.empty(len(mesh.polygons), np.int32)
    mesh.polygons.foreach_get("material_index", slots)
    return ids[slots[ids] == slot]


def labels(mesh, faces, name):
    attr = mesh.attributes.get(name)
    if not attr or attr.domain != "FACE" or attr.data_type != "INT":
        return faces + 1 if name == POLYGON else None
    values = np.empty(len(mesh.polygons), np.int32)
    attr.data.foreach_get("value", values)
    values = values[faces]
    # New faces have zero metadata. Use their own Blender polygon index.
    return np.where(values > 0, values, -(faces + 1))
