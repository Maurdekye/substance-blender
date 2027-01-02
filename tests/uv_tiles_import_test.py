"""Use all tile slots on each distinct project and verify layer isolation after reimport."""
from hashlib import sha256
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph, mask_tools, project, projection, spp_plan, studio, uv_tiles


def digest(path):
    h = sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(2**20),b""):
            h.update(block)
    return h.digest()


def read(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert bpy.ops.import_scene.painter_spp(filepath=str(path),size="256",separate_tiles=True)=={"FINISHED"}
    return bpy.context.active_object


def check_file(path,folder,source):
    obj = read(path)
    copy = folder/"Unchanged.spp"
    assert bpy.ops.export_scene.painter_spp(filepath=str(copy),mesh_mode="SURFACE",size="256",
                                            all_sets=True)=={"FINISHED"}
    assert digest(copy)==source
    expected = {}
    masks = np.ones((256,256,4),np.float32)
    masks[:,:,:3] = 0.
    masks[28:186,22:210,:3] = .63
    for j,mat in enumerate(obj.data.materials):
        obj.active_material_index = j
        mat.spp_size = "256"
        key = uv_tiles.identity(mat)
        assert key not in expected
        label = "Tile test "+str(uv_tiles.number(key[1]))
        layer = studio.insert(mat,"Tile test","FILL")
        layer.name = label
        layer.color = (.13+key[1][0]*.59,.05+key[1][1]*.71,.16)
        layer.opacity_color = .71
        layer.mask = graph.packed("Patch",np.roll(masks,j*7,axis=0))
        expected[key] = label,tuple(layer.color),mask_tools.coverage(layer)
    assert not spp_plan.check(list(obj.data.materials)).duplicate
    out = folder/"Edited.spp"
    assert bpy.ops.export_scene.painter_spp(filepath=str(out),size="256",all_sets=True)=={"FINISHED"}
    with project.open_project(path) as a,project.open_project(out) as b:
        old,new = project.load(a),project.load(b)
        assert old.model_hash==new.model_hash
        for m in old.materials:
            uid = m.uid
            group = {xy:v for (u,xy),v in expected.items() if int(u)==uid}
            stack = new.sets[uid]["stacks"][0]["stack"]["items"]
            previous = old.sets[uid]["stacks"][0]["stack"]["items"]
            assert len(stack)==len(previous)+len(group)
            assert stack[:len(previous)]==previous
            for label,*_ in group.values():
                row = next(r for r in stack[len(previous):] if r["label"]==label)
                assert row["maskEnabled"] and row["maskActions"]
                if len(group)>1:
                    assert row["enabledGeometryMask"] and row["geometryMaskType"]==0
                    assert row["enabledUVTileDefault"]
                    hidden = {tuple(record["value"]) for record in row["enabledUVTileList"]}
                    assert {xy for xy in group if group[xy][0]!=label}==hidden
    obj = read(out)
    worst = 0.
    count = len(expected)
    for j,mat in enumerate(obj.data.materials):
        obj.active_material_index = j
        n = max(1,mat.get("spp_tile_count",0))
        label,color,mask = expected.pop(uv_tiles.identity(mat))
        assert [r.name.split("  [")[0] for r in mat.spp_source[:n] if r.enabled]==[label]
        mat.spp_rebuild_size = "256"
        assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
        layer = next(l for l in mat.spp_layers[1:n+1] if l.visible)
        assert layer.name==label and layer.use_mask and layer.mask
        assert np.allclose(layer.color,color,atol=.0001)
        assert abs(layer.opacity_color-.71)<.0001
        delta = float(np.abs(mask-projection.rgba(layer.mask)[:,:,0]).max())
        assert delta<.0041,(j,delta)
        worst = max(worst,delta)
    assert not expected
    return count,worst


addon.register()
args = sys.argv[sys.argv.index("--")+1:]
folders = [root/arg for arg in args] or [root/"samples"]
seen = set()
checked = worst = 0
for folder in folders:
    for path in sorted(folder.glob("*.spp")):
        old = digest(path)
        if old in seen:
            continue
        print("Checking project",len(seen)+1,flush=True)
        seen.add(old)
        with TemporaryDirectory(dir=root/"work") as temp:
            count,error = check_file(path,Path(temp),old)
        checked += count
        worst = max(worst,error)
        print("SETS",count,"maximum loss",error,flush=True)
        assert digest(path)==old
assert checked
addon.unregister()
print("PASS separated tiles with independent fill and mask on",checked,"slots in",len(seen),
      "distinct projects. Maximum absolute error",worst)
