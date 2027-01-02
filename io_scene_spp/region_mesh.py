"""Material-specific triangle data and screen selection for interactive fills."""
import numpy as np

from . import hits, selection, topology, region_components as groups


EMPTY = np.empty(0,dtype=np.int32)


def containing(triangles, point, ids):
    """Find the interior triangle with the best barycentric margin, including on a seam."""
    if len(ids)==0:
        return
    tri = np.asarray(triangles[ids],dtype=np.float64)
    ab,ac,ap = tri[:,1]-tri[:,0],tri[:,2]-tri[:,0],np.asarray(point)-tri[:,0]
    def dot(a,b):
        return np.einsum("ij,ij->i",a,b)
    bb,bc,cc = dot(ab,ab),dot(ab,ac),dot(ac,ac)
    pb,pc = dot(ap,ab),dot(ap,ac)
    denom = bb*cc-bc*bc
    ok = denom>1.e-20
    denom = np.where(ok,denom,1.)
    u,v = (pb*cc-pc*bc)/denom,(pc*bb-pb*bc)/denom
    margin = np.where(ok,np.minimum(np.minimum(u,v),1-u-v),-np.inf)
    k = int(np.argmax(margin))
    if margin[k]>=-1.e-4:
        return int(ids[k])


def transform(region):
    """Affine UV-to-region conversion, including the editor pan and zoom."""
    start = np.asarray(region.view2d.region_to_view(0,0))
    end = np.asarray(region.view2d.region_to_view(region.width,region.height))
    if (end<=start).any():
        raise ValueError("Frame the UV tile first")
    scale = (region.width,region.height)/(end-start)
    return np.array(((scale[0],0,-scale[0]*start[0]),(0,scale[1],-scale[1]*start[1])))


def project(matrix,co,size):
    clip = co@matrix[:,:3].T + matrix[:,3]
    return clip,(clip[...,:2]/np.maximum(clip[...,3:],1.e-12)*.5+.5)*size


class Mesh:
    """Keep only plain arrays, including the corner IDs used by both panes."""
    def __init__(self,mesh,slot):
        if not mesh.uv_layers.active:
            raise ValueError("This mesh needs an active UV map")
        mesh.calc_loop_triangles()
        ts = mesh.loop_triangles
        if len(ts)>2_000_000 or len(mesh.loops)>6_000_000:
            raise ValueError("Reduce viewport subdivisions before using Polygon Fill")
        slots = np.empty(len(ts),np.int32)
        ts.foreach_get("material_index",slots)
        self.indices = np.flatnonzero(slots==slot)
        if not len(self.indices):
            raise ValueError("No visible faces in this texture set")
        ids = np.empty(len(ts),np.int32)
        ts.foreach_get("polygon_index",ids)
        self.faces = ids[self.indices]
        self.polygons = topology.labels(mesh,self.faces,topology.POLYGON)
        self.parts = topology.labels(mesh,self.faces,topology.PART)
        loops = np.empty((len(ts),3),np.int32)
        ts.foreach_get("loops",loops.ravel())
        uvs = np.empty((len(mesh.loops),2),np.float32)
        mesh.uv_layers.active.uv.foreach_get("vector",uvs.ravel())
        self.uv = uvs[loops[self.indices]]
        verts = np.empty((len(mesh.vertices),3),np.float32)
        mesh.vertices.foreach_get("co",verts.ravel())
        ts.foreach_get("vertices",loops.ravel())
        self.co = verts[loops[self.indices]]
        if not np.isfinite(self.uv).all() or not np.isfinite(self.co).all():
            raise ValueError("The geometry or UV map contains invalid values")
        self.labels = {"POLYGON":self.polygons,"PART":self.parts,"FACE":self.faces}
        self.weld = self.loops = self.uv_box = None
        self.centroids = {}
        self.sides = {}
        self.reflected = {}
        self.flat_verts = None

    def vertices(self):
        if self.weld is None:
            self.weld = groups.weld(self.co)
        return self.weld

    def quads(self):
        if self.loops is None:
            self.loops = groups.Quads(self.vertices(),self.polygons)
        return self.loops

    def point3d(self,face,point):
        lo,hi = np.searchsorted(self.faces,(face,face+1))
        return containing(self.co,point,np.arange(lo,hi))

    def point2d(self,xy):
        if self.uv_box is None:
            self.uv_box = selection.Selection(self.uv)
        return containing(self.uv,xy,self.uv_box.overlap((xy,xy)))

    def group(self,kind):
        if kind=="PART" and self.parts is None:
            kind = "MESH"
        if kind not in self.labels:
            if kind not in {"MESH","ISLAND"}:
                raise ValueError("Choose a polygon fill mode")
            ids = self.vertices()
            if kind=="ISLAND":
                # UV coordinates must agree at both ends of a spatial edge.
                # This also keeps overlapping, disconnected islands separate.
                ids = groups.weld(np.concatenate((self.co,self.uv),axis=2))
            self.labels[kind] = groups.connected(ids)
        return self.labels[kind]

    def expand(self,ids,kind):
        ids = np.asarray(ids,dtype=np.int32)
        if not len(ids) or kind=="TRIANGLE":
            return ids
        if kind=="OBJECT":
            return np.arange(len(self.faces),dtype=np.int32)
        labels = self.group(kind)
        if len(ids)==1:
            return np.flatnonzero(labels==labels[ids[0]])
        return np.flatnonzero(np.isin(labels,labels[ids]))

    def centers(self,flat,kind):
        """Unweighted mean of distinct corners, independent of hidden diagonals."""
        grouping = kind if kind in {"TRIANGLE","FACE"} else "POLYGON"
        key = flat,grouping
        if key not in self.centroids:
            p = self.uv if flat else self.co
            if grouping=="TRIANGLE":
                self.centroids[key] = p.mean(axis=1)
            else:
                _,groups1 = np.unique(self.group(grouping),return_inverse=True)
                ids = groups1.reshape(-1)
                vertices = groups.weld(p) if flat else self.vertices()
                keys = ids[:,None]*(int(vertices.max())+1)+vertices
                index = np.unique(keys.ravel(),return_index=True)[1]
                numbers = ids[index//3]
                points = p.reshape(-1,p.shape[2])[index]
                sums = np.stack([np.bincount(numbers,weights=col) for col in points.T],axis=1)
                self.centroids[key] = (sums/np.bincount(numbers)[:,None])[ids]
        return self.centroids[key]

    def symmetric(self,ids,kind,axes="X"):
        """Add matches for all requested reflections in the active set."""
        from . import symmetry
        if not len(ids) or kind=="OBJECT" or len(ids)==len(self.co):
            return ids
        grouping = kind if kind in {"TRIANGLE","FACE"} else "POLYGON"
        pieces = [ids]
        for signs in symmetry.reflections(axes):
            lookup = self.reflection(grouping,signs)
            mirror = lookup[ids]
            if np.any(mirror>=0):
                pieces.append(self.expand(mirror[mirror>=0],kind))
        return np.unique(np.concatenate(pieces)) if len(pieces)>1 else ids

    def reflection(self,grouping,signs):
        key = grouping,signs
        if key not in self.reflected:
            pts = self.centers(False,grouping)
            # Two offset grids keep almost-identical centers together near a
            # quantization boundary. Empty cells never select the nearest body part.
            scale = max(float(np.ptp(pts,axis=0).max()),1.e-6)
            normalized = np.float64(pts)/scale
            lookup = np.full(len(pts),-1,np.int32)
            for shift in (0.,.000005):
                pair = np.stack((normalized,normalized*signs))
                orig,mirror = groups.weld(np.round(pair+shift,5))
                table = np.full(max(orig.max(),mirror.max())+1,-1,np.int32)
                table[orig] = np.arange(len(orig),dtype=np.int32)
                replace = lookup<0
                lookup[replace] = table[mirror[replace]]
            self.reflected[key] = lookup
        return self.reflected[key]

    def coordinates(self,flat):
        if not flat:
            return self.vertices()
        if self.flat_verts is None:
            self.flat_verts = groups.weld(self.uv)
        return self.flat_verts

    def boundary(self,flat,ids):
        """Return only the outer edges of a region, including UV cuts in 2D."""
        codes = groups.edges(self.coordinates(flat)[ids]).ravel()
        _,first,count = np.unique(codes,return_index=True,return_counts=True)
        edges = first[count==1]
        base = ids[edges//3]*3
        return np.stack((base+edges%3,base+(edges+1)%3),axis=1)

    def wire(self,flat,mode):
        """Vertex indices for boundary or topology lines, with source diagonals omitted."""
        kind = mode if mode in {"TRIANGLE","FACE","ISLAND","MESH","PART"} else "POLYGON"
        key = flat,kind
        if key in self.sides:
            return self.sides[key]
        vert = self.coordinates(flat)
        codes = groups.edges(vert).ravel()
        order = np.argsort(codes,kind="stable")
        keys = codes[order]
        keep = np.r_[True,keys[1:]!=keys[:-1]]
        if kind!="TRIANGLE":
            labels = self.group(kind)
            same = (keys[:-1]==keys[1:]) & (labels[order[:-1]//3]==labels[order[1:]//3])
            keep[:-1] &= ~same
        indices = order[keep]
        a = indices//3*3
        self.sides[key] = np.stack((indices,a+(indices+1)%3),axis=1).astype(np.int32)
        return self.sides[key]


class View:
    """One projected view. Rebuild on navigation, resize, deformation or a set change."""
    def __init__(self,mesh,matrix,size,flat=False):
        self.mesh = mesh
        self.matrix = np.asarray(matrix,dtype=np.float64)
        self.size = np.asarray(size,dtype=np.float64)
        self.flat = flat
        self.display = None
        self.visible = None
        if flat:
            self.points = mesh.uv@self.matrix[:,:2].T+self.matrix[:,2]
            self.selection = selection.Selection(self.points)
        else:
            clip,self.points = project(self.matrix,mesh.co,self.size)
            triangles,ids = selection.project_clip(clip)
            self.selection = selection.Selection(triangles*self.size,ids)

    def rectangle(self,start,end,kind,center=False,visible=None):
        if center:
            points = self.mesh.centers(self.flat,kind)
            if self.flat:
                xy = points@self.matrix[:,:2].T+self.matrix[:,2]
                eligible = np.ones(len(xy),bool)
            else:
                clip,xy = project(self.matrix,points,self.size)
                eligible = (np.abs(clip[:,2])<=clip[:,3]) & (clip[:,3]>0)
            eligible &= np.all((xy>=np.minimum(start,end)) & (xy<=np.maximum(start,end)),axis=1)
            ids = np.flatnonzero(eligible)
        else:
            ids = self.selection.overlap((start,end))
        if visible is not None:
            ids = visible(ids)
        return self.mesh.expand(ids,kind)

    def single(self,ctx,obj,xy):
        if self.flat:
            return self.mesh.point2d(ctx.region.view2d.region_to_view(*xy))
        hit = hits.surface(ctx,xy)
        if hit and hit.obj==obj and hit.slot==obj.active_material_index:
            return self.mesh.point3d(hit.face,hit.point)

    def front(self,ctx,obj,ids):
        """Use a center ray per triangle where no off-screen depth buffer is available."""
        if not len(ids):
            return ids
        centers = self.mesh.co[ids].mean(1)
        clip,xy = project(self.matrix,centers,self.size)
        good = np.flatnonzero((np.abs(clip[:,2])<=clip[:,3]) & (clip[:,3]>0))
        result = []
        deps = ctx.evaluated_depsgraph_get()
        objects = [o for o in ctx.visible_objects if o.type=="MESH"]
        inverse = obj.evaluated_get(deps).matrix_world.inverted().to_3x3()
        for j in good:
            ray = hits.line(ctx.region,ctx.region_data,xy[j])
            hit = hits.cast(deps,objects,*ray)
            if (hit and hit.obj==obj and hit.face==self.mesh.faces[ids[j]]
                    and hit.normal.dot(inverse@ray[1]) < 0):
                result.append(ids[j])
        return np.asarray(result,dtype=np.int32)
