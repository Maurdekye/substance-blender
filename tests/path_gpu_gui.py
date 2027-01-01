"""Compare live path previews on UV triangles to baked Blender pixel coverage."""
from pathlib import Path
import sys
import traceback
from types import SimpleNamespace

import bpy
import gpu
import numpy as np

required = {"--factory-startup","--disable-autoexec","--path_gpu-test"}
if bpy.app.background or bpy.data.filepath or not required.issubset(sys.argv):
    raise RuntimeError("Run only in a disposable window as described in docs/testing.md")

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from io_scene_spp import path_curve as curves, path_surface as surfaces, path_raster as raster
from io_scene_spp import path_layers as paths, path_preview, region_gpu, path_render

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



def test():
    obj = panels()
    left = obj.uv_point((.055,.157))
    middle = obj.uv_point((.385,.324))
    right = obj.uv_point((.924,.228))
    middle.pressure = .51
    left.pressure = .25
    curve = curves.build(obj,[left,middle,right],step=.005)
    n = 512
    view = SimpleNamespace(region_to_view=lambda x,y:(x/n,y/n))
    ctx = SimpleNamespace(area=SimpleNamespace(type="IMAGE_EDITOR"),
                          region=SimpleNamespace(width=n,height=n,view2d=view))
    gpu_texture = gpu.types.GPUTexture((n,n),format="RGBA32F")
    live = path_preview.Preview()
    path_preview.shader(False)
    for mode,props in (("SOLID",{}),("DOUBLE",dict(mirror=True,offset=.2)),
            ("TEXT",dict(text="RIBBON",fit="STRETCH",flip=True)),
            ("BRUSH",dict(stroke="DABS",spacing=.66,align="END")),
            ("DECAL",dict(fit="COUNT",repeat=3,mirror=True)),
            ("BRAID",dict(pressure_flow=True,feather=.07)),
            ("SCALLOP",dict(fit="ONCE",align="CENTER"))):
        options = paths.checked(dict(source=mode,width=.078,**props))
        if mode=="BRUSH":
            ink = paths.thread(False)
        elif mode=="DECAL":
            ink = np.zeros((48,256,4),"f")
            ink[:,:,0] = 1.
            ink[:,:,3] = np.linspace(0.,1.,256)
        else:
            ink = paths.texture(options)
        reference = raster.rasterize(obj,curve,n,options,ink)
        actual = path_render.bake(obj,curve,n,options,ink)
        loss = abs(actual-reference)
        if reference.ndim==3:
            loss[:,:,:3] *= reference[:,:,3:]
        print("BAKE",mode,loss.mean(),loss.max(),flush=True)
        assert loss.mean()<.000005 and loss.max()<.01,loss.max()
        if reference.ndim==3:
            reference = reference[:,:,3]
        with region_gpu.render(gpu_texture) as frame:
            live.draw(ctx,obj,curve,options,ink,False)
            assert not live.disabled
            raw = frame.read_color(0,0,n,n,4,0,"FLOAT")
            raw.dimensions = n*n*4
            values = np.asarray(raw).reshape(n,n,4).copy()[:,:,3]/.94
        assert values[264:].max()==0.
        use = (values>0.)|(reference>0.)
        error = np.abs(reference-values)
        print(mode,"mean",error[use].mean(),"max",error.max(),"ratio",values.sum()/reference.sum(),flush=True)
        assert use.sum()>10 and error[use].mean()<.025
    # A lettered strip on a curved surface crossing the U seam and render tiles.
    bpy.ops.mesh.primitive_uv_sphere_add(segments=64,ring_count=32)
    sphere = bpy.context.active_object
    sphere.data.materials.append(bpy.data.materials.new("Target"))
    sphere.scale = (1.,1.15,.85)
    bpy.context.view_layer.update()
    obj = surfaces.capture(bpy.context)
    points = [obj.uv_point(p) for p in [(.87,.37),(.985,.58),(.07,.53),(.131,.46)]]
    assert all(points)
    points[1].pressure = .6
    curve = curves.build(obj,points,step=.009)
    for style in ("TEXT","DOUBLE","BRAID"):
        options = paths.checked(dict(source=style,text="SURFACE",fit="STRETCH" if style=="TEXT" else "AUTO",
                                    width=.094))
        ink = paths.texture(options)
        reference = raster.rasterize(obj,curve,(2048,1024),options,ink)
        actual = path_render.bake(obj,curve,(2048,1024),options,ink)
        loss = abs(actual-reference)
        assert np.count_nonzero(actual[:,:256])>300 and np.count_nonzero(actual[:,-256:])>300
        print("SPHERE",style,"max",loss.max(),"mean",loss.mean(),"outliers",np.count_nonzero(loss>.005),flush=True)
        assert loss.mean()<.00001 and np.count_nonzero(loss>.005)<100
    print("PASS GUI live paths, CPU and tiled GPU coverage on split UVs and a curved mesh",flush=True)


def task():
    try:
        test()
    except Exception:
        traceback.print_exc()
    bpy.ops.wm.quit_blender()

bpy.context.preferences.view.show_splash = False
bpy.app.timers.register(task,first_interval=.8)
