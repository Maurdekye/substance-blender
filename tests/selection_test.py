"""Box fills should include a grazing edge, even when the drag is tiny."""
from pathlib import Path
import sys
from types import SimpleNamespace
import json
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from io_scene_spp import replay

uv=np.asarray([[[0,0],[1,0],[0,1]],[[.5,1],[1,.5],[1,1]]],float)
target=object.__new__(replay.Target)
target.uv=uv
target.co=np.pad(2*uv-1,((0,0),(0,0),(0,1)))
target.bvhs={}
target.groups={}
target.raster_cache={}
target.raster_budget=2048
unit=np.eye(4).ravel().tolist()
def ids(box,matrix=None,mirror=None):
    return [int(i) for i,*_ in replay.Target.rectangle(target,box,matrix,mirror)]
small=[[.8,.1],[.801,.102]]
for mat in [None,unit]:
    assert ids(small,mat)==[0]
    assert ids(list(reversed(small)),mat)==[0]
    assert ids([[.53,.55],[.64,.68]],mat)==[]
    assert ids([[.9,.9],[.95,.95]],mat)==[1]
    assert ids([[.3,.1],[.9,.8]],mat)==[0,1]
    assert ids([[.35,.85],[.7,.87]],mat)==[1]
    assert ids([[.32,.662],[.34,.665]],mat)==[0]
# Palette values survive a very small drag. Rectangles crossing the edge of
# a triangle can start entirely outside it.
hit=dict(position0=(.452,.551),position1=(.45,.548),viewType=0,
         granularity=0,color=(1.,1.,1.),duplicateCount=0)
item=dict(_class="DataActionDecal",hits=[hit])
recipe=replay.recipe(dict(items=[item]),True)
assert len(json.loads(recipe)[0][4])==2
a=replay.replay(target,recipe,32,False)
assert a[1,1,0] and not a[30,30,0]
mir=np.diag([-1,1,1,1]).ravel().tolist()
assert ids([[.05,.9],[.09,.91]],unit,mir)==[1]
assert ids(small,[0.]*16)==[]
# One face is beyond the near plane, the other is only partly inside.
target=SimpleNamespace(co=target.co.copy())
target.co[0,:,2]=-2
target.co[1,0,2]=-2
assert ids([[0,0],[1,1]],unit)==[1]
assert ids([[.5,.99],[.53,1]],unit)==[]
assert ids([[.91,.96],[.99,.99]],unit)==[1]
print("PASS Camera and UV box intersection, symmetry, tiny selections and depth clipping")
