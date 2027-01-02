"""Bounded two-dimensional vector scene. Coordinates start at the top left."""
from dataclasses import dataclass, field
from math import ceil, hypot, isfinite, sqrt

import numpy as np

MAX_BYTES = 12*1024*1024
MAX_POINTS = 300000
MAX_STEPS = 1500000
IDENTITY = (1.,0.,0.,1.,0.,0.)
BLACK = (0.,0.,0.,1.)


def checked(values, limit=1e8):
    if not all(isfinite(x) and abs(x)<=limit for x in values):
        raise ValueError("Vector values exceed the supported range")
    return values


def multiply(t, s):
    a,b,c,d,e,f = t
    i,j,k,l,m,n = s
    return checked((a*i+c*j,b*i+d*j,a*k+c*l,b*k+d*l,a*m+c*n+e,b*m+d*n+f))


def transform(t, x, y):
    a,b,c,d,e,f = t
    return checked((a*x+c*y+e,b*x+d*y+f))


def scale(t):
    return sqrt(abs(t[0]*t[3]-t[1]*t[2]))


@dataclass
class Budget:
    points: int = MAX_POINTS
    steps: int = MAX_STEPS

    def spend(self, n=1):
        self.steps -= n
        if self.steps<0:
            raise ValueError("Vector drawing is too complex")

    def add(self, n=1):
        self.points -= n
        if self.points<0:
            raise ValueError("Too many vector points")


class Path:
    def __init__(self, budget, tolerance=.05):
        self.paths = []
        self.budget = budget
        self.tolerance = max(.000001,tolerance)

    def move(self, p):
        self.budget.add()
        self.paths.append([checked(p)])

    def current(self):
        if not self.paths:
            raise ValueError("Vector path must start with a point")
        return self.paths[-1][-1]

    def line(self, p):
        if self.current()!=p:
            self.budget.add()
            self.paths[-1].append(checked(p))

    def close(self):
        self.current()
        self.line(self.paths[-1][0])

    def cubic(self, p1, p2, p3):
        """Flatten in board units, with a hard bound even on extreme curves."""
        p0 = self.current()
        err = max(hypot(a[0]-2*b[0]+c[0],a[1]-2*b[1]+c[1])
                  for a,b,c in ((p0,p1,p2),(p1,p2,p3)))
        n = min(512,max(1,ceil(sqrt(err*.75/self.tolerance))))
        self.budget.spend(n)
        for i in range(1,n+1):
            t = i/n
            u = 1-t
            self.line(tuple(u**3*p0[j]+3*t*u*u*p1[j]+3*t*t*u*p2[j]+t**3*p3[j]
                            for j in (0,1)))

    def quadratic(self, p1, p2):
        p0 = self.current()
        self.cubic(tuple((x+2*y)/3 for x,y in zip(p0,p1)),
                   tuple((x+2*y)/3 for x,y in zip(p2,p1)),p2)


@dataclass
class Gradient:
    # The inverse transform takes board positions to gradient space.
    inverse: tuple
    stops: list
    radial: bool = False
    spread: str = "pad"

    def sample(self, x, y):
        a,b,c,d,e,f = self.inverse
        u = x*a+y*c+e
        if self.radial:
            u = np.hypot(u,x*b+y*d+f)
        if self.spread=="repeat":
            u = u%1.
        elif self.spread=="reflect":
            u = 1.-np.abs(1.-u%2.)
        offsets,colors = zip(*self.stops)
        result = np.empty((*u.shape,4),np.float32)
        for i,ch in enumerate(zip(*colors)):
            result[:,:,i] = np.interp(u,offsets,ch)
        return result


@dataclass
class Shape:
    paths: list
    fill: object = BLACK
    stroke: object = None
    width: float = 1.
    even: bool = False
    join: str = "miter"
    cap: str = "butt"
    miter: float = 4.
    clips: tuple = ()
    label: str = "Shape"
    hidden: bool = False


@dataclass
class Board:
    width: float
    height: float
    name: str = "Artboard 1"
    shapes: list = field(default_factory=list)

    def __post_init__(self):
        checked((self.width,self.height))
        if min(self.width,self.height)<1e-5:
            raise ValueError("Invalid vector page dimensions")

    @property
    def tolerance(self):
        return max(self.width,self.height)/10000

    def append(self, shape):
        if len(self.shapes)>=8192:
            raise ValueError("Too many vector elements")
        if any(len(p)>1 for p in shape.paths):
            self.shapes.append(shape)


@dataclass
class Document:
    boards: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    def warn(self, message):
        if message not in self.warnings and len(self.warnings)<12:
            self.warnings.append(message)

    def check(self):
        if not any(board.shapes for board in self.boards):
            raise ValueError("No supported vector paths. Convert text and effects to outlines")
        return self


def bounds(board, square=True, crop=None):
    if crop is not None:
        left,top,right,bottom = checked(crop)
        if min(right-left,bottom-top)<1e-5:
            raise ValueError("Bottom right must be beyond top left")
        return left,top,right,bottom
    w,h = board.width,board.height
    x,y = (max(w,h)-w)*.5,(max(w,h)-h)*.5
    return (-x,-y,w+x,h+y) if square else (0.,0.,w,h)


def dimensions(board, mode, automatic, custom):
    if mode=="ASSET":
        return tuple(min(4096,max(1,round(x))) for x in (board.width,board.height))
    size = custom if mode=="CUSTOM" else automatic
    if isinstance(size,(float,int)):
        size = (size,size)
    if len(size)!=2 or not all(1<=int(x)<=4096 for x in size):
        raise ValueError("Choose a vector image size from 1 to 4096 pixels")
    return tuple(map(int,size))


def read(data, ext):
    if not data or len(data)>MAX_BYTES:
        raise ValueError("Choose a vector file up to 12 MiB")
    if ext.lower().lstrip(".")=="svg":
        from . import vector_svg
        return vector_svg.parse(data)
    if ext.lower().lstrip(".")=="ai":
        from . import vector_ai
        return vector_ai.parse(data)
    raise ValueError("Choose an SVG or a PDF-compatible AI file")


def _stroke(shape, budget):
    """The union of oriented segment rectangles, caps and outer joins."""
    from math import sin, cos, pi
    out = []
    radius = shape.width*.5
    if not 0<radius<1e8:
        return out

    def add(points):
        budget.add(len(points))
        area = sum(a*d-b*c for (a,b),(c,d) in zip(points,points[1:]+points[:1]))
        if area:
            out.append(points if area>0 else points[::-1])

    def disc(p):
        add([(p[0]+radius*cos(i*pi/16),p[1]+radius*sin(i*pi/16)) for i in range(32)])

    for sub in shape.paths:
        if len(sub)<2:
            continue
        closed = sub[0]==sub[-1]
        segments = []
        for a,b in zip(sub,sub[1:]):
            dx,dy = b[0]-a[0],b[1]-a[1]
            length = hypot(dx,dy)
            if length>1e-12:
                segments.append((a,b,-dy/length*radius,dx/length*radius))
        for i,(a,b,u,v) in enumerate(segments):
            x,y = a
            z,w = b
            if not closed and shape.cap=="square":
                if i==0:
                    x,y = x-v,y+u
                if i==len(segments)-1:
                    z,w = z+v,w-u
            add([(x+u,y+v),(x-u,y-v),(z-u,w-v),(z+u,w+v)])
            if not i and not closed:
                if shape.cap=="round":
                    disc(a)
                    disc(segments[-1][1])
                continue
            if shape.join=="round":
                disc(a)
                continue
            _,_,m,n = segments[i-1]
            cross = m*v-n*u
            if abs(cross)<1e-12:
                continue
            side = -1 if cross>0 else 1
            x,y = a
            join = [a,(x+side*m,y+side*n)]
            denom = 1+(m*u+n*v)/(radius*radius)
            if shape.join=="miter" and denom>1e-10:
                sx,sy = (u+m)/denom,(v+n)/denom
                if hypot(sx,sy)<=shape.miter*radius:
                    join.append((x+side*sx,y+side*sy))
            join.append((x+side*u,y+side*v))
            add(join)
    return out


def _edges(paths, mapping, budget):
    budget.spend(sum(len(p) for p in paths))
    points = []
    ends = []
    for path in paths:
        if len(path)>=3:
            points.extend(path)
            if path[0]!=path[-1]:
                points.append(path[0])
            ends.append(len(points)-1)
    if not points:
        return None
    x,y,sx,sy = mapping
    p = (np.asarray(points,dtype=np.float64)-(x,y))*(sx,sy)
    valid = np.ones(len(p),bool)
    valid[ends] = False
    valid = valid[:-1] & (p[1:,1]!=p[:-1,1])
    if not valid.any():
        return None
    return p[:-1][valid],p[1:][valid]


def _coverage(edges, rect, even, work, samples=4):
    """Continuous horizontal spans on subpixel scanlines, accumulated by pixel."""
    left,top,right,bottom = rect
    h,w = bottom-top,right-left
    result = np.zeros((h,w+1),np.float32)
    if edges is None:
        return result[:,:w]
    p,q = edges
    a = np.ceil((np.minimum(p[:,1],q[:,1])-top)*samples-.5).clip(0,h*samples).astype(int)
    b = np.ceil((np.maximum(p[:,1],q[:,1])-top)*samples-.5).clip(0,h*samples).astype(int)
    counts = b-a
    total = int(counts.sum())
    if not total:
        return result[:,:w]
    work[0] -= total
    if total>1500000 or work[0]<0:
        raise ValueError("Vector outlines exceed rendering budget")
    idx = np.repeat(np.arange(len(p)),counts)
    row = np.arange(total)+a[idx]-(counts.cumsum()-counts)[idx]
    dy = q[:,1]-p[:,1]
    xx = p[idx,0]+((row+.5)/samples+top-p[idx,1])*((q[:,0]-p[:,0])/dy)[idx]
    order = np.lexsort((xx,row))
    xx = xx[order].clip(left,right)-left
    yy = row[order]
    winding = np.sign(dy[idx[order]]).astype(np.int32).cumsum()
    # Each closed path contributes zero net winding to every complete row.
    inside = (winding%2!=0) if even else (winding!=0)
    weights = np.diff(inside.astype(np.float32),prepend=np.float32(0))/samples
    start = xx.astype(int)
    frac = xx-start
    np.add.at(result,(yy//samples,start),weights*(1-frac))
    keep = start<w
    np.add.at(result,(yy[keep]//samples,start[keep]+1),weights[keep]*frac[keep])
    np.cumsum(result,axis=1,out=result)
    result[result<1e-6] = 0.
    return result[:,:w].clip(0,1)


def render(board, size=512, square=True, crop=None, exclude=(), include=None, show_hidden=False):
    """Return straight-alpha, bottom-up sRGB samples for Blender image buffers."""
    w,h = dimensions(board,"AUTO",size,size)
    left,top,right,bottom = bounds(board,square,crop)
    sx,sy = w/(right-left),h/(bottom-top)
    mapping = left,top,sx,sy
    output = np.zeros((h,w,4),np.float32)
    budget = Budget(1200000,3500000)
    work = [24000000,160000000]
    exclude = set(exclude)
    include = None if include is None else set(include)
    for index,shape in enumerate(board.shapes):
        if index in exclude or (include is not None and index not in include):
            continue
        if shape.hidden and not show_hidden:
            continue
        for stroke,paint in ((False,shape.fill),(True,shape.stroke)):
            if paint is None:
                continue
            edges = _edges(_stroke(shape,budget) if stroke else shape.paths,mapping,budget)
            if edges is None:
                continue
            p,q = edges
            x0,y0 = np.floor(np.minimum(p.min(axis=0),q.min(axis=0))).clip((0,0),(w,h)).astype(int)
            x1,y1 = np.ceil(np.maximum(p.max(axis=0),q.max(axis=0))).clip((0,0),(w,h)).astype(int)
            if x1<=x0 or y1<=y0:
                continue
            clips = [(_edges(paths,mapping,budget),even) for paths,even in shape.clips]
            work[1] -= int((x1-x0)*(y1-y0)*(len(clips)+1))
            if work[1]<0:
                raise ValueError("Vector area exceeds budget. Choose a smaller resolution")
            for y in range(y0,y1,256):
                end = min(y+256,y1)
                rect = x0,y,x1,end
                alpha = _coverage(edges,rect,shape.even and not stroke,work)
                for clip,even in clips:
                    alpha *= _coverage(clip,rect,even,work)
                if isinstance(paint,Gradient):
                    color = paint.sample(left+(np.arange(x0,x1)[None,:]+.5)/sx,
                                         top+(np.arange(y,end)[:,None]+.5)/sy)
                    alpha *= color[:,:,3]
                    rgb = color[:,:,:3]
                else:
                    alpha *= paint[3]
                    rgb = np.asarray(paint[:3],np.float32)
                dst = output[y:end,x0:x1]
                dst *= (1-alpha[:,:,None])
                dst[:,:,:3] += alpha[:,:,None]*rgb
                dst[:,:,3] += alpha
    np.divide(output[:,:,:3],output[:,:,3:4],out=output[:,:,:3],where=output[:,:,3:4]>1e-7)
    np.clip(output,0,1,out=output)
    return output[::-1]
