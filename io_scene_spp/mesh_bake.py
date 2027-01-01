"""Generate reusable mesh maps from a Blender UV mesh, without changing scene data."""
import math

from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np

from .projection import fragments


def normalize(v):
    return v/np.maximum(np.linalg.norm(v,axis=-1,keepdims=True),1e-12)


def coordinates(mesh,index):
    if not mesh.uv_layers.active:
        raise ValueError("The mesh needs a UV map")
    mesh.calc_loop_triangles()
    ts=mesh.loop_triangles
    loops=np.empty((len(ts),3),np.int32)
    ts.foreach_get("loops",loops.ravel())
    faces=np.empty(len(ts),np.int32)
    ts.foreach_get("polygon_index",faces)
    slots=np.empty(len(mesh.polygons),np.int32)
    mesh.polygons.foreach_get("material_index",slots)
    active=slots[faces]==index
    if not active.any():
        raise ValueError("The selected material has no faces")
    uv=np.empty((len(mesh.loops),2),np.float32)
    mesh.uv_layers.active.uv.foreach_get("vector",uv.ravel())
    vertex=np.empty(len(mesh.loops),np.int32)
    mesh.loops.foreach_get("vertex_index",vertex)
    co=np.empty((len(mesh.vertices),3),np.float32)
    mesh.vertices.foreach_get("co",co.ravel())
    normals=np.empty((len(mesh.loops),3),np.float32)
    mesh.corner_normals.foreach_get("vector",normals.ravel())
    ids=vertex[loops]
    return co,ids,active,uv[loops[active]].astype(np.float64),normals[loops[active]]


def curvature(coords,ids,normals):
    # Estimate convexity from the angle of adjacent edges relative to the
    # vertex normal. Weld positions across UV seams for the neighborhood.
    unique,inv=np.unique(np.round(coords,6),axis=0,return_inverse=True)
    x=inv.reshape(-1)[ids]
    e=np.stack((x,np.roll(x,1,axis=1)),axis=2).reshape(-1,2)
    e=np.unique(np.sort(e,axis=1),axis=0)
    a,b=e.T
    v=normalize(unique[b]-unique[a])
    sums=np.zeros_like(unique)
    np.add.at(sums,a,-v)
    np.add.at(sums,b,v)
    count=np.bincount(e.ravel(),minlength=len(unique))
    curvature=sums/np.maximum(count[:,None],1)
    return np.clip(.5+2*np.sum(curvature[x]*normals,axis=2,keepdims=True),0,1)


def rays(points,normals,tree,distance,samples,occlusion,thickness,epsilon):
    # Deterministic cosine-weighted hemisphere, with a different rotation
    # for adjacent texels. AO uses the same object, including its other slots.
    n=len(points)
    ao=np.ones(n,np.float32)
    depth=np.zeros(n,np.float32)
    if not n:
        return ao,depth
    if occlusion:
        axis=np.zeros((n,3),np.float32)
        axis[:,2]=(abs(normals[:,2])<.8)
        axis[:,1]=1-axis[:,2]
        tangent=normalize(np.cross(normals,axis))
        bitangent=np.cross(normals,tangent)
        spin=np.arange(n)*2.3999632297
        start=[Vector(v) for v in points+epsilon*normals]
        for k in range(samples):
            r=math.sqrt((k+.5)/samples)
            a=spin+k*2.3999632297
            direction=(r*np.cos(a)[:,None]*tangent+r*np.sin(a)[:,None]*bitangent+
                       math.sqrt(1-r*r)*normals)
            for j,v in enumerate(direction):
                _,_,face,_=tree.ray_cast(start[j],Vector(v),distance)
                if face is not None:
                    ao[j]-=1/samples
    if thickness:
        for j,(p,v) in enumerate(zip(points-epsilon*normals,normals)):
            _,_,face,d=tree.ray_cast(Vector(p),Vector(-v))
            if face is not None:
                depth[j]=min(1,(d+epsilon)/distance)
    return np.clip(ao,0,1),depth


def bake(mesh,index,size,requested,samples=8,reach=.25,progress=None):
    """Yield a dict of object-space (Painter Y-up) maps in UV order."""
    if not 1<=size<=2048 or not 1<=samples<=64 or not .0001<=reach<=10:
        raise ValueError("Invalid bake size or sampling settings")
    if not requested or not set(requested)<={1,2,3,4,5}:
        raise ValueError("No supported mesh maps requested")
    co,ids,active,uv,normals=coordinates(mesh,index)
    span=max(1e-6,float(np.ptp(co,axis=0).max()))
    center=(co.min(0)+co.max(0))*.5
    positions=co[ids[active]]
    bends=curvature(co,ids[active],normals) if 2 in requested else None
    maps={k:np.zeros((size,size,4),np.float32) for k in requested}
    hits=np.zeros((size,size),bool)
    cast=bool({1,5}&set(requested))
    if cast:
        if size>1024 or (1 in requested and size*size*samples>16_777_216):
            raise ValueError("For ray maps choose up to 1024 px and at most 16 million samples")
        origins=np.empty((size,size,3),np.float32)
        directions=np.empty_like(origins)
    # Convert Blender XYZ to source XYZ where source Y points up.
    axes=np.array([[1,0,0],[0,0,-1],[0,1,0]],np.float32)
    for i,tri in enumerate(uv):
        for y,x,bary in fragments(tri,size):
            hits[y,x]=True
            pos=bary@positions[i]
            norm=normalize(bary@normals[i])
            if 4 in maps:
                maps[4][y,x,:3]=.5+((pos-center)@axes)/span
            if 3 in maps:
                maps[3][y,x,:3]=.5+.5*(norm@axes)
            if 2 in maps:
                maps[2][y,x,:3]=bary@bends[i]
            if cast:
                origins[y,x]=pos
                directions[y,x]=norm
    if not hits.any():
        raise ValueError("The active material has no UV coverage in the first tile")
    if cast:
        tree=BVHTree.FromPolygons(co.tolist(),ids.tolist(),all_triangles=True)
        yy,xx=np.nonzero(hits)
        for start in range(0,len(yy),8192):
            if progress:
                progress(start/len(yy))
            y,x=yy[start:start+8192],xx[start:start+8192]
            ao,thick=rays(origins[y,x],directions[y,x],tree,span*reach,samples,
                          1 in maps,5 in maps,span*1e-5)
            if 1 in maps:
                maps[1][y,x,:3]=ao[:,None]
            if 5 in maps:
                maps[5][y,x,:3]=thick[:,None]
    for image in maps.values():
        image[:,:,3]=hits
    return maps
