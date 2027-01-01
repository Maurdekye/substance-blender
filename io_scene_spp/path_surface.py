"""Relate a visible mesh, its first UV tile and saved path control points."""
from hashlib import sha256

import numpy as np
from mathutils.bvhtree import BVHTree

from . import hits, region_components, region_mesh, selection
from .path_curve import Point, dot, unit


def bary(tri,point):
    a,b,c = tri
    u,v,q = b-a,c-a,point-a
    uu,uv,vv = dot(u,u),dot(u,v),dot(v,v)
    det = uu*vv-uv*uv
    if det<1.e-22:
        raise ValueError("Degenerate face at path position")
    x,y = dot(q,u),dot(q,v)
    s,t = (vv*x-uv*y)/det,(uu*y-uv*x)/det
    w = np.clip([1.-s-t,s,t],0.,1.)
    return tuple(float(v) for v in w/sum(w))


def capture(context):
    obj = context.active_object
    if not obj or obj.type!="MESH" or not obj.active_material:
        raise ValueError("Choose a mesh and texture set")
    ev = obj.evaluated_get(context.evaluated_depsgraph_get())
    mesh = ev.data
    if not mesh.uv_layers.active:
        raise ValueError("Create UVs before drawing a path")
    mesh.calc_loop_triangles()
    tri = mesh.loop_triangles
    if len(tri)>2_000_000 or len(mesh.loops)>6_000_000:
        raise ValueError("Reduce viewport subdivisions before drawing paths")
    slots = np.empty(len(tri),np.int32)
    tri.foreach_get("material_index",slots)
    ids = np.flatnonzero(slots==obj.active_material_index)
    if not len(ids):
        raise ValueError("The chosen texture set has no faces")
    if len(ids)>750000:
        raise ValueError("Reduce viewport subdivisions on this texture set")
    faces = np.empty(len(tri),np.int32)
    tri.foreach_get("polygon_index",faces)
    loops = np.empty((len(tri),3),np.int32)
    tri.foreach_get("loops",loops.ravel())
    uv = np.empty((len(mesh.loops),2),np.float32)
    mesh.uv_layers.active.uv.foreach_get("vector",uv.ravel())
    uv = uv[loops[ids]]
    verts = np.empty((len(mesh.vertices),3),np.float32)
    mesh.vertices.foreach_get("co",verts.ravel())
    tri.foreach_get("vertices",loops.ravel())
    return Surface(verts,loops[ids],uv,faces[ids],np.asarray(ev.matrix_world))


class Surface:
    """Plain arrays. Normalized world lengths use the largest dimension of this material."""
    def __init__(self,verts,indices,uv,faces,matrix):
        self.uv = np.asarray(uv,np.float64)
        self.faces = np.asarray(faces,np.int32)
        self.indices = np.asarray(indices,np.int32)
        self.matrix = np.asarray(matrix,np.float64).copy()
        points = np.asarray(verts,np.float64)
        if (not len(self.indices) or self.indices.shape!=(len(self.faces),3) or
                self.uv.shape!=(len(self.faces),3,2) or self.indices.min()<0 or
                self.indices.max()>=len(points) or
                not all(np.isfinite(a).all() for a in (self.uv,points,self.matrix))):
            raise ValueError("Invalid mesh coordinates")
        h = sha256(self.indices.astype("<i4",copy=False).tobytes())
        h.update(self.uv.astype("<f4").tobytes())
        self.key = h.hexdigest()
        basis = self.matrix[:3,:3]
        transformed = points@basis.T
        local = points[self.indices]
        low,high = local.min((0,1)),local.max((0,1))
        self.span = float(np.max((high-low)*np.linalg.norm(basis,axis=0)))
        sign = np.sign(np.linalg.det(basis))
        if self.span<=1.e-10 or not sign:
            raise ValueError("The mesh must have a nonzero scale")
        self.center = basis@((low+high)*.5)
        self.verts = (transformed-self.center)/self.span
        self.co = self.verts[self.indices]
        normal = np.cross(self.co[:,1]-self.co[:,0],self.co[:,2]-self.co[:,0])*sign
        self.face_normals = unit(normal)
        total = np.zeros_like(self.verts)
        for i in range(3):
            np.add.at(total,self.indices[:,i],normal)
        self.normals = unit(total)[self.indices]
        # Preserve hard folds and handle mirrored geometry.
        bad = dot(self.normals,self.face_normals[:,None,:])<.26
        self.normals = np.where(bad[:,:,None],self.face_normals[:,None,:],self.normals)
        welded = region_components.weld(self.co)
        self.part = region_components.connected(welded)
        self.uv_box = self._islands = self._reflection_tree = None
        self._part = self._tree = self._ids = None

    def islands(self):
        if self._islands is None:
            ids = region_components.weld(np.concatenate((self.co,self.uv),axis=2))
            self._islands = region_components.connected(ids)
        return self._islands

    def flat_vector(self,face,vectors):
        """UV displacement of tangent-plane vectors. No projection across UV seams."""
        p,q,r = self.co[face]
        u,v,w = self.uv[face]
        coefficients = np.linalg.lstsq(np.stack([q-p,r-p],axis=1),
                                        np.asarray(vectors).T,rcond=1.e-8)[0]
        return coefficients.T@np.stack([v-u,w-u])

    def tangent_offset(self,ctx,xy,knot):
        """Invert the screen basis at one point in either view."""
        if ctx.area.type=="IMAGE_EDITOR":
            uv = ctx.region.view2d.region_to_view(*xy)
            basis = self.flat_vector(knot.face,self.axes(knot)[:2])
            if abs(np.linalg.det(basis))<1.e-12:
                raise ValueError("This face has no usable UV direction")
            dx,dy = np.linalg.solve(basis.T,np.asarray(uv)-self.flat(knot))
            return np.array((dx,dy,0.))
        from bpy_extras import view3d_utils
        p = self.world(self.position(knot))
        ray = np.array(view3d_utils.region_2d_to_vector_3d(ctx.region,ctx.region_data,xy))
        origin = np.array(view3d_utils.region_2d_to_origin_3d(ctx.region,ctx.region_data,xy,
                                                            clamp=self.span*4.))
        axis = self.axes(knot)
        n = axis[2]
        d = dot(n,ray)
        if abs(d)<1.e-5:
            raise ValueError("Turn the view toward this point first")
        delta = origin-p
        local = axis@((delta-ray*dot(n,delta)/d)/self.span)
        return np.array((local[0],local[1],0.))

    def reflect(self,curve,width):
        """Mirror around local X=0, restricted to the same material on matching faces."""
        from dataclasses import replace
        linear = self.matrix[:3,:3]
        transform = linear@np.diag((-1.,1.,1.))@np.linalg.inv(linear)
        offset = (transform@self.center-self.center)/self.span
        xyz = curve.xyz@transform.T+offset
        normals = unit(curve.normals@np.linalg.inv(transform))
        if self._reflection_tree is None:
            self._reflection_tree = BVHTree.FromPolygons(self.verts.tolist(),self.indices.tolist(),all_triangles=True)
        faces = []
        uv = []
        part = None
        tolerance = max(1.e-5,min(.012,width*.27))
        message = "No matching surface at mirrored points. Press L to turn off Mirror X"
        for p,n in zip(xyz,normals):
            q,_,index,d = self._reflection_tree.find_nearest(p,tolerance)
            if index is None or dot(self.face_normals[index],n)<.13:
                raise ValueError(message)
            if part is None:
                part = int(self.part[index])
            elif self.part[index]!=part:
                raise ValueError(message)
            tex = self.flat(self.knot(index,np.asarray(q)))
            if (tex<-.0001).any() or (tex>1.0001).any():
                raise ValueError(message)
            faces.append(index)
            uv.append(tex)
        return replace(curve,xyz=xyz,normals=normals,uv=np.stack(uv),faces=np.array(faces,np.int32),
                       side=unit(-curve.side@transform.T),part=part)

    def world(self,points):
        return np.asarray(points)*self.span+self.center+self.matrix[:3,3]

    def position(self,point):
        return np.asarray(point.weights)@self.co[point.face]

    def flat(self,point):
        return np.asarray(point.weights)@self.uv[point.face]

    def axes(self,point):
        a,b,_ = self.co[point.face]
        n = self.face_normals[point.face]
        x = unit(b-a)
        return np.stack([x,np.cross(n,x),n])

    def vector(self,point,offset):
        return np.asarray(offset)@self.axes(point)

    def knot(self,face,pos):
        return Point(int(face),bary(self.co[face],pos))

    def nearest(self,pos,part):
        if self._part!=part:
            ids = np.flatnonzero(self.part==part)
            if not len(ids):
                raise ValueError("Surface part is unavailable")
            self._tree = BVHTree.FromPolygons(self.verts.tolist(),self.indices[ids].tolist(),all_triangles=True)
            self._part,self._ids = part,ids
        co,normal,idx,d = self._tree.find_nearest(pos)
        if idx is None:
            raise ValueError("Cannot find a surface for this curve")
        return self.knot(self._ids[idx],np.asarray(co))

    def uv_point(self,uv,part=None):
        uv = np.asarray(uv)
        if (uv<0).any() or (uv>1).any():
            return
        if self.uv_box is None:
            self.uv_box = selection.Selection(self.uv)
        ids = self.uv_box.overlap((uv,uv))
        if part is not None:
            ids = ids[self.part[ids]==part]
        face = region_mesh.containing(self.uv,uv,ids)
        if face is not None:
            return Point(int(face),bary(self.uv[face],uv))

    def pick(self,context,xy,part=None):
        if context.area.type=="IMAGE_EDITOR":
            return self.uv_point(context.region.view2d.region_to_view(*xy),part)
        hit = hits.surface(context,xy)
        if not hit or hit.obj!=context.active_object or hit.slot!=hit.obj.active_material_index:
            return
        lo,hi = np.searchsorted(self.faces,(hit.face,hit.face+1))
        pos = (self.matrix[:3,:3]@np.asarray(hit.point)-self.center)/self.span
        face = region_mesh.containing(self.co,pos,np.arange(lo,hi))
        if face is not None and (part is None or self.part[face]==part):
            point = self.knot(face,pos)
            if np.all((self.flat(point)>=-1.e-5)&(self.flat(point)<=1.00001)):
                return point

    def screen(self,context,xyz,uv):
        size = np.array([context.region.width,context.region.height])
        if context.area.type=="IMAGE_EDITOR":
            matrix = region_mesh.transform(context.region)
            return np.asarray(uv)@matrix[:,:2].T+matrix[:,2],np.ones(len(xyz),bool)
        matrix = np.asarray(context.region_data.perspective_matrix)
        clip,coords = region_mesh.project(matrix,self.world(xyz),size)
        return coords,(clip[:,3]>0)&(np.abs(clip[:,2])<=clip[:,3])
