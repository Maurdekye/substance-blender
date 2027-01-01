"""Unpack original Levels actions in stacks with no assigned scene material."""
import json
from pathlib import Path
import sys
import bpy
import numpy as np
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import mask_tools,graph,exporter
addon.register()
args=sys.argv[sys.argv.index("--")+1:]
files=[p for p in sorted((root/"samples").glob("*.spp")) if not args or p.stem in args]
assert files,"Add projects under samples/"
for path in files:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version=0
    assert bpy.ops.import_scene.painter_spp(filepath=str(path),size="256")=={"FINISHED"}
    obj=bpy.context.object
    mat=obj.active_material
    mat.spp_rebuild_size="256"
    report=mat.spp_report
    count=0
    for i,spare in enumerate(report.spp_unassigned):
        found=[(j+1,step) for j,row in enumerate(spare.spp_source)
               for step in json.loads(row.mask_plan or "[]") if step[0]=="levels"]
        if not found:
            continue
        report.spp_unassigned_index=i
        assert bpy.ops.spp.copy_unassigned()=={"FINISHED"}
        for index in dict.fromkeys(j for j,_ in found):
            mat.spp_index=index
            layer=graph.selected(mat)
            assert layer.original_uid==spare.uid and layer.original_index==index-1
            before=mask_tools.coverage(layer)
            assert bpy.ops.spp.unpack_mask()=={"FINISHED"}
            steps=[item for item in layer.masks if item.live and item.name=="Levels"]
            assert len(steps)==sum(1 for j,_ in found if j==index)
            value=mask_tools.coverage(layer)
            err=np.abs(value-before).mean()
            print("LEVELS",index,len(steps),err,flush=True)
            assert err<.02
            with exporter.baker(bpy.context,mat,256) as read:
                rendered=read("mask")
            assert np.abs(rendered-value).mean()<.005
            count+=len(steps)
        mat.spp_index=0
        assert bpy.ops.spp.discard_folder()=={"FINISHED"}
    print("PASS",path.name,count,flush=True)
addon.unregister()
