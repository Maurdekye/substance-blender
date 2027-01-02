"""Apply a deterministic mask on every set, export a project and check the masks again."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root),str(root/"tests")]
import io_scene_spp as addon
from io_scene_spp import graph, mask_history, mask_tools, project, projection, workspace
from preset_fixture import mask_preset


def digest(path):
    h = sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(2**20),b""):
            h.update(block)
    return h.digest()


def load(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert bpy.ops.import_scene.painter_spp(filepath=str(path),size="256")=={"FINISHED"}
    return bpy.context.active_object


def check_file(path,folder):
    obj = load(path)
    ctx = bpy.context
    mask = mask_preset(folder/"Trim.spmsk")
    assert bpy.ops.spp.smart_import(filepath=str(mask))=={"FINISHED"}
    key = ctx.scene.spp_smart_masks[0].key
    mask.unlink()
    expected = {}
    with workspace.override(ctx,workspace.viewport(ctx)):
        for j,mat in enumerate(obj.data.materials):
            obj.active_material_index = j
            mat.spp_size = mat.spp_rebuild_size = "256"
            assert bpy.ops.spp.edit(action="FILL")=={"FINISHED"}
            layer = graph.selected(mat)
            layer.name = "Trim control"
            layer.color = (.37,.51,.19)
            assert bpy.ops.spp.drop(tab="MASK",key=key,masked=True)=={"FINISHED"}
            assert len(layer.masks)==3 and layer.masks[2].live
            layer.masks[2].gamma = 1.55
            layer.masks[0].opacity = .7
            # Edit a portion of the generated step. Regeneration would lose this stroke.
            ink = layer.masks[1].image
            rgba = projection.rgba(ink)
            rgba[30:57,16:213,:3] = .94
            ink.pixels.foreach_set(rgba.ravel())
            ink.update()
            coverage = mask_tools.coverage(layer)
            assert coverage.shape==(256,256) and np.isfinite(coverage).all() and coverage.std()>.01
            assert mat.spp_uid not in expected
            expected[mat.spp_uid] = coverage.copy()
    out = folder/"Trim.spp"
    assert bpy.ops.export_scene.painter_spp(filepath=str(out),size="256",all_sets=True)=={"FINISHED"}
    with project.open_project(out) as archive:
        doc = project.load(archive)
        for uid in expected:
            record = doc.sets[int(uid)]["stacks"][0]["stack"]["items"][-1]
            assert record["maskActions"] and record["maskEnabled"]
    obj = load(out)
    error = 0.
    actions = expanded = 0
    for j,mat in enumerate(obj.data.materials):
        obj.active_material_index = j
        mat.spp_rebuild_size = "256"
        assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
        layer = mat.spp_layers[1]
        assert layer.name=="Trim control" and layer.use_mask and layer.mask
        current = projection.rgba(layer.mask)[:,:,0]
        loss = float(np.abs(expected.pop(mat.spp_uid)-current).max())
        assert loss<.0041,(j,loss)
        error = max(error,loss)
        for item in mat.spp_layers:
            found = mask_history.find_source(item)
            if not found:
                continue
            plan = json.loads(found[1].mask_plan)
            if not any(k=="smart" for k,*_ in plan):
                continue
            before = projection.rgba(item.mask)[:,:,0].copy()
            count = mask_history.unpack(obj,item)
            actions += 1
            expanded += sum(bool(m.recipe) for m in item.masks)
            assert count and item.unpacked and not item.masks[-1].visible
            actual = mask_tools.coverage(item)
            assert np.isfinite(actual).all() and np.abs(actual-before).mean()<.02
            item.masks[-1].visible = True
            assert np.allclose(mask_tools.coverage(item),before,atol=.001)
    assert not expected
    return len(obj.data.materials),error,actions,expanded


addon.register()
args = sys.argv[sys.argv.index("--")+1:]
folders = [root/arg for arg in args] or [root/"samples"]
seen = set()
checked = worst = sources = patterns = 0
for folder in folders:
    for path in sorted(folder.glob("*.spp")):
        old = digest(path)
        if old in seen:
            continue
        print("Checking project",len(seen)+1,flush=True)
        seen.add(old)
        with TemporaryDirectory(dir=root/"work") as temp:
            count,error,n,t = check_file(path,Path(temp))
        sources += n
        patterns += t
        checked += count
        worst = max(worst,error)
        print("SETS",count,"maximum loss",error,flush=True)
        assert digest(path)==old
assert checked
addon.unregister()
print("PASS generated and painted masks reimported on",checked,"sets in",len(seen),
      "distinct projects. Maximum absolute error",worst,"source masks",sources,"editable patterns",patterns)
