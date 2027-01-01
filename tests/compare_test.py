"""Measure a rebuilt stack against its own reference cache, with no external renderer."""
from pathlib import Path
import sys
import bpy
import numpy as np
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph,projection,exporter
addon.register()
args=sys.argv[sys.argv.index("--")+1:]
files=[p for p in sorted((root/"samples").glob("*.spp")) if not args or p.stem in args]
assert files,"Add your own .spp copies under samples/"
for path in files:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert bpy.ops.import_scene.painter_spp(filepath=str(path),size="256")=={"FINISHED"}
    obj=bpy.context.active_object
    for j,mat in enumerate(obj.data.materials):
        cache=graph.get_image(mat,1)
        if not cache or list(cache.size)!=[256,256]:
            continue
        obj.active_material_index=j
        mat.spp_rebuild_size="256"
        assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
        areas=np.zeros((256,256),bool)
        for tri in projection.geometry(obj.data,j)[1]:
            for y,x,_ in projection.fragments(tri,256):
                areas[y,x]=True
        if not areas.any():
            continue
        saved=projection.rgba(cache)[:,:,:3]
        for visible in (False,True):
            mat.spp_layers[0].visible=visible
            with exporter.baker(bpy.context,mat,256) as read:
                raw=read("color")
            diff=np.abs(saved[areas]-raw[areas].clip(0,1))
            assert np.isfinite(diff).all()
            print("COMPARE",path.stem,mat.spp_set,visible,areas.sum(),round(float(diff.mean()*255),3),
                  round(float(np.percentile(diff,95)*255),2),flush=True)
            if not visible:
                assert diff.mean()<.015,"Saved composite changed"
        assert bpy.ops.spp.match_color()=={"FINISHED"}
        assert mat.spp_layers[0].reference.packed_file
        with exporter.baker(bpy.context,mat,256) as read:
            corrected=read("color")
        delta=np.abs(saved[areas]-corrected[areas].clip(0,1))
        print("CORRECTION",mat.spp_set,round(float(delta.mean()*255),3),
              round(float(np.percentile(delta,95)*255),2),flush=True)
        assert delta.mean()<.02,"Correction did not match enough of the saved map"
    print("PASS",path.name,flush=True)
addon.unregister()
