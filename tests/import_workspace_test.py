"""Reconstruct while importing, with a bounded map size and per-slot UV audit."""
from pathlib import Path
import sys
import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
import io_scene_spp as addon
from io_scene_spp import graph, sets, projection

addon.register()
args = sys.argv[sys.argv.index("--")+1:]
files = [p for p in sorted((root / "samples").glob("*.spp")) if not args or p.stem in args]
assert files, "Use your own trusted .spp copies in samples/"
for path in files:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert bpy.ops.import_scene.painter_spp(filepath=str(path), size="256", layers="OBJECT",
                                             rebuild_size="256", open_workspace=True) == {"FINISHED"}
    ob = bpy.context.active_object
    count = 0
    invalid = set(ob.get("_spp_bad_uv", ()))
    for i, slot in enumerate(ob.material_slots):
        mat = slot.material
        if mat.spp_source:
            assert len(mat.spp_layers) == len(mat.spp_source)+1
            assert mat.spp_layers[0].source == "REBUILD" and mat.spp_layers[0].folder
            count += len(mat.spp_source)
        p, uv = projection.geometry(ob.data, i)
        if len(uv):
            u, v, w = uv.transpose(1, 0, 2)
            assert (i in invalid) == bool((np.abs(np.linalg.det(np.stack((v-u, w-u), axis=1))) < 1e-14).all())
    print("PASS import and rebuild", path.name, count, "rows", len(invalid), "degenerate UV slots", flush=True)
addon.unregister()
