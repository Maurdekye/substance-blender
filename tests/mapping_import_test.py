"""Reuse stored UV fills, mask pictures and recorded projector frames."""
import json
from pathlib import Path
import sys
import bpy
import numpy as np

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph,projection
addon.register()
args=sys.argv[sys.argv.index("--")+1:]
files=[p for p in sorted((root/"samples").glob("*.spp")) if not args or p.stem in args]
assert files,"Add projects under samples/"
for path in files:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version=0
    assert bpy.ops.import_scene.painter_spp(filepath=str(path),size="256")=={"FINISHED"}
    obj=bpy.context.object
    count=placed=missed=0
    for slot,mat in enumerate(obj.data.materials):
        obj.active_material_index=slot
        mat.spp_size="256"
        for idx,row in enumerate(mat.spp_source):
            mat.spp_source_index=idx
            for j,ref in enumerate(row.inputs):
                if not ref.image or ref.role not in {"Color","Mask"}:
                    continue
                if ref.projection==0:
                    assert bpy.ops.spp.bitmap(action="LAYER",index=j)=={"FINISHED"}
                    layer=graph.selected(mat)
                    image=layer.mask if ref.role=="Mask" else layer.paint
                    before=projection.rgba(image)
                    assert layer.fill_image==ref.image and layer.fill_settings
                    assert bpy.ops.spp.image_fill(edit=True,**json.loads(layer.fill_settings))=={"FINISHED"}
                    new=graph.selected(mat)
                    after=projection.rgba(new.mask if ref.role=="Mask" else new.paint)
                    difference=np.abs(after-before)
                    assert difference.mean()<.001 and not mat.spp_layers[1].visible,difference.max()
                    count+=1
                elif ref.projection in (4,7):
                    if bpy.ops.spp.bitmap(action="PROJECTED",index=j)!={"FINISHED"}:
                        missed+=1
                        continue
                    layer=graph.selected(mat)
                    image=layer.mask if ref.role=="Mask" else layer.paint
                    before=projection.rgba(image)
                    assert layer.stamp==ref.image
                    assert bpy.ops.spp.projector(action="EDIT")=={"FINISHED"}
                    bpy.context.view_layer.update()
                    assert bpy.ops.spp.projector(action="APPLY")=={"FINISHED"}
                    new=graph.selected(mat)
                    after=projection.rgba(new.mask if ref.role=="Mask" else new.paint)
                    assert np.abs(after-before).mean()<.001
                    placed+=1
    print("PASS",path.name,count,placed,missed,flush=True)
addon.unregister()
