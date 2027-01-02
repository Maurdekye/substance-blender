"""Apply the same layered material to every set and verify the exported stacks."""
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
from io_scene_spp import graph, mat_ui, mask_tools, project, projection, workspace
from preset_fixture import smart_material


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
    preset = smart_material(folder/"Bands.spsm")
    assert bpy.ops.import_scene.painter_brushes(filepath=str(preset))=={"FINISHED"}
    key = mat_ui.key(next(mat_ui.assets()))
    preset.unlink()
    expected = {}
    with workspace.override(ctx,workspace.viewport(ctx)):
        for j,mat in enumerate(obj.data.materials):
            obj.active_material_index = j
            mat.spp_size = mat.spp_rebuild_size = "256"
            assert bpy.ops.spp.smart_material(asset=key,mode="FILL")=={"FINISHED"}
            layers = mat.spp_layers
            assert [l.name for l in layers[:5]]==["Copper jacket","Trim","Edge","Raised band","Fabric"]
            layers[3].color = (.36,.258,.127)
            layers[3].opacity_color = .62
            layers[3].masks[0].opacity = .78
            ink = layers[2].masks[0].image
            rgba = projection.rgba(ink)
            rgba[19:101,80:135,:3] = .46
            ink.pixels.foreach_set(rgba.ravel())
            ink.update()
            assert mat.spp_uid not in expected
            expected[mat.spp_uid] = [mask_tools.coverage(layer) for layer in layers[2:4]]
    out = folder/"Bands.spp"
    assert bpy.ops.export_scene.painter_spp(filepath=str(out),size="256",all_sets=True)=={"FINISHED"}
    with project.open_project(out) as archive:
        doc = project.load(archive)
        for uid in expected:
            record = doc.sets[int(uid)]["stacks"][0]["stack"]["items"][-1]
            assert record["label"]=="Copper jacket"
            base,trim = record["subStack"]["items"]
            assert base["label"]=="Fabric" and trim["label"]=="Trim"
            assert all(t["maskActions"] and t["maskEnabled"] for t in trim["subStack"]["items"])
    obj = load(out)
    error = 0.
    for j,mat in enumerate(obj.data.materials):
        obj.active_material_index = j
        mat.spp_rebuild_size = "256"
        assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
        layers = mat.spp_layers[1:6]
        assert [l.name for l in layers]==["Copper jacket","Trim","Edge","Raised band","Fabric"]
        assert [l.depth for l in layers]==[1,2,3,3,2]
        assert np.allclose(layers[3].color,(.36,.258,.127),atol=1e-5)
        assert abs(layers[3].opacity_color-.62)<1e-5
        for old,layer in zip(expected.pop(mat.spp_uid),layers[2:4],strict=True):
            assert layer.use_mask and layer.mask
            delta = float(np.abs(old-projection.rgba(layer.mask)[:,:,0]).max())
            error = max(error,delta)
            assert delta<=.0041,(j,delta)
    assert not expected
    return len(obj.data.materials),error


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
            count,error = check_file(path,Path(temp))
        checked += count
        worst = max(worst,error)
        print("SETS",count,"maximum loss",error,flush=True)
        assert digest(path)==old
assert checked
addon.unregister()
print("PASS layered material and two masks reimported on",checked,"sets in",len(seen),
      "distinct projects. Maximum absolute error",worst)
