"""Opt-in opening and editable stack check across a folder of .spp copies."""
from pathlib import Path
import sys

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import archive, graph, project, projection, textures

addon.register()
args = sys.argv[sys.argv.index("--")+1:]
folder = root/args[0] if args else root/"samples"
paths = sorted(folder.glob("*.spp"))
assert bpy.app.background and paths,"Supply a folder of test copies"
count = indexed = rejected = maps = rows = slots = uncached = 0

for number,path in enumerate(paths):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    with archive.open_project(path) as a:
        try:
            doc = project.load(a)
        except ValueError as exc:
            # Explicit opt-in for a corpus with an intentionally unsupported version.
            if "--future" not in args or str(exc)!="Unsupported Painter document version 4294967295":
                raise
            rejected += 1
            continue
        assert bpy.ops.import_scene.painter_spp(filepath=str(path),size="256")=={"FINISHED"}
        obj = bpy.context.active_object
        assert obj.type=="MESH" and obj.data.polygons and obj.data.uv_layers
        assert len(obj.data.materials)==len(doc.materials)
        indexed += doc.indexed
        for j,material in enumerate(obj.data.materials):
            obj.active_material_index = j
            source = doc.materials[j]
            slots += 1
            assert material.spp_uid==str(source.uid)
            data = doc.sets[source.uid]
            expected = {textures.channel_flag(c["type"],doc.indexed)
                        for s in data["stacks"] for c in s["channels"]}
            wanted = set(doc.cache.get(source.uid,{})).intersection(textures.CHANNELS)
            assert wanted<=expected,(number,j,wanted-expected)
            loaded = {flag for flag in textures.CHANNELS if graph.get_image(material,flag)}
            assert loaded==wanted,(number,j,loaded,wanted)
            uncached += not loaded
            for flag in loaded:
                image = graph.get_image(material,flag)
                assert image.packed_file and max(image.size)<=256
                rgba = projection.rgba(image)
                assert np.isfinite(rgba).all()
                if flag==4194304:
                    assert np.min(rgba[:,:,:3])>=-.01 and np.max(rgba[:,:,:3])<=1.01
            maps += len(loaded)
            original = sum(1 for s in data["stacks"] for _ in project.walk(s["stack"]["items"]))
            assert len(material.spp_source)==original
            rows += original
            if original:
                material.spp_rebuild_size = "256"
                assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
                assert len(material.spp_layers)>=original
        count += 1

assert count
addon.unregister()
print("PASS projects",count,"indexed",indexed,"future",rejected,"materials",slots,
      "without maps",uncached,"packed",maps,"source rows",rows)
