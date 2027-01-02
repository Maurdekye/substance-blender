"""Compare batched polygon coverage to individual, ordered UV fragments."""
from pathlib import Path
import sys
from types import SimpleNamespace

import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from io_scene_spp import fill_raster, projection, replay


def expected(uv,indices,size):
    ref = []
    for index in indices:
        for y,x,_ in projection.fragments(uv[index],size):
            ref.append(y*size+x)
    return np.concatenate(ref) if ref else np.empty(0,np.int32)


def coverage(uv,size,batch):
    order = np.arange(len(uv),dtype=np.int32)
    ref = expected(uv,order,size)
    parts = list(fill_raster.pixels(uv,order,size,batch))
    assert all(len(x)<=batch and x.dtype==np.int32 for x in parts)
    hits = np.concatenate(parts) if parts else []
    np.testing.assert_array_equal(hits,ref)
    return len(ref)


rng = np.random.default_rng(710)
uv = np.array([
    [[0,0],[1,0],[1,1]],[[0,0],[1,1],[0,1]],[[1,1],[1,0],[0,0]],
    [[-1,-2],[1.5,.5],[.5,1.5]],[[1,1],[1,1],[1,1]],
    [[.5,.2],[.5,.3],[.5,.4]],[[.4,.5],[.5,.5],[.8,.500000000001]],
    [[2,2],[2,3],[3,3]],[[-2,-2],[-1,0],[0,-1]],
    [[.125,.125],[.5,.125],[.5,.5]],
],float)
total = 0
for size,batch in [(4,1),(17,19),(255,3039),(512,98304)]:
    total += coverage(uv,size,batch)
for n in (31,16415):
    base = rng.uniform(-.03,1.03,(n,1,2))
    triangles = base+rng.normal(0,.014,(n,3,2))
    total += coverage(triangles,128,4117)
assert total>500000

faces = set(range(len(uv)))
target = SimpleNamespace(uv=uv,raster_cache={},raster_budget=150000)
canvas = np.zeros((128,128,4),np.float32)
ref = expected(uv,faces,len(canvas))
for ink in ((1,0,0,1),(1,.5,.25,1)):
    assert fill_raster.fill(target,canvas,faces,ink)==len(ref)
    assert (canvas==ink).all() and len(target.raster_cache)==1
assert target.raster_budget==150000-len(faces)-64-len(ref)
# A different resolution never reuses an old entry. A tight budget streams.
target.raster_budget = 1
canvas = np.zeros((256,256,4),np.float32)
assert fill_raster.fill(target,canvas,faces,ink)==len(expected(uv,faces,len(canvas)))
assert (canvas==ink).all() and len(target.raster_cache)==1
assert fill_raster.fill(target,canvas,set(),ink)==0
assert fill_raster.fill(target,canvas,{7},ink)==0
# A second, smaller selection over an earlier fill must win on shared pixels.
target = object.__new__(replay.Target)
target.uv = uv[:2]
target.bvhs,target.groups,target.raster_cache,target.raster_budget = {},{},{},4096
recipe = [[1,[1,0,0],None,None,[[.75,.25]],0,1],
          [1,[0,1,0],None,None,[[.25,.75]],0,1]]
image = replay.replay(target,recipe,32)
assert image[5,25,0]>.99 and image[25,5,1]>.99 and image[9,9,1]>.99
assert not image[9,9,0]
print("PASS batched UV fills",total,"ordered fragment comparisons")
