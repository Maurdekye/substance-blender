"""Update static model buffers without reassigning a single surface or material."""
from hashlib import sha256
from struct import pack

import numpy as np

from . import mesh_capture, model_binding, scene, uv_tiles
from .archive_write import New
from .spp_save import take
from .spp_checksum import checksum


def required(layers,name):
    layer = layers.get(name)
    if not layer:
        raise ValueError("Restore the original attribute named "+name)
    return layer


def corners(mesh,info,indices,working):
    names = list(info["uv"])
    if working:
        if not names or not mesh.uv_layers.active:
            raise ValueError("Expected a UV map on the model")
        names[0] = mesh.uv_layers.active.name
    values = []
    for name in names:
        uv = required(mesh.uv_layers,name)
        data = mesh_capture.field(uv.uv,"vector",2)
        if not values:
            uv_tiles.restore(mesh,data,info.get("tiles"))
        points = np.zeros((len(mesh.vertices),2),np.float32)
        points[indices] = data
        if not np.isfinite(data).all():
            raise ValueError(name+" • non-finite UV coordinates")
        if not np.allclose(points[indices],data,rtol=0.,atol=1.e-7):
            raise ValueError(name+" • new UV seams need split vertices. Use New project from model")
        values.append(points)
    return values


def colors(mesh,info):
    result = {}
    for name in info["colors"]:
        attr = required(mesh.color_attributes,name)
        if attr.domain!="POINT" or attr.data_type!="FLOAT_COLOR":
            raise ValueError("Keep the imported point color format for "+name)
        data = mesh_capture.field(attr.data,"color",4)
        if not np.isfinite(data).all():
            raise ValueError(name+" • non-finite vertex colors")
        result[name] = data
    return result


def shading(mesh,indices,rotation):
    rows = mesh_capture.field(mesh.corner_normals,"vector",3)
    sums = np.zeros((len(mesh.vertices),3),np.float64)
    np.add.at(sums,indices,rows)
    return mesh_capture.unit(sums@np.linalg.inv(rotation)).astype(np.float32)


def recalculate(part,normals):
    if part.normals is None:
        return
    if normals is not None:
        length = np.linalg.norm(normals,axis=1)
        if not np.isfinite(length).all():
            raise ValueError("Invalid edited normals")
        good = length>.5
        part.normals[good] = normals[good]
    if not part.basis or not part.uv_sets:
        return
    # Use the original triangles, even when Blender tessellates a deformed quad
    # differently. Each original split has one shared normal and texture address.
    n = part.normals
    src = np.arange(len(n))
    t,s = mesh_capture.tangent_basis(part.vertices,src,part.triangles,part.uv_sets[0],n)
    t -= n*np.sum(n*t,axis=1,keepdims=True)
    bad = np.linalg.norm(t,axis=1)<1.e-12
    if bad.any():
        fallback = part.basis[0][bad]
        old = n[bad]
        t[bad] = fallback-old*(old*fallback).sum(axis=1,keepdims=True)
        s[bad] = np.where((np.cross(old,t[bad])*part.basis[1][bad]).sum(axis=1)<0,-1.,1.)
    t = mesh_capture.unit(t)
    if not np.isfinite(t).all():
        raise ValueError("Cannot calculate the edited tangent basis")
    part.basis[0][:] = t
    part.basis[1][:] = np.cross(n,t)*s[:,None]


def rewrite(obj,mesh,info,parts,placement,mode):
    if model_binding.topology(mesh)!=info["topology"]:
        raise ValueError(obj.name+" • topology changed. Use New project from model")
    if sum(len(p.vertices) for p in parts)!=len(mesh.vertices):
        raise ValueError(obj.name+" • vertex count changed")
    rotation,offset,mirrored = mesh_capture.axes(obj)
    if mirrored:
        raise ValueError(obj.name+" • negative scale changes winding. Use New project from model")
    if placement:
        (x,y,z),scale = placement
        rotation /= scale
        offset = (offset-np.array([x,z,-y]))/scale
    xyz = mesh_capture.field(mesh.vertices,"co",3)
    positions = (xyz@rotation.T+offset).astype(np.float32)
    if not np.isfinite(positions).all():
        raise ValueError("Cannot save non-finite positions")
    indices = mesh_capture.field(mesh.loops,"vertex_index",kind=np.int32)
    normals = None
    attributes = mode in {"SURFACE","ACTIVE"}
    uvs = corners(mesh,info,indices,mode=="ACTIVE") if attributes else []
    rgb = colors(mesh,info) if attributes else {}
    used = np.zeros(len(positions),bool)
    used[indices] = True
    start = 0
    for part in parts:
        selected = slice(start,start+len(part.vertices))
        start = selected.stop
        moved = not np.array_equal(positions[selected],part.vertices)
        refresh = False
        if moved:
            delta = positions[selected]-part.vertices
            refresh = not np.allclose(delta,delta[0],rtol=0.,atol=2.e-7)
            part.vertices[:] = positions[selected]
        reshape = refresh
        if attributes:
            if len(uvs)<len(part.uv_sets):
                raise ValueError("Missing source UV maps")
            for i,dst in enumerate(part.uv_sets):
                xy = uvs[i][selected]
                ok = used[selected]
                if not np.array_equal(xy[ok],dst[ok]):
                    dst[ok] = xy[ok]
                    refresh |= i==0
            for i,dst in part.color_sets.items():
                name = "Color" if not i else "Color."+str(i).zfill(3)
                dst[:] = rgb[name][selected]
        if refresh:
            if reshape and normals is None:
                normals = shading(mesh,indices,rotation)
            recalculate(part,normals[selected] if reshape else None)


def update(context,copy,report,mode):
    if mode not in {"POSITIONS","SURFACE","ACTIVE"}:
        raise ValueError("Unknown model update mode")
    record = copy.tree["paint"]["scene.assbin"]
    original = take(copy.archive,record)
    before = sha256(original).hexdigest()
    if before!=report.get("spp_model_hash"):
        raise ValueError("This model differs from the import. Select the original source project")
    raw = bytearray(original)
    parts,materials = scene.scene(raw)
    placement = scene.normalization(raw) if report.get("spp_restore_space") else None
    seen = set()
    context.view_layer.update()
    graph = context.evaluated_depsgraph_get()
    for obj,info in model_binding.bound(context,report):
        related = []
        for i in info["parts"]:
            if not isinstance(i,int) or not 0<=i<len(parts) or i in seen:
                raise ValueError("Duplicate or missing mesh part. Use New project from model")
            seen.add(i)
            related.append(parts[i])
        evaluated = obj.evaluated_get(graph)
        mesh = evaluated.to_mesh(preserve_all_data_layers=True,depsgraph=graph)
        if mesh is None:
            raise ValueError("Cannot evaluate "+obj.name)
        try:
            rewrite(evaluated,mesh,info,related,placement,mode)
        finally:
            evaluated.to_mesh_clear()
    if len(seen)!=len(parts):
        raise ValueError("Keep all original parts in this scene or use New project from model")
    if before==sha256(raw).hexdigest():
        return False
    if record.digest!=pack(">QQ",*checksum(original)):
        raise ValueError("Source model checksum mismatch")
    copy.model_uids = {m.uid for m in materials}
    copy.tree["paint"]["scene.assbin"] = New(raw,record.chunked)
    return True
