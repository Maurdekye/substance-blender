"""Exercise interactive mask regeneration on local project copies."""
from pathlib import Path
import sys
from time import perf_counter

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import (graph, mask_tools, pattern_edit as edit, pattern_transform as transform,
                          projection, region_raster, targets, workspace)

addon.register()
ctx = bpy.context
args = sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
files = [p for p in sorted((root/"samples").glob("*.spp")) if not args or p.stem in args]
assert files,"Add project copies under samples/"

changed = []
timings = []
for file in files:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert bpy.ops.import_scene.painter_spp(filepath=str(file),size="256",inputs=False,
                                            polygons=True,unassigned=False)=={"FINISHED"}
    obj = ctx.active_object
    with workspace.override(ctx,workspace.viewport(ctx)):
        for slot,mat in enumerate(obj.data.materials):
            obj.active_material_index = slot
            _,uv = projection.geometry(obj.data,slot)
            if not len(uv):
                continue
            side = 1024
            mat.spp_size = str(side)
            occupied = region_raster.masks(uv,side).astype(bool)
            if not occupied.any():
                continue
            pixels = []
            for preset in ("STITCH","DOTS"):
                assert bpy.ops.spp.drop(tab="MASK",key=preset,masked=True)=={"FINISHED"}
                layer = graph.selected(mat)
                original = mask_tools.coverage(layer)
                assert len(layer.masks)==1 and original.shape==occupied.shape
                plan = edit.Adjustment(ctx)
                def change(v):
                    if preset=="STITCH":
                        edit.assign(plan.data,"inset",v)
                    else:
                        plan.data = transform.change(plan.before,"SIZE",(.4,.6),(.5,.7),
                                                     (.4+v*.01,.6+v*.01))
                count = len(bpy.data.images)
                change(16)
                t0 = perf_counter()
                plan.update(ctx)
                t1 = perf_counter()
                change(13)
                plan.update(ctx)
                t2 = perf_counter()
                assert plan.proxy.size[0]==512 and plan.node.image==plan.proxy
                assert np.array_equal(original,mask_tools.coverage(layer))
                t3 = perf_counter()
                assert not plan.commit(ctx)
                timings.append((t1-t0,t2-t1,perf_counter()-t3))
                assert not edit._current and len(layer.masks)==1 and len(bpy.data.images)==count
                image = targets.current(mat)[0]
                assert image and image.packed_file and tuple(image.size)==(side,side)
                values = mask_tools.coverage(layer)
                assert np.isfinite(values).all() and 0<=values.min()<=values.max()<=1
                pixels.append(np.count_nonzero(np.abs(values-original)[occupied]>.01))
            changed.append(pixels)
            print("TUNED",len(changed),*pixels,flush=True)
assert changed
print("PASS PATTERN",len(changed),"sets, changed on",
      *np.count_nonzero(changed,axis=0),"respectively. Median ms for first update, repeated update and commit",
      np.round(1000*np.median(timings,axis=0),2),flush=True)
addon.unregister()
