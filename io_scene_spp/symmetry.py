"""Local mirror axes shared by 3D paint, Polygon Fill and surface particles."""
from itertools import product

import numpy as np

AXES = "XYZ"
LAST = "spp_last_mirror_axes"
OPTIONS = {
    "plane": ("Plane",True),
    "section": ("Intersection",True),
    "cursor": ("Mirrored cursor",True),
    "hide": ("Hide cursor during stroke",True),
}


def mesh(ctx):
    obj = ctx.active_object
    return obj.data if obj and obj.type=="MESH" else None


def active(ctx):
    m = mesh(ctx)
    return "".join(a for a in AXES if getattr(m,"use_mirror_"+a.lower(),False))


def remembered(ctx):
    m = mesh(ctx)
    prior = m.get(LAST,"X") if m else None
    if not isinstance(prior,str) or not prior or any(a not in AXES for a in prior):
        return "X"
    return "".join(a for a in AXES if a in prior)


def label(ctx):
    return active(ctx) or remembered(ctx)


def tip(ctx):
    return "Mirror "+label(ctx)+"    L     •     Right-click for axes and guides"


def option(ctx,key):
    return bool(ctx.scene.get("spp_mirror_"+key,OPTIONS[key][1]))


def change(ctx,action):
    from . import deck,region_tool
    m = mesh(ctx)
    if not m or not m.is_editable:
        raise ValueError("Make the mesh editable before changing symmetry")
    if action in OPTIONS:
        if not ctx.scene.is_editable:
            raise ValueError("Make the scene editable to change guides")
        ctx.scene["spp_mirror_"+action] = not option(ctx,action)
    else:
        axes = active(ctx)
        if action=="TOGGLE":
            selected = "" if axes else remembered(ctx)
        elif action in tuple(AXES):
            selected = "".join(k for k in AXES if (k in axes)!=(k==action))
        elif action=="RESET":
            selected = "X"
        else:
            raise ValueError("Unknown mirror option")
        m[LAST] = selected or axes or "X"
        for key in AXES:
            on = key in selected
            # Texture Paint reads Mesh flags. Also synchronize the paint flags
            # for callers that display Blender's tool settings.
            setattr(m,"use_mirror_"+key.lower(),on)
            setattr(ctx.tool_settings.image_paint,"use_symmetry_"+key.lower(),on)
        if s:=region_tool.active(ctx):
            s.clear()
    deck.refresh(ctx)


def reflections(axes):
    """Each non-identity combination, applied to the original stroke once."""
    return tuple(s for s in product(*((1,-1) if k in axes else (1,) for k in AXES)) if -1 in s)


def section(points,indices,axis):
    """Segments where local coordinate axis == 0, without coplanar triangles.

    Classify vertices first. Only expand positions for intersecting triangles.
    An edge exactly on the plane is included once even on a welded seam.
    """
    coord = points[:,axis]
    coord = coord[indices]
    low,high = coord.min(axis=1),coord.max(axis=1)
    across = (low<0)&(high>0)
    ids = indices[across]
    d = coord[across]
    lines = np.zeros((len(ids),2,3),np.float32)
    # Values exactly on the plane count as positive. This gives two crossing
    # edges both for (-,0,+) and for a strict sign change.
    side = d<0
    for i,j in ((0,1),(1,2),(2,0)):
        hit = side[:,i]!=side[:,j]
        if not hit.any():
            continue
        a,b = points[ids[hit,i]],points[ids[hit,j]]
        t = (d[hit,i]/(d[hit,i]-d[hit,j]))[:,None]
        lines[hit,side[hit,i].astype(np.intp)] = a+(b-a)*t
    on = ((low==0)^(high==0)) & (np.count_nonzero(coord==0,axis=1)==2)
    if on.any():
        pair = indices[on][coord[on]==0].reshape(-1,2)
        edges = np.unique(np.sort(pair,axis=1),axis=0)
        lines = np.concatenate((lines,points[edges]),axis=0)
    lines[:,:,axis] = 0.
    return lines[np.any(lines[:,0]!=lines[:,1],axis=1)].reshape(-1,3)


def corners(low,high,axis):
    """Pad both in-plane axes enough to leave a visible border on thin models."""
    margin = max((high-low).max()*.08,1.e-6)
    a,b = (axis+1)%3,(axis+2)%3
    v = np.zeros((4,3),np.float32)
    v[:,a] = np.where([False,True,True,False],high[a]+margin,low[a]-margin)
    v[:,b] = np.where([False,False,True,True],high[b]+margin,low[b]-margin)
    return v
