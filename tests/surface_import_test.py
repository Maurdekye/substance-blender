"""Verify exposed material parameters and live tiles on compatible local projects."""
from collections import Counter
from pathlib import Path
import sys
import json

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
import io_scene_spp as addon
from io_scene_spp import graph, surface, exporter, finishes, effects, project

args = sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
files = [p for p in sorted((root / "samples").glob("*.spp")) if not args or p.stem in args]
assert files, "Add local project copies under samples/"
addon.register()
seen = Counter()
for file in files:
    with project.open_project(file) as archive:
        source = project.load(archive)
    expected = Counter()
    for src in source.materials:
        for stack in source.sets[src.uid]["stacks"]:
            for _, row in project.walk(stack["stack"]["items"]):
                for a in row["actions"]["items"]:
                    if not a["enabled"] or a["_class"] != "DataActionFill" or a.get("projection", 0) != 0:
                        continue
                    for value in a["sources"]:
                        if value["_class"] != "DataSourceProcedural":
                            continue
                        name, _ = effects.settings(value["procedural"])
                        if name in finishes.SOURCE and a["channelTypes"] & value["channelTypes"]:
                            expected[finishes.SOURCE[name]] += 1
    if not expected:
        continue
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    assert bpy.ops.import_scene.painter_spp(filepath=str(file), size="256") == {"FINISHED"}
    obj = bpy.context.active_object
    found = Counter()
    tiles = {}
    for i, mat in enumerate(obj.data.materials):
        records = [(j, json.loads(row["surface_recipe"])) for j, row in enumerate(mat.spp_source)
                   if "surface_recipe" in row]
        if not records:
            continue
        obj.active_material_index = i
        mat.spp_rebuild_size = "256"
        assert bpy.ops.spp.rebuild_stack() == {"FINISHED"}
        for j, info in records:
            layer = mat.spp_layers[j+1]
            kind = info["kind"]
            assert layer.finish == kind and layer.original_index == j
            assert layer.finish_tile.packed_file and layer.finish_normal.packed_file
            assert np.allclose(layer.finish_scale, info["scale"])
            assert np.allclose(layer.finish_offset, info["offset"])
            assert layer.finish_tile == tiles.setdefault(kind, layer.finish_tile)
            assert not (layer.finish_flags & ~info["flags"])
            assert "Approximate" in layer.note
            found[kind] += 1
        images = set(bpy.data.images)
        with exporter.baker(bpy.context, mat, 256) as read:
            for key in ("color", "normal", "height", "rough"):
                assert np.isfinite(read(key)).all()
        assert set(bpy.data.images) == images
    assert found == expected, (found, expected)
    path = str(root / "work" / "surfaces.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path, check_existing=False)
    bpy.ops.wm.open_mainfile(filepath=path)
    reopened = Counter()
    for mat in bpy.context.active_object.data.materials:
        graph.build(mat)
        for layer in mat.spp_layers:
            if layer.finish_tile:
                assert layer.finish_tile.packed_file and layer.finish_normal.packed_file
                assert layer.finish_tile == surface.image(layer.finish)
                reopened[layer.finish] += 1
    assert found == reopened
    seen.update(found)
    print("PASS", file.name, sum(found.values()), "rows", len(tiles), "unique tile pairs", flush=True)
assert seen, "Supply a project containing compatible surface materials"
print("PASS", dict(seen))
addon.unregister()
