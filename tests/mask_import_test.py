"""Verify source actions against the composite produced by the same reader."""
from pathlib import Path
import json
import os
import sys
import bpy
import numpy as np

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph,mask_tools,mask_history,projection,mask_stack,targets
addon.register()
args=sys.argv[sys.argv.index("--")+1:]
individual="--individual" in args
args=[v for v in args if v!="--individual"]
files=[p for p in sorted((root/"samples").glob("*.spp")) if not args or p.stem in args]
assert files,"Add projects under samples/"
for path in files:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version=0
    assert bpy.ops.import_scene.painter_spp(filepath=str(path),size="256")=={"FINISHED"}
    obj=bpy.context.object
    count=items=filters=solids=selected=0
    errors=[]
    print("BEGIN",path.name,"individual",individual,flush=True)
    for slot,mat in enumerate(obj.data.materials):
        obj.active_material_index=slot
        mat.spp_rebuild_size="256"
        assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
        for i,layer in enumerate(mat.spp_layers):
            found=mask_history.find_source(layer)
            if not found:
                continue
            row=found[1]
            plan=json.loads(row.mask_plan)
            if not any(t[0] in ("stroke","filter","pattern","image","uniform","levels") for t in plan):
                continue
            mat.spp_index=i
            old=layer.mask
            before=projection.rgba(old)[:,:,0]
            status=bpy.ops.spp.effect(action="UNPACK",paint=True,individual=individual)
            if status!={"FINISHED"}:
                assert "Initial mask" in layer.note,(layer.name,layer.note)
                continue
            assert layer.unpacked and not layer.masks[-1].visible and layer.masks[-1].image==old
            assert mat.spp_target=="EFFECT" and layer.mask_index==len(layer.masks)-2
            step=mask_stack.active(layer)
            assert step.visible and targets.current(mat)[0]==step.image
            if step.image:
                assert tuple(old.size)==tuple(step.image.size)
                assert bpy.context.tool_settings.image_paint.canvas==step.image
                assert bpy.ops.spp.edit(action="EXIT")=={"FINISHED"}
                selected+=1
            if individual and row.mask_breaks:
                assert sum(int(item.use_alpha) for item in layer.masks)<=len(json.loads(row.mask_breaks))
            rebuilt=mask_tools.coverage(layer)
            errors.append(float(np.abs(before-rebuilt).mean()))
            assert np.isfinite(rebuilt).all() and errors[-1]<.02,(slot,i,errors[-1])
            layer.masks[-1].visible=True
            assert np.allclose(before,mask_tools.coverage(layer),atol=.001)
            layer.masks[-1].visible=False
            count+=1
            items+=len(layer.masks)-1
            filters+=sum(int(step.live) for step in layer.masks)
            solids+=sum(int(step.solid) for step in layer.masks)
    filename=str(root/"work"/(("individual" if individual else "unpacked")+f"-{os.getpid()}.blend"))
    bpy.ops.wm.save_as_mainfile(filepath=filename,check_existing=False)
    bpy.ops.wm.open_mainfile(filepath=filename)
    layers=[l for m in bpy.context.object.data.materials for l in m.spp_layers if l.unpacked]
    assert len(layers)==count
    assert all(item.live or item.solid or (item.image and item.image.packed_file) for l in layers for item in l.masks)
    print("PASS",path.name,count,items,filters,solids,selected,max(errors,default=0),flush=True)
addon.unregister()
