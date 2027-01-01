"""Connected regions by welded spatial edges or continuous UV edges."""
import numpy as np


def weld(coords):
    values = np.round(np.asarray(coords,dtype=np.float64).reshape(-1,coords.shape[-1]),6)
    records = np.ascontiguousarray(values+0.).view(np.dtype((np.void,8*values.shape[1]))).reshape(-1)
    return np.unique(records,return_inverse=True)[1].reshape(coords.shape[:-1])


def edges(ids):
    other = np.roll(ids,-1,axis=1)
    scale = int(ids.max(initial=0))+1
    return np.minimum(ids,other)*np.int64(scale)+np.maximum(ids,other)


def connected(ids):
    """Label adjacent triangles in parallel. Boundaries include UV seams when ids include UVs."""
    keys = edges(ids).ravel()
    faces = np.repeat(np.arange(len(ids),dtype=np.int32),3)
    order = np.argsort(keys,kind="stable")
    keep = keys[order[1:]]==keys[order[:-1]]
    left,right = faces[order[1:][keep]],faces[order[:-1][keep]]
    parent = np.arange(len(ids),dtype=np.int32)
    while len(left):
        a,b = parent[left],parent[right]
        diff = a!=b
        a,b = a[diff],b[diff]
        if not len(a):
            break
        np.minimum.at(parent,np.maximum(a,b),np.minimum(a,b))
        while True:
            compressed = parent[parent]
            if np.array_equal(compressed,parent):
                break
            parent = compressed
        left,right = a,b
    return parent


def neighbors(quads):
    """For each boundary edge of a quad, return the opposite quad and its edge.

    Stop at unpaired and non-manifold edges. The packed neighbor index is
    4 * quad + side. Requiring exactly two avoids crossing stacked geometry.
    """
    keys = edges(quads).ravel()
    order = np.argsort(keys)
    keys = keys[order]
    joins = np.flatnonzero(keys[1:]==keys[:-1])
    plain = np.diff(joins)>1
    if len(joins):
        joins = joins[np.r_[True,plain] & np.r_[plain,True]]
    a,b = order[joins],order[joins+1]
    links = np.full(len(keys),-1,np.int32)
    links[a],links[b] = b,a
    return links.reshape(-1,4)


def along(index,heading,links):
    """Walk straight through a run of quads, preserving local orientation."""
    seen = set()
    while index not in seen:
        seen.add(index)
        yield index,heading
        found = links[index,heading]
        if found < 0:
            break
        index,side = divmod(int(found),4)
        heading = (side+2)%4


def stripe(index,heading,links):
    """Walk both ways, retaining the shorter distance around closed loops."""
    seen = {index}
    yield 0,index,heading
    a = along(index,heading,links)
    b = along(index,(heading+2)%4,links)
    next(a)
    next(b)
    for i in range(1,len(links)+1):
        changed = False
        for sign,walk in ((1,a),(-1,b)):
            item = next(walk,None)
            if item and item[0] not in seen:
                changed = True
                q,d = item
                seen.add(q)
                yield i*sign,q,d if sign>0 else (d+2)%4
        if not changed:
            break


class Quads:
    def __init__(self,ids,polygons):
        from .topology import pairs
        # Count only valid two-triangle groups. Index both raw and restored
        # Painter quads by their original polygon labels.
        order = np.argsort(polygons,kind="stable")
        start = np.r_[0,np.flatnonzero(np.diff(polygons[order]))+1]
        start = start[np.diff(np.r_[start,len(order)])==2]
        a,b = order[start],order[start+1]
        quads,ok = pairs(ids[a],ids[b])
        self.faces = np.stack([a[ok],b[ok]],axis=1)
        self.lookup = np.full(len(ids),-1,np.int32)
        self.lookup[self.faces] = np.arange(len(self.faces),dtype=np.int32)[:,None]
        self.keys = quads[ok]
        self.links = neighbors(self.keys)
        # The original loop corner preserves each UV seam.
        corners = self.faces[:,:,None]*3+np.arange(3)
        corners = corners.reshape(-1,6)
        indices = ids.ravel()[corners]
        selected = np.argmax(indices[:,:,None]==self.keys[:,None,:],axis=1)
        self.corners = np.take_along_axis(corners,selected,axis=1)
        self.last = None

    def quad(self,triangle):
        if triangle is None or self.lookup[triangle]<0:
            raise ValueError("Loop and patch need quads")
        return int(self.lookup[triangle])

    def heading(self,triangle,screen,pointer):
        q = self.quad(triangle)
        return self.side(q,screen.reshape(-1,2)[self.corners[q]],pointer)

    def side(self,q,pts,pointer):
        # Estimate direction by normalized distance to each edge, so thin
        # strips are as easy to select along their length as across it.
        centers = (pts+np.roll(pts,-1,axis=0))*.5
        vectors = centers-pts.mean(0)
        length = (vectors*vectors).sum(1)
        scores = (vectors@(np.asarray(pointer)-pts.mean(0)))/np.maximum(length,1e-14)
        if not np.isfinite(scores).all():
            raise ValueError("Choose a visible quad")
        if np.max(scores)<.01:
            # At the exact center prefer a direction with a neighbor.
            return int(np.argmax(self.links[q]>=0))
        return int(np.argmax(scores))

    def _rows(self,seed,direction):
        key = seed,direction
        if key!=self.last:
            self.last = key
            self.queue = stripe(seed,(direction+1)%4,self.links)
            self.rows = {}
            self.grid = {}

    def region(self,triangle,direction,end=None,partial=False,primary=False,extend=False):
        """Pick a loop, consecutive loops, or a patch bounded by two quads."""
        seed = self.quad(triangle)
        goal = self.quad(end) if end is not None and self.lookup[end]>=0 else seed
        self._rows(seed,direction)
        if goal not in self.grid:
            for y,row,angle in self.queue:
                cells = list(stripe(row,(angle-1)%4,self.links))
                self.rows[y] = cells
                for x,q,_ in cells:
                    self.grid.setdefault(q,(x,y))
                if goal in self.grid:
                    break
        xx,yy = self.grid.get(goal,(0,0))
        if primary and partial:
            yy = 0
        low_y,high_y = (-abs(yy),abs(yy)) if extend else sorted((0,yy))
        low_x,high_x = (-abs(xx),abs(xx)) if extend else sorted((0,xx))
        # Extending in both directions can require the row on the other
        # side of the origin even if the pointer never travelled there.
        if extend and yy and -yy not in self.rows:
            for y,row,angle in self.queue:
                cells = list(stripe(row,(angle-1)%4,self.links))
                self.rows[y] = cells
                for x,q,_ in cells:
                    self.grid.setdefault(q,(x,y))
                if y==-yy or abs(y)>abs(yy):
                    break
        result = [q for y,cells in self.rows.items() if low_y<=y<=high_y
                  for x,q,_ in cells if not partial or low_x<=x<=high_x]
        return np.unique(self.faces[result])
