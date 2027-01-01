"""Compare analytic particle coverage on the CPU and the GPU."""
from pathlib import Path
import sys
import traceback

import bpy
import gpu
import numpy as np

required = {"--factory-startup","--disable-autoexec","--particle_gpu-test"}
if bpy.app.background or bpy.data.filepath or not required.issubset(sys.argv):
    raise RuntimeError("Run only in a disposable window as described in docs/testing.md")

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from io_scene_spp import (path_surface as surfaces, particle_gpu as solver, particle_styles as styles,
                          particle_sim as sim, particle_render as raster)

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



def test():
    import time
    shader = solver.make_shader()
    obj = vertical()
    plane,point = sim.Domain(obj),obj.uv_point((.398,.35))
    bpy.ops.mesh.primitive_uv_sphere_add(segments=56,ring_count=32)
    sphere = bpy.context.active_object
    sphere.data.materials.append(bpy.data.materials.new("Particle surface"))
    sphere.scale = (1.,.91,1.3)
    bpy.context.view_layer.update()
    mesh = surfaces.capture(bpy.context)
    curved,pole = sim.Domain(mesh),mesh.uv_point((.998,.60))
    for domain,p,size in [(plane,point,(512,512)),(curved,pole,(1024,512))]:
        for kind in styles.NAMES:
            cfg = styles.settings(kind)
            t = time.perf_counter()
            marks = sim.Simulation(domain,cfg,1.,919).launch(p)
            dt = time.perf_counter()-t
            t = time.perf_counter()
            cpu = raster.cpu(domain,marks,size,cfg["softness"])
            dt2 = time.perf_counter()-t
            t = time.perf_counter()
            gpu = solver.bake(domain,marks,size,cfg["softness"],shader)
            dt3 = time.perf_counter()-t
            loss = abs(gpu-cpu)
            print("PAINT",size[0],kind,len(marks),round(dt,4),round(dt2,4),round(dt3,4),
                  np.max(loss),loss.mean(),np.count_nonzero(loss>.01),flush=True)
            assert loss.mean()<.000005 and np.count_nonzero(loss>.01)<12
            if domain==plane:
                assert not gpu[251:].any() and not gpu[:,205:307].any()
            elif kind in {"WEB","CRACK","GROW"}:
                assert gpu[:,:45].any() and gpu[:,-45:].any()
    # A full-size export should agree with a half-size rendering in coverage.
    cfg = styles.settings("WEB")
    marks = sim.Simulation(curved,cfg,1.,312).launch(pole)
    small = solver.bake(curved,marks,(2048,2048),cfg["softness"],shader)
    t = time.perf_counter()
    large = solver.bake(curved,marks,(4096,4096),cfg["softness"],shader)
    print("4K GPU seconds",round(time.perf_counter()-t,4),flush=True)
    assert np.isfinite(large).all() and large.max()>.75
    diff = abs(large.reshape(2048,2,2048,2).mean(axis=(1,3))-small)
    assert diff.mean()<.001 and .9<large.sum()/(4*small.sum())<1.12
    print("PASS GUI particle renderer, 19 families, split UVs, curved mesh and 4K",flush=True)


def task():
    try:
        test()
    except Exception:
        traceback.print_exc()
    bpy.ops.wm.quit_blender()

bpy.context.preferences.view.show_splash = False
bpy.app.timers.register(task,first_interval=.8)
