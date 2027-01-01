"""Freeze a rebuilt material from each local project with eight-channel comparisons."""
from pathlib import Path
import sys
import bpy
import numpy as np
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph,exporter
addon.register()
args=sys.argv[sys.argv.index("--")+1:]
files=[p for p in sorted((root/"samples").glob("*.spp")) if not args or p.stem in args]
assert files,"Put your own project copies in samples/"
for n,path in enumerate(files):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version=0
    assert bpy.ops.import_scene.painter_spp(filepath=str(path),size="256")=={"FINISHED"}
    obj=bpy.context.active_object
    index=max(range(len(obj.material_slots)),key=lambda i:len(obj.material_slots[i].material.spp_source))
    obj.active_material_index=index
    mat=obj.active_material
    if not mat.spp_source:
        continue
    mat.spp_rebuild_size="256"
    assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
    mat.spp_display_channel="rough"
    with exporter.baker(bpy.context,mat,256) as read:
        expected={k:read(k) for k,*_ in graph.CHANNEL_INFO}
    assert bpy.ops.spp.bake_snapshot(size="256")=={"FINISHED"}
    out=str(root/"work"/f"snapshot-source-{n}.blend")
    bpy.ops.wm.save_as_mainfile(filepath=out,check_existing=False)
    bpy.ops.wm.open_mainfile(filepath=out)
    obj=bpy.context.active_object
    snapshot=obj.active_material
    assert not snapshot.spp_layers and snapshot.spp_ready
    worst=0.
    with exporter.baker(bpy.context,snapshot,256) as read:
        for k,_,flag,*_ in graph.CHANNEL_INFO:
            assert graph.get_image(snapshot,flag).packed_file
            target=expected[k]
            if k not in {"height","normal"}:
                target=target.clip(0,1)
            delta=np.abs(target-read(k))
            assert delta.mean()<.003,(k,delta.max(),delta.mean())
            worst=max(float(delta.mean()),worst)
    assert bpy.ops.spp.compare_slot()=={"FINISHED"}
    assert obj.active_material.spp_display_channel=="rough"
    assert obj.active_material.spp_layers[0].source=="REBUILD"
    print("PASS",path.name,len(expected),worst,flush=True)
addon.unregister()
