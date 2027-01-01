"""Approximate recovery, opt-in. Never replace the saved composite.

Painter screens and camera matrices are interpreted using the conventions
described in SubCraft's public format research. Only record numeric painting
instructions in the .blend. No resource URLs or executable scripts.
"""
import json
from collections import defaultdict
import numpy as np
from mathutils.bvhtree import BVHTree
from mathutils import Vector

from .projection import geometry, fragments
from . import graph


def actions(stack):
    for item in (stack or {}).get("items",[]):
        if not item.get("enabled",True):
            continue
        if item["_class"]=="DataActionGroup":
            yield from actions(item["subStack"])
        else:
            yield item


def recipe(stack,mask):
    result=[]
    for a in actions(stack):
        kind=a["_class"]
        if kind=="DataActionDecal":
            for hit in a["hits"]:
                p=hit.get("position",hit.get("position0"))
                end=hit.get("position1")
                if not p:
                    continue
                if hit["granularity"] not in (0,2,3):
                    continue
                matrix=hit["projViewInvMatrix"] if hit["viewType"] else None
                mirror=hit["duplicateMatrix"] if hit["duplicateCount"] else None
                points=[p,end] if end and np.linalg.norm(np.subtract(p,end))>.01 else [p]
                result.append([hit["granularity"],hit["color"],matrix,mirror,points,0,1])
        elif kind in {"DataActionPaint","DataActionEraser"}:
            erase=kind=="DataActionEraser"
            src=next((s for s in a.get("sourceColor",[]) if
                      s["_class"]=="DataSourceUniform" and s["channelTypes"]==1),None)
            if not erase and not src:
                continue
            brush=a.get("brush")
            if not brush:
                continue
            for stroke in a.get("strokes",[]):
                points=[pt["position"] for pt in stroke["points"]]
                if not points:
                    continue
                mirror=stroke["duplicateMatrix"] if stroke["duplicateCount"] else None
                matrix=None
                if stroke["viewType"]:
                    view=np.array(stroke["viewMatrix"]).reshape(4,4).T
                    proj=np.array(stroke["projectionMatrix"]).reshape(4,4).T
                    try:
                        matrix=np.linalg.inv(proj@view).T.ravel().tolist()
                    except np.linalg.LinAlgError:
                        continue
                result.append([-1,None if erase else src["color"],matrix,mirror,
                               points,brush["brushSize"],a.get("opacity",1)*brush["flow"]])
    return json.dumps(result,separators=(",",":")) if result else ""


class Target:
    def __init__(self,obj):
        co,self.uv=geometry(obj.data,obj.active_material_index)
        if not len(co):
            raise ValueError("No faces for this material")
        self.co=co[:,:,(0,2,1)].astype(float)
        self.co[:,:,2]*=-1
        self.bvhs={}
        self.groups={}

    def bvh(self,screen):
        if screen not in self.bvhs:
            coords=self.co if screen else np.pad(self.uv,((0,0),(0,0),(0,1)))
            tri=np.arange(3*len(coords)).reshape(-1,3)
            self.bvhs[screen]=BVHTree.FromPolygons(coords.reshape(-1,3).tolist(),
                                                  tri.tolist(),all_triangles=True)
        return self.bvhs[screen]

    def hits(self,points,matrix,mirror):
        """Yield triangle, interpolated UV and local texel scale."""
        screen=matrix is not None
        tree=self.bvh(screen)
        if screen:
            m=np.array(matrix).reshape(4,4)
            if mirror:
                m=m@np.array(mirror).reshape(4,4)
            clip=np.ones((len(points),4))
            clip[:,:2]=np.asarray(points)*2-1
            far=clip@m
            clip[:,2]=-1
            near=clip@m
            if np.any(abs(near[:,3])<1e-12) or np.any(abs(far[:,3])<1e-12):
                return
            origins=near[:,:3]/near[:,3:]
            directions=far[:,:3]/far[:,3:]-origins
        else:
            origins=np.column_stack((points,np.ones(len(points))))
            directions=np.broadcast_to([0,0,-1],origins.shape)
        for origin,direction in zip(origins,directions):
            p,_,idx,_=tree.ray_cast(Vector(origin),Vector(direction))
            if idx is None:
                if not screen:
                    yield None,np.asarray(origin[:2]),.15
                continue
            uv=self.uv[idx]
            if screen:
                a,b,c=self.co[idx]
                normal=np.cross(b-a,c-a)
                denom=normal@normal
                if denom<1e-22:
                    continue
                d=np.asarray(p)-a
                ub=np.cross(d,c-a)@normal/denom
                uc=np.cross(b-a,d)@normal/denom
                pt=uv[0]*(1-ub-uc)+ub*uv[1]+uc*uv[2]
                e,f=uv[1:]-uv[0]
                scale=np.sqrt(abs(e[0]*f[1]-e[1]*f[0])/np.sqrt(denom))
                yield idx,pt,scale*2
            else:
                yield idx,origin[:2],.15

    def rectangle(self,points,matrix,mirror):
        if matrix:
            transform=np.array(matrix).reshape(4,4)
            if mirror:
                transform=transform@np.array(mirror).reshape(4,4)
            try:
                clip=np.column_stack((self.co.mean(1),np.ones(len(self.co))))@np.linalg.inv(transform)
            except np.linalg.LinAlgError:
                return
            pos=clip[:,:2]/np.maximum(clip[:,3:],1e-8)*.5+.5
        else:
            pos=self.uv.mean(1)
        lower,upper=np.min(points,axis=0),np.max(points,axis=0)
        for i in np.flatnonzero(((pos>=lower)&(pos<=upper)).all(1)):
            yield i,None,0

    def connected(self,idx,kind):
        if kind==0:
            return [idx]
        if kind not in self.groups:
            # UV islands or connected geometry. Shared edges join triangles.
            coords=self.uv if kind==3 else self.co
            _,keys=np.unique(np.round(coords.reshape(-1,coords.shape[2]),6),axis=0,return_inverse=True)
            parent=list(range(len(coords)))
            def root(i):
                while parent[i]!=i:
                    parent[i]=parent[parent[i]]
                    i=parent[i]
                return i
            edges={}
            for i,(a,b,c) in enumerate(keys.reshape(-1,3)):
                for u,v in ((a,b),(b,c),(c,a)):
                    edge=(min(u,v),max(u,v))
                    parent[root(i)]=root(edges.setdefault(edge,i))
            ids=[root(i) for i in range(len(coords))]
            groups=defaultdict(list)
            for i,k in enumerate(ids):
                groups[k].append(i)
            self.groups[kind]=(ids,groups)
        ids,groups=self.groups[kind]
        return groups[ids[idx]]


def draw_round(out,point,radius,color,opacity):
    size=len(out)
    x,y=point*size-.5
    r=np.clip(radius*size,.7,size*.3)
    x0,x1=max(0,int(x-r)),min(size,int(x+r)+2)
    y0,y1=max(0,int(y-r)),min(size,int(y+r)+2)
    if x0>=x1 or y0>=y1:
        return
    region=out[y0:y1,x0:x1]
    yr,xr=np.ogrid[y0:y1,x0:x1]
    strength=(np.clip(r+.5-np.sqrt((xr-x)**2+(yr-y)**2),0,1)*opacity)[:,:,None]
    region+=strength*(color-region)


def replay(target,commands,size,initial=None):
    """Recover painted marks as editable pixels. Round brush, first symmetry copy only."""
    mask=initial is not None
    bg=np.array([initial]*3+[1] if mask else [0,0,0,0],dtype=np.float32)
    out=np.empty((size,size,4),np.float32)
    out[:]=bg
    hits=0
    for kind,rgb,matrix,mirror,points,width,opacity in json.loads(commands):
        color=bg.copy()
        if rgb is not None:
            linear=np.clip(np.array(rgb),0,1)
            if not mask:
                linear=np.where(linear<=.0031308,12.92*linear,1.055*linear**(1/2.4)-.055)
            color[:3]=linear
            color[3]=1
        for symmetric in ([None,mirror] if matrix and mirror else [None]):
            last=None
            cast=target.rectangle if kind>=0 and len(points)>1 else target.hits
            filled=set()
            for idx,pt,scale in cast(points,matrix,symmetric):
                if kind>=0:
                    if idx is None or idx in filled:
                        continue
                    faces=target.connected(idx,kind)
                    filled.update(faces)
                    for face in faces:
                        for y,x,_ in fragments(target.uv[face],size):
                            out[y,x]=color
                            hits+=len(y)
                else:
                    radius=max(.7/size,scale*width*.5)
                    steps=1
                    if last is not None:
                        distance=np.linalg.norm(pt-last)
                        if distance<6*radius:
                            steps=1+int(distance/radius*2)
                    for t in range(steps):
                        center=pt if not t else pt+(last-pt)*t/steps
                        draw_round(out,center,radius,color,opacity)
                    last=pt
                    hits+=1
    if not hits or not np.any(out!=bg):
        return None
    return out


def recover(obj,row):
    mat=obj.active_material
    size=int(mat.spp_size)
    target=Target(obj)
    name=row.name.split("  [")[0]
    mask=replay(target,row.mask_ops,size,row.initial) if row.mask_ops else None
    paint=replay(target,row.paint_ops,size) if row.paint_ops else None
    if row.mask_ops and mask is None and paint is None and row.fill:
        raise ValueError("The marks do not hit this mesh. Copy the fill settings separately.")
    if mask is None and paint is None:
        raise ValueError("No marks recovered on this mesh. Try the original imported mesh or a larger map.")
    color=graph.packed(name+" • Recovered",paint,color=True,alpha=True) if paint is not None else None
    image=graph.packed(name+" • Recovered mask",mask) if mask is not None else None
    layer=graph.add_layer(mat,name+" (recovered)",paint=color,mask=image)
    if row.fill and paint is None:
        apply_values(mat,row,layer)
    layer.source="RECOVERED"
    return layer


def apply_values(mat,row,layer):
    mat.spp_ready=False
    try:
        for key,*_ in graph.CHANNEL_INFO:
            setattr(layer,"use_"+key,key in row)
            if key in row:
                setattr(layer,key,row[key])
    finally:
        mat.spp_ready=True
    graph.build(mat)
