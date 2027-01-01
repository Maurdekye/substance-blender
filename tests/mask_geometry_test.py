"""UV border direction and face-ordered position interpolation."""
from pathlib import Path
from types import SimpleNamespace
import sys
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from io_scene_spp import patterns, projection, region_raster

uv = np.array([[[.1,.1],[.9,.1],[.9,.9]],[[.1,.1],[.9,.9],[.1,.9]]],float)
duplicated = np.concatenate((uv,uv[:,::-1],uv,uv))
assert len(patterns.boundary(uv))==len(patterns.boundary(duplicated))==4
assert len(patterns.boundary(np.zeros_like(uv)))==0
basic = patterns.mesh_maps(SimpleNamespace(uv=uv),256,"BORDER")
mirrored = patterns.mesh_maps(SimpleNamespace(uv=duplicated),256,"BORDER")
assert np.array_equal(basic,mirrored)
assert mirrored[128,128]>.39 and mirrored[25,100]==0
# Overlapping areas draw in increasing face order, even when the winding flips.
y = np.concatenate((uv[:,:,1]*.1,.9+uv[:,::-1,1]*.1))
target = SimpleNamespace(uv=duplicated[:4],co=np.stack((0*y,y,0*y),axis=-1))
for size in (32,256):
    visible = region_raster.masks(target.uv,size)>0
    old = patterns.mesh_maps(target,size,"Y")
    assert old[visible].min()>.85
    local = patterns.mesh_maps(target,size,"TILE_HEIGHT")
    assert np.isfinite(local).all() and local[visible].min()==0 and local[visible].max()==1
    flat = SimpleNamespace(uv=uv,co=np.zeros((len(uv),3,3)))
    vertical = patterns.mesh_maps(flat,size,"TILE_HEIGHT")
    assert vertical[3,4]<vertical[-4,4] and vertical[4,3]==vertical[4,-3]
# Mixed face sizes, shared edges, subpixel and off-tile triangles.
rng = np.random.default_rng(21)
points = rng.uniform(-.1,1.1,(3700,1,2))
tri = (points + rng.uniform(-.035,.035,(3700,3,2)))
tri[::97] = uv[0]
tri[::89] = 0
tri[1::41] = tri[::41][:len(tri[1::41]),::-1]
for dtype in (np.float32,np.float64):
    triangles = tri.astype(dtype)
    values = rng.random((len(tri),3))
    for n in (83,128):
        work = np.zeros((n,n),np.float32)
        for index,t in enumerate(triangles):
            for y,x,weights in projection.fragments(t,n):
                work[y,x] = weights@values[index]
        p = region_raster.positions(triangles,values,n)
        assert np.allclose(p,work,rtol=0,atol=1e-6),np.max(abs(p-work))
        assert np.array_equal(p>0,region_raster.masks(triangles.astype(float),n)>0)
print("PASS shared UV borders, flat and overlapping heights, repeated triangles and bounded position batches")
