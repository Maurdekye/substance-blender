"""Triangle coverage for recorded box selections in UV and camera views."""
import numpy as np


def _clipped(poly,axis):
    """Clip only depth-straddling polygons before the perspective divide."""
    out=[]
    last=poly[-1]
    d=last[3]+axis*last[2]
    for vertex in poly:
        t=vertex[3]+axis*vertex[2]
        if (d<0)!=(t<0):
            out.append(last+(vertex-last)*(d/(d-t)))
        if t>=0:
            out.append(vertex)
        last,d=vertex,t
    return out


def _project(co,matrix,mirror):
    transform=np.array(matrix).reshape(4,4)
    if mirror:
        transform=transform@np.array(mirror).reshape(4,4)
    inverse=np.linalg.inv(transform)
    clip=co@inverse[:3]+inverse[3]
    return project_clip(clip)


def project_clip(clip):
    """Clip homogeneous mesh triangles, retaining their source indices."""
    near=clip[:,:,3]+clip[:,:,2]
    far=clip[:,:,3]-clip[:,:,2]
    viable=(near.max(1)>=0)&(far.max(1)>=0)
    whole=(near.min(1)>=0)&(far.min(1)>=0)
    ids=np.flatnonzero(whole)
    triangles=clip[ids]
    extra=[]
    faces=[]
    for face in np.flatnonzero(viable & ~whole):
        shape=_clipped(clip[face],1)
        if len(shape)<3:
            continue
        shape=_clipped(shape,-1)
        for i in range(1,len(shape)-1):
            extra.append([shape[0],shape[i],shape[i+1]])
            faces.append(face)
    if extra:
        triangles=np.concatenate((triangles,extra))
        ids=np.concatenate((ids,faces))
    points=triangles[:,:,:2]/np.maximum(triangles[:,:,3:],1e-12)*.5+.5
    return points,ids


class Selection:
    """Retain only the most recent projection for a series of drags."""
    def __init__(self,points,indices=None):
        self.xy=points
        self.ids=indices
        self.low=points.min(1)
        self.high=points.max(1)

    def overlap(self,corners):
        low,high=np.minimum(*corners),np.maximum(*corners)
        ids=np.flatnonzero(((self.high>=low)&(self.low<=high)).all(axis=1))
        if not len(ids):
            return ids
        # The rectangle axes were tested above. Test each triangle's edge
        # normals too, to reject a box near a corner outside the triangle.
        p=self.xy[ids]-(low+high)*.5
        extent=(high-low)*.5
        edges=np.roll(p,-1,axis=1)-p
        axes=edges[:,:,(1,0)]
        axes[:,:,0]*=-1
        radius=np.abs(axes)@extent
        proj=p@axes.transpose(0,2,1)
        ids=ids[((proj.min(axis=1)<=radius)&(proj.max(axis=1)>=-radius)).all(axis=1)]
        return np.unique(self.ids[ids]) if self.ids is not None else ids


def intersect(target,corners,matrix,mirror):
    key=(tuple(matrix),tuple(mirror) if mirror else None) if matrix else (None,None)
    if getattr(target,"last_view",None)!=key:
        if matrix:
            try:
                selection=Selection(*_project(target.co,matrix,mirror))
            except np.linalg.LinAlgError:
                return ()
        else:
            selection=Selection(target.uv)
        target.last_box=selection
        target.last_view=key
    return target.last_box.overlap(corners)
