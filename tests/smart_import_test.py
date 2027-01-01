"""Check adaptive masks on each supplied project's editable first tile."""
from pathlib import Path
import sys
from time import perf_counter

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph, mask_tools, projection, region_raster, smart_masks, workspace

addon.register()
ctx = bpy.context
args = sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
files = [p for p in sorted((root/"samples").glob("*.spp")) if not args or p.stem in args]
assert files,"Add project copies under samples/"
total = stitched = faded = 0
elapsed = [0.,0.]
for file in files:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert bpy.ops.import_scene.painter_spp(filepath=str(file),size="256",inputs=False,
                                            polygons=True,unassigned=False)=={"FINISHED"}
    obj = ctx.active_object
    key = "STITCH"
    with workspace.override(ctx,workspace.viewport(ctx)):
        for slot,mat in enumerate(obj.data.materials):
            obj.active_material_index = slot
            _,uv = projection.geometry(obj.data,slot)
            if not len(uv):
                continue
            mat.spp_size = "512"
            occupied = region_raster.masks(uv,512).astype(bool)
            if not occupied.any():
                continue
            total += 1
            result = []
            for idx,preset in enumerate((key,"HEM")):
                start = perf_counter()
                assert bpy.ops.spp.drop(tab="MASK",key=preset,masked=True)=={"FINISHED"}
                elapsed[idx] += perf_counter()-start
                layer = graph.selected(mat)
                assert layer.mask and all(s.live or s.image.packed_file for s in layer.masks)
                values = mask_tools.coverage(layer)[occupied]
                assert np.isfinite(values).all() and 0<=values.min()<=values.max()<=1
                present = int(np.count_nonzero(values>.01))
                result.append(present)
                if idx==0:
                    stitched += bool(present)
                    if key=="STITCH":
                        key = smart_masks.save(obj,layer,ctx.scene,"Top seam")
                        d,planes = smart_masks.read(ctx.scene,key)
                        assert not planes and d["rows"][1]["recipe"]["kind"]=="STITCH"
                else:
                    faded += bool(present)
                    assert layer.masks[-1].live
            print("MASKS",total,len(uv),int(occupied.sum()),*result,flush=True)
assert total
print("PASS SMART",total,"sets",stitched,"with stitches,",faded,"with fades.",elapsed,flush=True)
addon.unregister()
