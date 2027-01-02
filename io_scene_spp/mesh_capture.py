"""Capture selected UV meshes without applying modifiers or changing the scene."""
from hashlib import blake2b
import json
from types import SimpleNamespace

import numpy as np

from . import geometry_masks, topology
from .scene import Material
from .scene_write import Part


def field(data,name,width=1,kind=np.float32):
    values = np.empty(len(data)*width,kind)
    data.foreach_get(name,values)
    return values.reshape(-1,width) if width>1 else values


def unit(vectors):
    return vectors/np.maximum(np.linalg.norm(vectors,axis=1,keepdims=True),1.e-20)


def axes(obj):
    transform = np.asarray(obj.matrix_world,np.float64)[[0,2,1]].copy()
    transform[2] *= -1.
    rotation = transform[:,:3]
    det = np.linalg.det(rotation)
    if not np.isfinite(transform).all() or not np.isfinite(det) or abs(det)<1.e-22:
        raise ValueError(obj.name+" • cannot export a collapsed transform")
    return rotation,transform[:,3],det<0


def tangent_basis(coords,indices,loops,uv,normal):
    """Fallback for n-gons. Accumulate a UV gradient on each polygon corner."""
    q = coords[indices[loops]]
    xy = uv[loops]
    e,f = q[:,1]-q[:,0],q[:,2]-q[:,0]
    a,b = xy[:,1]-xy[:,0],xy[:,2]-xy[:,0]
    den = a[:,0]*b[:,1]-a[:,1]*b[:,0]
    factor = np.divide(1.,den,out=np.zeros_like(den),where=np.abs(den)>1.e-20)
    du = (e*b[:,1:]-f*a[:,1:])*factor[:,None]
    dv = (f*a[:,:1]-e*b[:,:1])*factor[:,None]
    u,v = np.zeros_like(normal),np.zeros_like(normal)
    for side in loops.T:
        np.add.at(u,side,du)
        np.add.at(v,side,dv)
    return u,np.where((np.cross(normal,u)*v).sum(axis=1)<0.,-1.,1.).astype(np.float32)


def split_loops(keys):
    """Weld triangle corners only where all the authored attributes agree."""
    a = np.ascontiguousarray(np.column_stack(keys),np.float32)
    packed = a.view(np.dtype((np.void,a.strides[0]))).reshape(-1)
    _,first,ids = np.unique(packed,return_index=True,return_inverse=True)
    order = np.argsort(first)
    rank = np.empty(len(order),np.int32)
    rank[order] = np.arange(len(order),dtype=np.int32)
    return first[order],rank[ids.ravel()]


def add_parts(result,obj,mesh):
    if not len(mesh.polygons):
        raise ValueError(obj.name+" • no mesh faces")
    active = mesh.uv_layers.active
    if not active:
        raise ValueError(obj.name+" • unwrap the mesh before creating a Painter project")
    if len(mesh.loops)>8_000_000 or len(mesh.vertices)>8_000_000:
        raise ValueError(obj.name+" • reduce subdivision before exporting this model")
    mesh.calc_loop_triangles()
    triangles = mesh.loop_triangles
    loops = field(triangles,"loops",3,np.int32)
    faces = field(triangles,"polygon_index",kind=np.int32)
    slots = field(mesh.polygons,"material_index",kind=np.int32)[faces]
    rotation,offset,mirror = axes(obj)
    if mirror:
        loops = loops[:,[0,2,1]]
    points = field(mesh.vertices,"co",3)
    indices = field(mesh.loops,"vertex_index",kind=np.int32)
    coords = (points@rotation.T+offset).astype(np.float32)
    normal = unit(field(mesh.corner_normals,"vector",3)@np.linalg.inv(rotation)).astype(np.float32)
    tex = [active]+[uv for uv in mesh.uv_layers if uv!=active]
    uvs = [field(uv.uv,"vector",2) for uv in tex]
    if not np.isfinite(uvs[0]).all():
        raise ValueError(obj.name+" • invalid active UV coordinates")
    colors = None
    # Blender's tangent solver accepts triangles and quads. Preserve n-gons
    # with the original polygon-start markers in the triangulated stream.
    if field(mesh.polygons,"loop_total",kind=np.int32).max()<=4:
        mesh.calc_tangents(uvmap=active.name)
        tan = field(mesh.loops,"tangent",3)@rotation.T
        sign = field(mesh.loops,"bitangent_sign")
        if mirror:
            sign *= -1.
    else:
        tan,sign = tangent_basis(coords,indices,loops,uvs[0],normal)
    tangent = tan-normal*(tan*normal).sum(axis=1,keepdims=True)
    bad = np.linalg.norm(tangent,axis=1)<1.e-12
    if bad.any():
        axis = np.eye(3)[np.argmin(np.abs(normal[bad]),axis=1)]
        tangent[bad] = np.cross(normal[bad],axis)
    tangent = unit(tangent).astype(np.float32)
    bitangent = np.cross(normal,tangent)*np.where(sign<0.,-1.,1.).astype(np.float32)[:,None]
    attr = mesh.color_attributes.active_color
    if attr and attr.domain in {"POINT","CORNER"}:
        colors = field(attr.data,"color",4)
        if attr.domain=="POINT":
            colors = colors[indices]
    keys = [indices,normal,*uvs]
    if colors is not None:
        keys.append(colors)
    keys.extend([tangent,bitangent])
    original = obj.original
    stored = original.data.get("spp_part_names")
    for slot in np.unique(slots):
        which = np.flatnonzero(slots==slot)
        item = obj.material_slots[slot].material if slot<len(obj.material_slots) else None
        mat = item.original if item else None
        mi = result.index(mat)
        uv = uvs[0][loops[which]]
        edges = uv[:,1:]-uv[:,:1]
        if not np.any(np.abs(edges[:,0,0]*edges[:,1,1]-edges[:,0,1]*edges[:,1,0])>1.e-14):
            raise ValueError(obj.name+" • "+result.materials[mi].name+" has no usable UV area")
        ids = topology.labels(mesh,faces[which],topology.PART)
        if stored and ids is not None:
            names = json.loads(stored)
            if not isinstance(names,list) or not all(isinstance(s,str) for s in names):
                raise ValueError("Invalid model part names")
            groups = [(names[i-1] if 0<i<=len(names) else "New faces",which[ids==i])
                      for i in np.unique(ids)]
        elif mat and mat.spp_ready and any(layer.geometry_rule for layer in mat.spp_layers):
            target = SimpleNamespace(mesh=mesh,slot=slot,uv=uv,co=points[indices[loops[which]]])
            names,ids = geometry_masks.catalog(target)
            if len(names)==1:
                names = (original.data.name,)
            groups = [(name,which[ids==i]) for i,name in enumerate(names,1)]
        else:
            groups = [(original.name,which)]
        if len(result.parts)+len(groups)>10000:
            raise ValueError("Too many separate mesh parts")
        for name,selection in groups:
            corners = loops[selection].ravel()
            used,local = np.unique(corners,return_inverse=True)
            first,rank = split_loops([k[used] for k in keys])
            unique = used[first]
            local = rank[local].reshape(-1,3)
            polygons = topology.labels(mesh,faces[selection],topology.POLYGON)
            starts = np.r_[True,polygons[1:]!=polygons[:-1]]
            part = Part(name or original.name,mi,coords[indices[unique]],normal[unique],
                        [layer[unique] for layer in uvs],local,starts,
                        tangent[unique],bitangent[unique],
                        colors[unique] if colors is not None else None)
            result.parts.append(part)


class Model:
    def __init__(self,context,objects):
        self.parts = []
        self.materials = []
        self.inputs = []
        self.names = set()
        self.slots = {}
        context.view_layer.update()
        graph = context.evaluated_depsgraph_get()
        for obj in objects:
            evaluated = obj.evaluated_get(graph)
            mesh = evaluated.to_mesh(preserve_all_data_layers=True,depsgraph=graph)
            if mesh is None:
                raise ValueError("Could not evaluate "+obj.name)
            try:
                add_parts(self,evaluated,mesh)
            finally:
                evaluated.to_mesh_clear()
        if not self.parts:
            raise ValueError("Select a mesh with UVs")

    def index(self,material):
        if material not in self.slots:
            name = "Default" if not material else material.spp_set or material.name
            name = name.strip() or "Material"
            base = name
            count = 1
            while name.casefold() in self.names:
                count += 1
                name = base+" "+str(count)
            self.names.add(name.casefold())
            uid = int.from_bytes(blake2b(name.encode("utf8"),digest_size=8).digest(),"little") or 1
            color = (.8,.8,.8)
            if material:
                color = tuple(material.spp_diffuse if material.spp_ready else material.diffuse_color[:3])
            self.slots[material] = len(self.inputs)
            self.materials.append(Material(name,uid,color))
            self.inputs.append(material)
        return self.slots[material]
