"""Verify surface particle trails, UV seams, isolated parts and reproducible strokes."""
from pathlib import Path
import sys
import time

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import particle_styles as styles, particle_sim as sim, particle_render as raster, path_surface as surfaces


def panels(matrix=None):
    pts = [(x,y,0.) for x in (0.,.5,1.) for y in (0.,1.)]
    pts.extend([(x,y,-.018) for x in (0.,1.) for y in (0.,1.)])
    ids = []
    uv = []
    for i,(u0,u1,v0,v1) in enumerate(((0,.4,0,.48),(.6,1.,0,.48),(0,1,.54,1))):
        off = (0,2,6)[i]
        ids.extend([(off,off+2,off+3),(off,off+3,off+1)])
        uv.extend([[(u0,v0),(u1,v0),(u1,v1)],[(u0,v0),(u1,v1),(u0,v1)]])
    return surfaces.Surface(pts,ids,uv,np.arange(6),np.eye(4) if matrix is None else matrix)



def vertical():
    return panels(np.array(((1.,0.,0.,0.),(0.,0.,-1.,0.),(0.,1.,0.,0.),(0.,0.,0.,1.))))


def verify():
    obj = vertical()
    point = obj.uv_point((.398,.35))
    domain = sim.Domain(obj)
    names = set()
    for kind in styles.NAMES:
        style = styles.settings(kind)
        start = time.perf_counter()
        pen = sim.Simulation(domain,style,1.,321)
        marks = pen.launch(point)
        duration = time.perf_counter()-start
        assert len(marks) and all(np.isfinite(v).all() for v in vars(marks).values())
        again = sim.Simulation(domain,style,1.,321).launch(point)
        assert np.allclose(marks.end,again.end)
        assert np.min(marks.radii)>0 and np.all((marks.alpha>=0)&(marks.alpha<=1.0001))
        assert np.all((marks.time>=0)&(marks.time<=1.00001))
        start = time.perf_counter()
        alpha = raster.coverage(domain,marks,(512,512),style["softness"],False)
        elapsed = time.perf_counter()-start
        print(kind,len(marks),float(alpha.max()),round(float(alpha.sum()),1),
              round(duration,4),round(elapsed,4),flush=True)
        assert 0.<alpha.max()<=1.00001
        assert not alpha[251:].any()
        assert not alpha[:,205:307].any()
        assert alpha[:,:205].any() and alpha[:,307:].any(),kind
        names.add(round(float(alpha.sum()),3))
        if kind=="DRIP":
            assert np.mean(marks.end[:,2])<obj.position(point)[2]-.02
            r = sim.Simulation(domain,styles.settings(kind,gravity=-1.),1.,321).launch(point)
            assert np.mean(r.end[:,2])>obj.position(point)[2]+.02
    assert len(names)==len(styles.NAMES)


def checks():
    # Mirroring is around the object origin even under rotation and nonuniform scale.
    matrix = np.array([[0.,0.,1.,.3],[1.2,0.,0.,-3.],[0.,1.1,0.,-.8],[0.,0.,0.,1.]])
    pts = [(x,y,0.) for y in (-.5,.5) for x in (-.5,.5)]
    faces = np.array([(0,1,3),(0,3,2)])
    mesh = surfaces.Surface(pts,faces,np.asarray(pts)[faces,:2]+.5,[0,1],matrix)
    dom = sim.Domain(mesh)
    cfg = styles.settings("DRIP")
    pos = mesh.uv_point((.21,.65))
    mark = sim.Simulation(dom,cfg,.8,956).launch(pos)
    light = sim.Simulation(dom,cfg,.8,956,.3).launch(pos)
    assert np.max(light.radii)<np.max(mark.radii)*.5
    both = sim.mirrored(dom,mark)
    assert len(both)==2*len(mark)
    ink = raster.cpu(dom,both,(640,384),cfg["softness"])
    assert ink[:,:320].any() and np.max(abs(ink-ink[:,::-1]))<.0001
    assert not ink[:,250:390].any()
    for value in (np.nan,np.inf,-np.inf):
        try:
            styles.settings("DRIP",gravity=value)
        except ValueError:
            continue
        raise AssertionError("Accepted invalid gravity")
    assert styles.settings("DRIP",seed=-5,count=98437)["count"]==96
    assert styles.settings("DRIP",seed=-5,count=98437)["seed"]==0


verify()
checks()
print("PASS particle families, seeds, drip direction, UV seam and disconnected surface")
