"""Deterministic surface-constrained streamlines, branching and pooling.

Coordinates are world-oriented and normalized by the texture set. Simulation
does not touch the mesh or the active paint target. The same seed yields the
same set of tapered capsules for rendering and the on-canvas preview.
"""
from dataclasses import dataclass
from math import tau

from mathutils.bvhtree import BVHTree
import numpy as np

from .path_curve import dot, length, unit
from . import particle_styles as styles

MAX_SEGMENTS = 65536


def tangent(vec,normal):
    return vec-dot(vec,normal)[...,None]*normal


def rotate(v,n,signed):
    return v*np.cos(signed)[:,None]+np.cross(n,v)*np.sin(signed)[:,None]


@dataclass
class Marks:
    start: np.ndarray
    end: np.ndarray
    radii: np.ndarray
    alpha: np.ndarray
    normal: np.ndarray
    time: np.ndarray
    part: np.ndarray

    def __len__(self):
        return len(self.time)

    def select(self,test):
        return Marks(*(v[test] for v in vars(self).values()))


def merge(items):
    items = [v for v in items if len(v)]
    total = sum(map(len,items))
    if not total:
        raise ValueError("No particle struck the surface. Try a larger brush")
    if total>MAX_SEGMENTS:
        raise ValueError("Too many particles. Shorten the stroke or lower Density")
    if len(items)==1:
        return items[0]
    return Marks(*(np.concatenate(a) for a in zip(*(vars(p).values() for p in items))))


class Domain:
    """Spatial query cache for one evaluated mesh. Keep emitters on their own part."""
    def __init__(self,surface):
        self.mesh = surface
        self.verts = surface.verts.tolist()
        self.cache = {}
        self.index = None

    def tree(self,part):
        if part not in self.cache:
            if len(self.cache)>=8:
                self.cache.pop(next(iter(self.cache)))
            ids = np.flatnonzero(self.mesh.part==part)
            if not len(ids):
                raise ValueError("No matching surface for this effect")
            tree = BVHTree.FromPolygons(self.verts,self.mesh.indices[ids].tolist(),all_triangles=True)
            self.cache[part] = (tree,ids)
        return self.cache[part]

    def all_faces(self):
        if self.index is None:
            self.index = BVHTree.FromPolygons(self.verts,self.mesh.indices.tolist(),all_triangles=True)
        return self.index

    def project(self,part,positions):
        tree,ids = self.tree(part)
        hits = [tree.find_nearest(pos) for pos in positions]
        if any(row[2] is None for row in hits):
            raise ValueError("Could not project onto these faces")
        faces = ids[np.array([h[2] for h in hits],np.int32)]
        co = np.array([tuple(h[0]) for h in hits])
        return co,self.mesh.face_normals[faces]


def _two(a,b):
    return np.stack((a,b),axis=-1)


class Simulation:
    def __init__(self,domain,settings,scale,seed,pressure=1.):
        self.domain = domain
        self.cfg = styles.settings(**settings)
        self.kind = self.cfg["kind"]
        self.rng = np.random.default_rng(int(seed)%2**32)
        self.count = self.cfg["count"]
        scale = np.clip(float(scale),.04,4.)
        self.radius = min(.09,.5*self.cfg["width"]*scale)*max(.08,min(1.,pressure))
        self.travel = min(1.25,self.cfg["travel"]*scale)
        self.spread = min(1.,self.cfg["spread"]*scale)
        self.turb = self.cfg["turbulence"]
        self.fade = self.cfg["fade"]
        self.force = np.array((self.cfg["wind_x"],self.cfg["wind_y"],-self.cfg["gravity"]))
        self.pieces = []

    def launch(self,point,direction=None):
        """One emission. A press creates a full mark even without pointer movement."""
        s,rng,k,n = self.domain.mesh,self.rng,self.kind,self.count
        self.part = int(s.part[point.face])
        center = s.position(point)
        u,v,normal = s.axes(point)
        if direction is not None:
            along = tangent(np.asarray(direction,dtype=float),normal)
            if np.linalg.norm(along)>1.e-6:
                u = unit(along)
                v = np.cross(normal,u)
        theta = (np.arange(n)+rng.random(n)*.78)*(tau/n)+rng.uniform(-np.pi,np.pi)
        radial = np.cos(theta)[:,None]*u+np.sin(theta)[:,None]*v
        seeds = center+radial*(self.spread*np.sqrt(rng.random(n)))[:,None]
        seeds[0] = center
        pos,faces = self.domain.project(self.part,seeds)
        good = (dot(faces,normal)>.0)&(length(pos-seeds)<self.spread*.58+self.radius+.001)
        pos[~good],faces[~good] = center,normal
        heading = unit(tangent(radial,faces))
        # Acute folds can leave an exactly normal initial direction.
        heading = np.where((length(heading)<.001)[:,None],unit(tangent(u,faces)),heading)
        radius = self.radius*rng.uniform(.56,1.23,n)
        travel = self.travel*rng.uniform(.52,1.20,n)
        gain = rng.uniform(.58,1.,n)
        if k in {"CRACK","BOLT","VEIN","WEB","VINE","SCROLL","BLOOM","SPARK","GROW"}:
            pos[:] = center
            faces[:] = normal
            heading[:] = radial
            gain[:min(n,5)] = 1.
        if k in {"DRIP","RAIN","DUST","WASH","OIL","FIBER","BURN","FLOW","POOL"}:
            force = tangent(self.force,faces)
            if direction is not None and k in {"FIBER","FLOW"}:
                force += tangent(u,faces)*1.55
            # On a horizontal surface fluid spreads out instead of disappearing.
            planar = np.minimum(1.,length(force))[:,None]
            travel *= .34+.66*planar[:,0]
            heading = unit((1.-.87*planar)*heading+force)
            if k in {"DRIP","FLOW","OIL","WASH"}:
                travel[0],gain[0] = self.travel,1.
                radius[0] = self.radius*1.23
        if k in {"SPARK","SPLAT","BURN","GROW"}:
            # A central impact and satellite droplets, with soft outer specks.
            rc = self.radius*{"SPLAT":3.6,"BURN":2.8,"SPARK":2.75,"GROW":1.7}[k]
            self.add(center[None,:],center[None,:],np.array([[rc,rc]]),
                     np.ones((1,2)),normal[None,:],np.zeros(1))
        if k=="SPLAT":
            travel *= rng.uniform(.19,1.46,n)
            radius *= rng.uniform(.25,1.05,n)
            self.add(pos,pos,_two(radius,radius)*1.4,_two(gain,gain),faces,np.zeros(n))
        if k=="DUST":
            travel *= rng.uniform(.04,.84,n)
        if k=="BLOOM":
            travel = self.travel*rng.uniform(.82,1.08,n)
            gain[:] = .98
        self.trace(pos,faces,heading,radius,travel,gain,0.,1.,self.iterations(),0)
        return merge(self.pieces)

    def iterations(self):
        return {"BOLT":13,"CRACK":15,"WEB":14,"DUST":8,"SPLAT":10,
                "SCROLL":52,"VINE":38,"FIBER":14,"SPARK":12,"BLOOM":17}.get(self.kind,26)

    def add(self,start,end,radii,gain,normal,time):
        if len(start):
            self.pieces.append(Marks(start.copy(),end.copy(),radii.copy(),gain.copy(),
                                     normal.copy(),time.copy(),np.full(len(time),self.part,np.int32)))

    def trace(self,pos,norm,heading,radius,travel,gain,t0,duration,steps,generation):
        n = len(pos)
        k,rng = self.kind,self.rng
        active = np.ones(n,bool)
        step = travel/steps
        phase = rng.uniform(0,tau,n)
        curl = rng.normal(0,.28,n)
        turn = rng.choice([-1.,1.],n)
        last_radius,last_gain = radius,gain
        bifurcations = []
        for j in range(1,steps+1):
            t = j/steps
            curl = .68*curl+.32*rng.normal(0,.9,n)
            drift = .29*curl*self.turb
            stride = step.copy()
            if k in {"CRACK","VEIN","BOLT","WEB"}:
                rate = {"CRACK":.48,"VEIN":.27,"BOLT":.77,"WEB":.56}[k]
                drift = np.clip(rng.normal(size=n),-1.6,1.6)*rate*self.turb
                if k=="BOLT":
                    drift = (np.round(drift*2.55)/2.55).clip(-1.2,1.2)
            elif k in {"SCROLL","VINE"}:
                drift += turn*(.009+.32*t**2.03)
                stride *= 1.-.62*t
            elif k=="GROW":
                drift += np.sin(phase+8*t)*.12
            elif k=="POOL":
                stride *= .83-.63*t
            elif k in {"FLOW","WASH","OIL","DRIP","DUST","RAIN","BURN","FIBER"}:
                stride *= .51+.98*t
                if k!="FIBER":
                    pull = tangent(self.force,norm)*min(.5,.132+abs(self.cfg["gravity"])*.08)
                    heading = unit(heading+pull)
            elif k=="SPLAT":
                heading = unit(heading+tangent(self.force,norm)*.14)
                stride *= 1.6-1.16*t
            heading = rotate(heading,norm,drift)
            next_pos,next_norm = self.domain.project(self.part,pos+heading*stride[:,None])
            step_len = length(next_pos-pos)
            active &= (step_len>stride*.07)&(step_len<stride*1.27+1.e-6)&(dot(next_norm,norm)>-.16)
            if not active.any():
                break
            size = radius*(1.-.89*t*self.fade)
            alpha = gain*(1.-.6*t*self.fade)
            if k in {"BURN","DUST","SPARK"}:
                alpha *= (1.-t**2)*rng.uniform(.57,1.,n)
            if k in {"GROW","BURN","BLOOM"}:
                size *= .95+.38*np.cos(phase+9.*t)
            if k=="POOL":
                size *= .9+1.6*t
            if k=="SPLAT":
                size *= .92-.62*t
                # Tear fast filaments into a mixture of streaks and dots.
                alpha *= ((phase/tau>.65)|(t<.19)|(rng.random(n)>.75))
            if k=="GROW":
                size *= .4+1.42*rng.random(n)
                alpha *= .32+.68*rng.random(n)
            if k=="BURN":
                size *= .47+1.01*rng.random(n)
                alpha *= rng.uniform(.37,1.,n)
            if k=="DUST":
                alpha *= rng.random(n)>.48
            theta = unit(norm+next_norm)
            now = t0+t*duration
            self.add(pos[active],next_pos[active],_two(last_radius,size)[active],
                     _two(last_gain,alpha)[active],theta[active],np.full(active.sum(),now))
            if k=="WEB" and j in {3,6,10} and n>2:
                pair = active&np.roll(active,-1)&(rng.random(n)>.19)
                end = np.roll(next_pos,-1,axis=0)
                pair &= length(end-next_pos)<self.travel*.92
                self.add(next_pos[pair],end[pair],_two(size,size)[pair]*.73,
                         _two(alpha,alpha)[pair]*.88,theta[pair],np.full(pair.sum(),now))
            if k in styles.FORKS and generation<2 and j in {steps//3,steps*2//3}:
                branch = active & (rng.random(n)<(.78 if generation==0 else .36))
                if branch.any():
                    rot = rng.uniform(.44,1.34,n)*rng.choice([-1.,1.],n)
                    direction = rotate(heading,next_norm,rot)
                    forks = (next_pos[branch],next_norm[branch],direction[branch],
                             size[branch]*.72,travel[branch]*.49,alpha[branch]*.87)
                    bifurcations.append((*forks,now,(1.-now)*.98,max(6,int(steps*.59)),generation+1))
            pos,norm = next_pos,next_norm
            heading = unit(tangent(heading,norm))
            last_radius,last_gain = size,alpha
        if k in {"DRIP","OIL","FLOW","SPLAT","RAIN","WASH","POOL"}:
            width = radius*rng.uniform(.76,1.73,n)
            if k=="SPLAT":
                width *= rng.uniform(.36,2.15,n)
            if k=="WASH":
                width *= .51
            self.add(pos,pos,_two(width,width),_two(gain,gain),norm,np.full(n,t0+duration))
        for args in bifurcations:
            self.trace(*args)


def mirrored(domain,marks,axes="X"):
    """Each reflection starts from the source deposits, never earlier copies."""
    from . import symmetry
    return merge([marks]+[reflect(domain,marks,signs) for signs in symmetry.reflections(axes)])


def reflect(domain,marks,signs):
    """Reject missing counterparts before a stroke can reach the image."""
    surface = domain.mesh
    basis = surface.matrix[:3,:3]
    linear = basis@np.diag(signs)@np.linalg.inv(basis)
    offset = (linear@surface.center-surface.center)/surface.span
    start,end = marks.start@linear.T+offset,marks.end@linear.T+offset
    normals = unit(marks.normal@np.linalg.inv(linear))
    tree = domain.all_faces()
    mid = (start+end)*.5
    tolerance = np.clip(marks.radii.max(1)*.8+length(end-start)*.22,.00025,.018)
    nearby = [tree.find_nearest(p,d) for p,d in zip(mid,tolerance)]
    ids = np.array([h[2] if h[2] is not None else -1 for h in nearby],np.int32)
    ok = (ids>=0)&(dot(surface.face_normals[ids],normals)>.035)
    if np.count_nonzero(ok)<.8*len(marks):
        raise ValueError("Missing a matching surface. Press L to turn off symmetry")
    other = Marks(start,end,marks.radii,marks.alpha,normals,marks.time,surface.part[ids])
    return other.select(ok)
