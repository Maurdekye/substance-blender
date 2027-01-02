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
from . import graph, tips, selection, inks, topology


def actions(stack):
    for item in (stack or {}).get("items",[]):
        if not item.get("enabled",True):
            continue
        if item["_class"]=="DataActionGroup":
            yield from actions(item["subStack"])
        else:
            yield item


def commands(stack,mask,boundaries=None):
    result=[]
    for a in actions(stack):
        start=len(result)
        kind=a["_class"]
        values={}
        if kind=="DataActionDecal":
            bits = a.get("channelTypes", 1)
            for hit in a["hits"]:
                p=hit.get("position",hit.get("position0"))
                end=hit.get("position1")
                if not p:
                    continue
                if hit["granularity"] not in (0,1,2,3):
                    continue
                matrix=hit["projViewInvMatrix"] if hit["viewType"] else None
                mirror=hit["duplicateMatrix"] if hit["duplicateCount"] else None
                points=[p,end] if end is not None else [p]
                command=[hit["granularity"],hit["color"],matrix,mirror,points,0,1]
                if not mask and bits != 1:
                    fields={key:hit["color"][:3] if vector else hit["color"][0]
                            for key,(flag,vector) in inks.OTHER.items() if bits & flag}
                    if not bits & 1:
                        if not fields:
                            continue
                        fields["skip"]=True
                    command.extend([None,fields])
                result.append(command)
        elif kind in {"DataActionPaint","DataActionEraser"}:
            erase=kind=="DataActionEraser"
            values={} if mask else inks.fields(a)
            src=next((s for s in a.get("sourceColor",[]) if
                      s["_class"]=="DataSourceUniform" and (s["channelTypes"]==1 or (mask and s["channelTypes"]==0))),None)
            color=src["color"] if src else None
            if not erase and not src:
                # Some material brushes expose a constant thread color.
                for s in a.get("sourceColor",[]):
                    proc=s.get("procedural") or {}
                    if mask and proc.get("urlToSbsRes","").split("?")[0].endswith("/shape_paraboloid"):
                        color=(1,1,1)
                    for tweak in proc.get("tweaks",[]):
                        if tweak["identifier"]=="color" and isinstance(tweak["value"],(tuple,list)):
                            color=tweak["value"][:3]
            if not mask and not erase and not (a.get("channelTypes",1) & 1):
                color=None
            if not erase and color is None:
                if not values:
                    continue
                values["skip"]=True
                color=(1.,1.,1.)
            brush=a.get("brush")
            if not brush:
                continue
            tip=tips.settings(a)
            for stroke in a.get("strokes3D",[]):
                knots=stroke["points"]
                if len(knots)<4 or len(knots)%3!=1:
                    continue
                path=[p["position"] for p in knots]
                mirror=stroke["duplicateMatrix"] if stroke["duplicateCount"] else None
                result.append([-2,color,"path",mirror,path,brush["brushSize"],
                               a.get("opacity",1)*brush["flow"],tips.pressure(stroke,tip,True)])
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
                width=brush["brushSize"]
                if matrix is not None and brush.get("brushSizeSpace")==1:
                    # Screen strokes on a normalized model store roughly twice
                    # the surface diameter. UV-view brush sizes use a different basis.
                    width*=.5
                result.append([-1,color,matrix,mirror,
                               points,width,a.get("opacity",1)*brush["flow"],tips.pressure(stroke,tip)])
        if values:
            for cmd in result[start:]:
                cmd.append(values)
        if boundaries is not None and len(result)>start:
            boundaries.append(len(result))
    return result


def recipe(stack,mask,boundaries=None):
    result=commands(stack,mask,boundaries)
    return json.dumps(result,separators=(",",":")) if result else ""


class Target:
    def __init__(self,obj,recorded=False):
        mat=obj.active_material
        if recorded and mat and mat.spp_original_pose and mat.spp_recording:
            self.mesh,self.slot=mat.spp_recording,0
        else:
            self.mesh,self.slot=obj.data,obj.active_material_index
        co,self.uv=geometry(self.mesh,self.slot)
        if not len(co):
            raise ValueError("No faces for this material")
        self.co=co[:,:,(0,2,1)].astype(float)
        self.co[:,:,2]*=-1
        self.bvhs={}
        self.groups={}
        self.uv_basis=None
        self.basis=None
        self.raster_cache={}
        self.raster_budget=4_000_000

    def prepare_mapping(self):
        a,b,c=self.co.transpose(1,0,2)
        u,v,w=self.uv.transpose(1,0,2)
        n=np.cross(b-a,c-a)
        denom=np.maximum(np.sum(n*n,axis=1),1e-22)
        # Rows of the world-space to barycentric transform, then UV-space delta.
        basis=np.stack((np.cross(c-a,n),np.cross(n,b-a)),axis=1)/denom[:,None,None]
        self.basis=np.stack((v-u,w-u),axis=2)@basis
        e,f=v-u,w-u
        self.scale=2*np.sqrt(abs(e[:,0]*f[:,1]-e[:,1]*f[:,0])/np.sqrt(denom))

    def raster(self,face,size):
        key=(face,size)
        if key in self.raster_cache:
            yield self.raster_cache[key]
            return
        for y,x,_ in fragments(self.uv[face],size):
            # A small triangle fits into one strip. Larger ones stream by row.
            if len(x)<=128 and self.raster_budget>len(x) and np.ptp(self.uv[face,:,1])*size<62:
                self.raster_cache[key]=(y,x)
                self.raster_budget-=len(x)
            yield y,x

    def bvh(self,screen):
        if screen not in self.bvhs:
            coords=self.co if screen else np.pad(self.uv,((0,0),(0,0),(0,1)))
            tri=np.arange(3*len(coords)).reshape(-1,3)
            self.bvhs[screen]=BVHTree.FromPolygons(coords.reshape(-1,3).tolist(),
                                                  tri.tolist(),all_triangles=True)
        return self.bvhs[screen]

    def path_hits(self,points,mirror,width,size,tip=None):
        """Follow cubic segments over the mesh, mapping surface samples to UVs."""
        tree=self.bvh(True)
        if self.basis is None:
            self.prepare_mapping()
        pressure=tip.get("pressure") if tip else None
        pts=np.array(points,dtype=float)
        if mirror:
            pts=(np.column_stack((pts,np.ones(len(pts))))@np.asarray(mirror).reshape(4,4))[:,:3]
        for i in range(0,len(pts)-3,3):
            curve=pts[i:i+4]
            length=np.linalg.norm(np.diff(curve,axis=0),axis=1).sum()
            n=int(np.clip(np.ceil(length/max(1/size,width*.2)),3,4096))
            t=np.linspace(0,1,n+1)[:,None]
            weights=np.hstack(((1-t)**3,3*t*(1-t)**2,3*t*t*(1-t),t**3))
            samples=weights@curve
            values=weights@pressure[i:i+4] if pressure else None
            for k,point in enumerate(samples):
                p,_,idx,d=tree.find_nearest(Vector(point),max(.025,width*3))
                if idx is not None:
                    pt=self.uv[idx,0]+self.basis[idx]@(np.asarray(p)-self.co[idx,0])
                    yield idx,pt,self.scale[idx],values[k] if values is not None else 1.
                else:
                    yield None,None,0.,1.

    @staticmethod
    def rays(points,matrix,mirror):
        """Unproject once with the stored camera and optional symmetry plane."""
        m = np.array(matrix).reshape(4,4)
        if mirror:
            m = m@np.array(mirror).reshape(4,4)
        clip = np.ones((len(points),4))
        clip[:,:2] = np.asarray(points)*2-1
        far = clip@m
        clip[:,2] = -1
        near = clip@m
        if np.any(abs(near[:,3])<1e-12) or np.any(abs(far[:,3])<1e-12):
            return (),()
        origins = near[:,:3]/near[:,3:]
        directions = far[:,:3]/far[:,3:]-origins
        if not np.isfinite(origins).all() or not np.isfinite(directions).all():
            return (),()
        return origins,directions

    def hits(self,points,matrix,mirror,tip=None):
        """Yield triangle, interpolated UV and local texel scale."""
        screen=matrix is not None
        tree=self.bvh(screen)
        if screen:
            origins,directions=self.rays(points,matrix,mirror)
        else:
            origins=np.column_stack((points,np.ones(len(points))))
            directions=np.broadcast_to([0,0,-1],origins.shape)
        pressure=tip.get("pressure") if tip else None
        for k,(origin,direction) in enumerate(zip(origins,directions)):
            value=pressure[k] if pressure else 1.
            p,_,idx,_=tree.ray_cast(Vector(origin),Vector(direction))
            if idx is None:
                if not screen:
                    yield None,np.asarray(origin[:2]),.15,value
                elif tip:
                    yield None,None,0.,value
                continue
            uv=self.uv[idx]
            if screen:
                if self.basis is None:
                    self.prepare_mapping()
                pt=uv[0]+self.basis[idx]@(np.asarray(p)-self.co[idx,0])
                yield idx,pt,self.scale[idx],value
            else:
                yield idx,origin[:2],.15,value

    def brush_hits(self,points,matrix,mirror,tip):
        """Map brush samples in batches. Plain UV strokes already carry UVs."""
        pressure = tip.get("pressure")
        if matrix is None:
            if mirror:
                yield from self.mirror_uv(self.hits(points,None,mirror,tip),mirror)
            else:
                for k,point in enumerate(points):
                    yield None,point,.15,pressure[k] if pressure else 1.
            return
        if len(points)<8:
            yield from self.hits(points,matrix,mirror,tip)
            return
        tree = self.bvh(True)
        if self.basis is None:
            self.prepare_mapping()
        origins,directions = self.rays(points,matrix,mirror)
        for start in range(0,len(origins),4096):
            end = min(start+4096,len(origins))
            faces = np.empty(end-start,np.intp)
            coords = np.zeros((end-start,3),np.float64)
            for i,(origin,direction) in enumerate(zip(origins[start:end].tolist(),directions[start:end].tolist())):
                p,_,idx,_ = tree.ray_cast(Vector(origin),Vector(direction))
                faces[i] = -1 if idx is None else idx
                if idx is not None:
                    coords[i] = p[:]
            # Missing points temporarily index the last triangle. They are
            # emitted as breaks below, before any coordinate is used.
            delta = coords-self.co[faces,0]
            uv = self.uv[faces,0]+(self.basis[faces]@delta[:,:,None])[:,:,0]
            scales = self.scale[faces]
            for i,idx in enumerate(faces):
                value = pressure[start+i] if pressure else 1.
                if idx<0:
                    yield None,None,0.,value
                else:
                    yield int(idx),uv[i],scales[i],value

    def mirror_uv(self,samples,mirror):
        """A UV view still records symmetry in 3D. Cross the model before returning to UVs."""
        if self.uv_basis is None:
            if self.basis is None:
                self.prepare_mapping()
            u,v,w=self.uv.transpose(1,0,2)
            e,f=v-u,w-u
            determinant=e[:,0]*f[:,1]-e[:,1]*f[:,0]
            den=np.where(abs(determinant)>1e-14,determinant,np.inf)
            a,b,c=self.co.transpose(1,0,2)
            du=((b-a)*f[:,1:2]-(c-a)*e[:,1:2])/den[:,None]
            dv=((c-a)*e[:,0:1]-(b-a)*f[:,0:1])/den[:,None]
            self.uv_basis=np.stack((du,dv),axis=1)
        matrix=np.array(mirror).reshape(4,4)
        tree=self.bvh(True)
        for idx,uv,scale,p in samples:
            if idx is None:
                yield None,None,0,p
                continue
            point=(self.co[idx].mean(0) if uv is None else
                   self.co[idx,0]+(uv-self.uv[idx,0])@self.uv_basis[idx])
            reflected=point@matrix[:3,:3]+matrix[3,:3]
            hit,_,face,_=tree.find_nearest(Vector(reflected),.01)
            if face is None:
                yield None,None,0,p
                continue
            target=self.uv[face,0]+self.basis[face]@(np.asarray(hit)-self.co[face,0])
            yield face,target,scale,p

    def rectangle(self,points,matrix,mirror):
        for i in selection.intersect(self,points,matrix,mirror):
            yield i,None,0,1.

    def connected(self,idx,kind):
        if kind==1 or (kind==0 and getattr(self,"mesh",None) is None):
            # A raw triangle target has no recorded polygon boundaries.
            return [idx]
        if kind in (0,4):
            if kind not in self.groups:
                field=topology.POLYGON if kind==0 else topology.PART
                faces=topology.face_ids(self.mesh,self.slot)
                ids=topology.labels(self.mesh,faces,field)
                if ids is None:
                    return self.connected(idx,2)
                groups=defaultdict(list)
                for i,k in enumerate(ids):
                    groups[int(k)].append(i)
                self.groups[kind]=(ids,groups)
            ids,groups=self.groups[kind]
            return groups[int(ids[idx])]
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


def replay(target,commands,size,initial=None,under=None,inputs=(),stroke_only=False,data=False):
    """Recover painted marks as editable pixels. Legacy records use circles. Supports one symmetry copy."""
    from . import fast_strokes
    with fast_strokes.engine() as raster:
        return _replay(target,commands,size,initial,under,inputs,stroke_only,data,raster)


def _replay(target,commands,size,initial,under,inputs,stroke_only,data,raster):
    mask=initial is not None
    bg=np.array([initial]*3+[1] if mask else [0,0,0,0],dtype=np.float32)
    out=np.empty((size,size,4),np.float32)
    out[:]=0 if stroke_only else bg
    if under is not None:
        out[:,:,:3]=under[:,:,None]
    hits=0
    cache={}
    styled=False
    for command in (json.loads(commands) if isinstance(commands,str) else commands):
        if not mask and not inks.in_color(command):
            continue
        kind,rgb,matrix,mirror,points,width,opacity=command[:7]
        tip=command[7] if len(command)>7 else None
        color=bg.copy()
        if rgb is not None:
            linear=np.asarray(rgb) if data else np.clip(np.array(rgb),0,1)
            if not mask and not data:
                linear=np.where(linear<=.0031308,12.92*linear,1.055*linear**(1/2.4)-.055)
            color[:3]=linear
            color[3]=1
        for symmetric in ([None,mirror] if mirror else [None]):
            last=None
            cast=target.rectangle if kind>=0 and len(points)>1 else target.hits
            filled=set()
            if tip and kind<0:
                samples=(target.path_hits(points,symmetric,width,size,tip) if kind==-2 else
                         target.brush_hits(points,matrix,symmetric,tip))
                hits+=tips.line(out,samples,width,color,opacity,tip,tips.bitmap(tip,inputs,cache),
                                raster=raster)
                styled=True
                continue
            samples=(target.path_hits(points,symmetric,width,size) if kind==-2 else
                     cast(points,matrix,symmetric))
            if symmetric and matrix is None:
                samples=target.mirror_uv(samples,symmetric)
            for idx,pt,scale,_ in samples:
                if pt is None and kind<0:
                    last=None
                    continue
                if kind>=0:
                    if idx is None or idx in filled:
                        continue
                    faces=target.connected(idx,kind)
                    filled.update(faces)
                    for face in faces:
                        for y,x in target.raster(face,size):
                            out[y,x]=color
                            hits+=len(y)
                else:
                    radius=max(.7/size,scale*width*.5)
                    if last is not None and opacity>=.999 and np.max(np.abs(pt-last))<radius*.15:
                        continue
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
    if not hits or (not stroke_only and under is None and not np.any(out!=bg)):
        return None
    if stroke_only or ((styled or data) and not mask):
        # Paint images store straight alpha. Keep a soft edge from darkening twice.
        alpha=out[:,:,3:4]
        np.divide(out[:,:,:3],alpha,out=out[:,:,:3],where=alpha>0)
    return out


def recover(obj,row):
    mat=obj.active_material
    size=int(mat.spp_size)
    target=Target(obj,recorded=True)
    name=row.name.split("  [")[0]
    mask=replay(target,row.mask_ops,size,row.initial,inputs=row.inputs) if row.mask_ops else None
    paint=replay(target,row.paint_ops,size,inputs=row.inputs) if row.paint_ops else None
    if row.mask_ops and mask is None and paint is None and row.fill:
        raise ValueError("The marks do not hit this mesh. Copy the fill settings separately.")
    material_only=paint is None and row.paint_ops and any(
        any(k in inks.OTHER for k in inks.extra(cmd)) for cmd in json.loads(row.paint_ops))
    if mask is None and paint is None and not material_only:
        raise ValueError("No marks recovered on this mesh. Try the original imported mesh or a larger map.")
    color=graph.packed(name+" • Recovered",paint,color=True,alpha=True) if paint is not None else None
    image=graph.packed(name+" • Recovered mask",mask) if mask is not None else None
    layer=graph.add_layer(mat,name+" (recovered)",paint=color,mask=image)
    if row.fill and paint is None:
        apply_values(mat,row,layer)
    layer.source="RECOVERED"
    if row.paint_ops:
        mat.spp_ready=False
        try:
            count=inks.apply(target,row,layer,size)
            if material_only:
                layer.use_color=False
                if not count and mask is None:
                    mat.spp_layers.remove(0)
                    raise ValueError("The material strokes did not reach this mesh")
        finally:
            mat.spp_ready=True
            graph.build(mat)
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
