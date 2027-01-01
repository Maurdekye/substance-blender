"""Opt-in local export-template corpus. No commercial presets are included."""
from collections import Counter
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import (graph, mesh_maps, output_maps as maps, output_template as spec,
                          output_ui as ui)


def exercise(files,folder):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.mesh.primitive_plane_add()
    ctx = bpy.context
    obj = ctx.object
    obj.name = "Outer"
    assert bpy.ops.spp.new_material()=={"FINISHED"}
    mat = obj.active_material
    mat.spp_size = "256"
    mat.spp_set = "Tint"
    layer = graph.add_layer(mat,"Color")
    layer.color = (.05,.4,.65)
    layer.use_rough = True
    layer.rough = .3
    graph.build(mat)
    image = np.ones((256,256,4),np.float32)
    image[:,:,:3] = (.5,.5,1.)
    for usage in mesh_maps.NAMES:
        mesh_maps.add(mat,usage,image,"Fixture")
    settings = ctx.scene.spp_output
    settings.margin = 0
    settings.skip = True
    settings.directory = str(folder)
    names = {}
    counts = Counter()
    for source in files:
        raw = source.read_bytes()
        parsed = spec.read(raw)
        assert spec.encode(parsed)==raw
        preset,created = ui.import_one(settings,source)
        if not created:
            assert names[preset.name]==raw
            continue
        names[preset.name] = raw
        assert parsed==ui.outputs(settings)
        counts["templates"] += 1
        counts["channels"] += sum(len(o.channels) for o in parsed)
        counts["maps"] += len(parsed)
        counts["sixteen"] += sum(o.bits==16 for o in parsed)
    local = folder/"Library.blend"
    assert bpy.ops.wm.save_as_mainfile(filepath=str(local))=={"FINISHED"}
    assert bpy.ops.wm.open_mainfile(filepath=str(local),load_ui=False)=={"FINISHED"}
    mat = ctx.active_object.active_material
    settings = ctx.scene.spp_output
    needs = Counter()
    remaining = []
    for name,raw in names.items():
        settings.selected = name
        outputs = ui.outputs(settings)
        assert spec.encode(outputs)==raw
        options = ui.options(settings)
        prepared = maps.prepare(ctx,mat,outputs,options)
        counts["ready"] += len(prepared.ready)
        remaining.extend(j.output for j in prepared.jobs if j.issues)
        needs.update(k for job in prepared.jobs for k in job.issues)
        if prepared.ready:
            before = set(folder.iterdir())
            assert bpy.ops.spp.output()=={"FINISHED"}
            new = set(folder.iterdir())-before
            assert len(new)==1
            dest = new.pop()
            files = {f.relative_to(dest) for f in dest.rglob("*.png")}
            assert files=={job.name for job in prepared.ready}
            for path in files:
                with (dest/path).open("rb") as f:
                    header = f.read(26)
                job = next(j for j in prepared.ready if j.name==path)
                assert header[24]==job.bits and header[25]=={1:0,3:2,4:6}[len(job.output.channels)]
            counts["written"] += len(files)
        else:
            try:
                maps.validate([prepared],False)
            except ValueError:
                pass
            else:
                raise AssertionError("Empty export did not fail")
    assert counts["written"]==counts["ready"]
    # Missing inputs need explicit values. Bind a known Blender image for
    # every extra channel and render the previously incomplete files.
    for i,item in enumerate(remaining):
        for slot in item.channels:
            if slot.source in spec.EXTRA:
                maps.set_input(mat,slot.source,mat.spp_mesh_maps[0].image)
        if any(slot.source not in spec.EXTRA and slot.source not in spec.SOURCES for slot in item.channels):
            continue
        plan = maps.prepare(ctx,mat,[item],ui.options(settings))
        if plan.ready:
            dest = maps.write_set(ctx,plan,folder,ui.options(settings))
            assert (dest/plan.jobs[0].name).is_file()
            counts["with_extra_images"] += 1
    print("MISSING",dict(needs))
    print("PASS local template bytes, editable scene reload and PNG outputs",dict(counts))


args = sys.argv[sys.argv.index("--")+1:]
paths = [root/name for name in args]
paths = [file for d in paths for file in (sorted(d.glob("*.spexp")) if d.is_dir() else [d])]
assert paths,"Pass a directory of local .spexp templates"
addon.register()
with TemporaryDirectory(dir=root/"work") as tmp:
    exercise(paths,Path(tmp))
addon.unregister()
