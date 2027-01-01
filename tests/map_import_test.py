"""Exercise optional mesh-map import and on-demand reads with local samples."""
import sys
from pathlib import Path
import bpy
import numpy as np

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph,projection
addon.register()
args=sys.argv[sys.argv.index("--")+1:]
files=[p for p in sorted((root/"samples").glob("*.spp")) if not args or p.stem in args]
assert files,"Place your project copies in samples/"
for path in files:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version=0
    assert bpy.ops.import_scene.painter_spp(filepath=str(path),size="256",maps="256",
                                          inputs=False)=={"FINISHED"}
    obj=bpy.context.object
    total=0
    for i,mat in enumerate(obj.data.materials):
        obj.active_material_index=i
        if not mat.spp_mesh_maps:
            continue
        count=len(mat.spp_mesh_maps)
        total+=count
        for idx,entry in enumerate(mat.spp_mesh_maps):
            assert entry.image.packed_file and max(entry.image.size)<=256
            assert np.isfinite(projection.rgba(entry.image)).all()
            mat.spp_mesh_index=idx
            assert bpy.ops.spp.use_mesh_map(mode="MASK")=={"FINISHED"}
            assert graph.selected(mat).mask and len(graph.selected(mat).masks)==idx
        last=mat.spp_mesh_maps[-1]
        pixels=projection.rgba(last.image)
        assert bpy.ops.spp.use_mesh_map(mode="REMOVE")=={"FINISHED"}
        assert bpy.ops.spp.load_mesh_maps(filepath=str(path),size="256")=={"FINISHED"}
        assert len(mat.spp_mesh_maps)==count
        assert np.array_equal(pixels,projection.rgba(mat.spp_mesh_maps[-1].image))
    if total:
        fn=str(root/"work"/"maps.blend")
        bpy.ops.wm.save_as_mainfile(filepath=fn,check_existing=False)
        bpy.ops.wm.open_mainfile(filepath=fn)
        items=[entry for m in bpy.context.object.data.materials for entry in m.spp_mesh_maps]
        assert all(e.image.packed_file for e in items) and len(items)==total
    print("PASS",path.name,total,flush=True)
addon.unregister()
