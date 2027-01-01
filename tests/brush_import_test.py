"""Check stored presets, embedded tips and pressure curves after .blend reload."""
import json
import sys
from pathlib import Path
import bpy
import numpy as np

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import brush_assets,projection
addon.register()
args=sys.argv[sys.argv.index("--")+1:]
files=[p for p in sorted((root/"samples").glob("*.spp")) if not args or p.stem in args]
assert files,"Add projects under samples/"
for path in files:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version=0
    assert bpy.ops.import_scene.painter_spp(filepath=str(path),size="256")=={"FINISHED"}
    fp=str(root/"work"/"source-tips.blend")
    bpy.ops.wm.save_as_mainfile(filepath=fp,check_existing=False)
    bpy.ops.wm.open_mainfile(filepath=fp)
    obj=bpy.context.object
    recipes=pressure=mapped=0
    seen=set()
    for slot,mat in enumerate(obj.data.materials):
        obj.active_material_index=slot
        for i,row in enumerate(mat.spp_source):
            for op in (row.paint_ops,row.mask_ops):
                for cmd in json.loads(op or "[]"):
                    if len(cmd)<8:
                        continue
                    tip=cmd[7]
                    if "pressure" in tip:
                        assert len(tip["pressure"])==len(cmd[4])
                        assert 0<=min(tip["pressure"])<=max(tip["pressure"])<=1
                        pressure+=1
                    recipes+=1
                    if tip.get("bitmap"):
                        mapped+=1
            for j,preset in enumerate(json.loads(row.tip_settings or "[]")):
                key=preset.get("bitmap",preset["kind"])
                if key in seen:
                    continue
                seen.add(key)
                values=brush_assets.preview(preset,row.inputs)
                assert np.isfinite(values).all() and values.max()>.01
                assert bpy.ops.spp.edit(action="PAINT")=={"FINISHED"}
                assert bpy.ops.spp.edit(action="BRUSH")=={"FINISHED"}
                mat.spp_source_index=i
                assert bpy.ops.spp.brush_tip(mode="SOURCE",index=j)=={"FINISHED"}
                brush=bpy.context.tool_settings.image_paint.brush
                assert brush and brush.asset_data and not brush.library
                image=brush.mask_texture.image
                assert image.packed_file and np.allclose(values,projection.rgba(image)[:,:,0],atol=.005)
                assert bpy.ops.spp.brush_tip(mode="RESTORE")=={"FINISHED"}
                assert bpy.ops.spp.edit(action="EXIT")=={"FINISHED"}
    print("PASS",path.name,recipes,pressure,mapped,len(seen),flush=True)
addon.unregister()
