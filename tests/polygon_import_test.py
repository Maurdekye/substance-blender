"""Check polygon recovery and all UV loops on local copies of Painter projects."""
from collections import Counter
from pathlib import Path
import sys
import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
import io_scene_spp as addon
from io_scene_spp import topology, project, replay

addon.register()
args = sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
files = [p for p in sorted((root / "samples").glob("*.spp")) if not args or p.stem in args]
assert files, "Add local project copies under samples/"
combined = Counter()
for path in files:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    with project.open_project(path) as archive:
        parts = project.load(archive).surfaces
    loops, offsets, polygons, ids, removed = topology.layout(parts, True)
    tloops, toffsets, tpolygons, tids, _ = topology.layout(parts, False)
    sizes = np.diff(np.r_[offsets, len(loops)])
    assert np.all(sizes >= 3) and len(tloops) == (sizes - 2).sum() * 3
    assert bpy.ops.import_scene.painter_spp(filepath=str(path), size="256", inputs=False,
                                             polygons=True, unassigned=False) == {"FINISHED"}
    active = bpy.context.active_object
    m = active.data
    assert len(m.vertices) == sum(len(p.vertices) for p in parts)
    assert len(m.polygons) == len(offsets) and len(m.loop_triangles) == len(toffsets)
    slot = np.empty(len(m.polygons), np.int32)
    m.polygons.foreach_get("material_index", slot)
    assert np.array_equal(slot, np.asarray([p.material for p in parts])[ids - 1])
    stored = max(len(p.uv_sets) for p in parts)
    assert len(m.uv_layers) in {stored,stored+1}
    source = []
    for index in range(stored):
        uv = m.uv_layers[index]
        expected = np.concatenate([p.uv_sets[index] if len(p.uv_sets)>index else
                                   np.zeros((len(p.vertices),2),np.float32) for p in parts])[loops]
        got = np.empty_like(expected)
        uv.uv.foreach_get("vector", got.ravel())
        assert np.allclose(got, expected, atol=1e-6), index
        source.append(got)
    working = None
    if len(m.uv_layers)>stored:
        layer = m.uv_layers[stored]
        assert layer.active and layer.active_render and layer.name=="Painter UV"
        working = np.empty_like(source[0])
        layer.uv.foreach_get("vector",working.ravel())
        tri = np.empty((len(m.loop_triangles),3),np.int32)
        m.loop_triangles.foreach_get("loops",tri.ravel())
        by_slot = np.empty(len(tri),np.int32)
        m.loop_triangles.foreach_get("material_index",by_slot)
        changes = 0
        for number in np.unique(by_slot):
            corners = tri[by_slot==number]
            def area(values):
                a,b,c = values[corners].transpose(1,0,2)
                return np.abs(np.linalg.det(np.stack([b-a,c-a],axis=1)))>1e-14
            if np.array_equal(working[corners],source[0][corners]):
                continue
            assert not area(source[0]).any()
            assert any(np.array_equal(working[corners],uv[corners]) for uv in source[1:])
            assert area(working).mean()>=.95
            changes += 1
        assert changes
    elif stored:
        assert m.uv_layers.active_index==0 and m.uv_layers[0].active_render
    slots = np.asarray([p.material for p in parts])[tids - 1]
    originals = np.concatenate([p.uv_sets[0] if p.uv_sets else
                                np.zeros((len(p.vertices), 2), np.float32) for p in parts])[tloops]
    originals = originals.reshape(-1, 3, 2)
    recordings = 0
    for index, mat in enumerate(m.materials):
        if not mat.spp_recording:
            continue
        recordings += 1
        active.active_material_index = index
        target = replay.Target(active, recorded=True)
        assert np.array_equal(target.uv, originals[slots == index]), index
    test = str(root/"work"/"polygon_import.blend")
    bpy.ops.wm.save_as_mainfile(filepath=test, check_existing=False)
    bpy.ops.wm.open_mainfile(filepath=test)
    m = bpy.context.active_object.data
    for index,expected in enumerate(source+([working] if working is not None else [])):
        read = np.empty_like(expected)
        m.uv_layers[index].uv.foreach_get("vector",read.ravel())
        assert np.array_equal(read,expected)
    if working is not None:
        assert m.uv_layers.active_index==stored and m.uv_layers[stored].active_render
    readback = np.empty(len(m.polygons), np.int32)
    for key, data in ((topology.POLYGON, polygons), (topology.PART, ids)):
        m.attributes[key].data.foreach_get("value", readback)
        assert np.array_equal(readback, data)
    counts = Counter(map(int, sizes))
    combined.update(counts)
    print("PASS", path.name, sorted(counts.items()), recordings, "recordings", len(m.uv_layers),
          "UV sets", removed, "duplicate triangles excluded", flush=True)
print("PASS TOTAL", sorted(combined.items()))
addon.unregister()
