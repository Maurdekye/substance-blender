"""Reference coverage, welded boundaries, UV seams, loops and quad patches."""
from pathlib import Path
import sys

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import region_components as links, region_raster, projection, selection

def lattice(w,h):
    coords=np.stack(np.meshgrid(np.arange(w+1)/w,np.arange(h+1)/h),axis=2)
    a,b,c,d=[part.reshape(-1,2) for part in (coords[:-1,:-1],coords[:-1,1:],coords[1:,1:],coords[1:,:-1])]
    return np.stack((a,b,c,c,d,a),axis=1).reshape(-1,3,2)

def coverage(triangles,size):
    out = np.zeros((size,size),np.float32)
    for triangle in triangles:
        for y,x,_ in projection.fragments(triangle,size):
            out[y,x] = 1
    return out

def check():
    rng = np.random.default_rng(9517)
    for n in (1,3,7,22):
        for _ in range(5):
            uv = rng.random((n,3,2))*1.4-.2
            assert np.array_equal(region_raster.masks(uv,36,limit=113),coverage(uv,36))
            reference = coverage(uv,72).reshape(36,2,36,2).mean((1,3))
            assert np.array_equal(region_raster.masks(uv,36,antialias=True,limit=191),reference)

    uv = lattice(9,7)
    weld = links.weld(uv)
    assert len(np.unique(links.connected(weld)))==1
    seam = uv.copy()
    seam[uv.mean(1)[:,0]<.5, :,0] -= .12
    assert len(np.unique(links.connected(links.weld(seam))))==2
    for aa in [False,True]:
        assert region_raster.masks(uv,157,124,aa).min()==1
    labels = np.repeat(np.arange(63),2)
    quads = links.Quads(weld,labels)
    assert len(quads.faces)==63
    seed = 2*(3*9+4)
    heading = quads.heading(seed,uv,(.546,.5))
    def pick(index=seed,**kwargs):
        return set(labels[quads.region(seed,heading,end=index,**kwargs)].tolist())
    assert pick()==set(range(27,36)),pick()
    assert pick(2*11)==set(range(9,36))
    assert pick(2*11,partial=True)=={11,12,13,20,21,22,29,30,31}
    assert pick(2*11,partial=True,primary=True)=={29,30,31}
    assert len(pick(2*11,partial=True,extend=True))==25
    assert len(pick(2*11,extend=True))==45
    assert len(quads.region(seed,(heading+1)%4))==14
    assert len(links.Quads(weld,np.arange(len(weld))).faces)==0
    assert links.neighbors(np.array([[0,1,2,3],[1,0,4,5],[0,1,5,6]]))[0,0]==-1
    ring = np.array([[i,(i+1)%8,8+(i+1)%8,8+i] for i in range(8)])
    assert len(list(links.stripe(0,1,links.neighbors(ring))))==8

check()
print("PASS subpixel union, bounded coverage, non-manifold edges, wrapped loops, UV islands and quad patches")
