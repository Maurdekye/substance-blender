"""Reopen a color-selected layer on every texture set of each distinct .spp."""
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
from io_scene_spp import (graph, id_maps, id_select, mask_tools, mesh_maps, project,
                          projection, studio, workspace)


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
    expected = {}
    saved = 0
    with workspace.override(ctx,workspace.viewport(ctx)):
        for j,mat in enumerate(obj.data.materials):
            obj.active_material_index = j
            mat.spp_size = mat.spp_rebuild_size = "256"
            layer = studio.insert(mat,"ID trim","FILL")
            layer.name = "Color selection"
            layer.color = (.82,.07,.24)
            index = id_maps.find(mat)
            if index<0:
                ev = obj.evaluated_get(ctx.evaluated_depsgraph_get())
                pixels,name = id_maps.bake(ev,j,256)
                image = mesh_maps.add(mat,0,pixels,name)
            else:
                entry = mat.spp_mesh_maps[index]
                assert entry.origin=="Painter" and entry.usage==0
                image = entry.image
                saved += 1
            rgba = projection.rgba(image)
            rgb = np.rint(rgba[rgba[:,:,3]>.01,:3]*255).astype(np.uint8)
            assert len(rgb)>0,(mat.spp_uid,j)
            colors,counts = np.unique(rgb,axis=0,return_counts=True)
            selected = [tuple(colors[i]) for i in np.argsort(-counts)[:2]]
            codes = id_select.encode(selected)
            assert bpy.ops.spp.pick_id(codes=codes)=={"FINISHED"}
            item = layer.masks[0]
            assert item.id_image==image and item.id_colors==codes
            item.id_value = .69
            item.id_tolerance = .027
            item.id_hardness = .62
            item.id_background = "GRAY"
            item.opacity = .87
            assert mat.spp_uid not in expected
            mask = mask_tools.coverage(layer)
            assert mask.max()>.43
            expected[mat.spp_uid] = mask,codes
    dest = folder/"Select.blend"
    assert bpy.ops.wm.save_as_mainfile(filepath=str(dest),relative_remap=False)=={"FINISHED"}
    assert bpy.ops.wm.open_mainfile(filepath=str(dest))=={"FINISHED"}
    for mat in ctx.active_object.data.materials:
        mask,codes = expected[mat.spp_uid]
        layer = graph.selected(mat)
        item = layer.masks[0]
        assert item.id_image.packed_file and item.id_colors==codes
        assert np.allclose(mask,mask_tools.coverage(layer),atol=1e-5)
    out = folder/"Select.spp"
    assert bpy.ops.export_scene.painter_spp(filepath=str(out),size="256",all_sets=True)=={"FINISHED"}
    with project.open_project(out) as archive:
        doc = project.load(archive)
        for uid in expected:
            record = doc.sets[int(uid)]["stacks"][0]["stack"]["items"][-1]
            assert record["label"]=="Color selection" and record["maskActions"] and record["maskEnabled"]
    obj = load(out)
    error = 0.
    for j,mat in enumerate(obj.data.materials):
        obj.active_material_index = j
        mat.spp_rebuild_size = "256"
        assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
        layer = mat.spp_layers[1]
        assert layer.name=="Color selection" and layer.use_mask and layer.mask
        assert np.allclose(layer.color,(.82,.07,.24),atol=1e-5)
        old,codes = expected.pop(mat.spp_uid)
        delta = float(np.abs(old-projection.rgba(layer.mask)[:,:,0]).max())
        error = max(error,delta)
        assert delta<=.0041,(j,delta)
    assert not expected
    return len(obj.data.materials),error,saved


addon.register()
args = sys.argv[sys.argv.index("--")+1:]
folders = [root/arg for arg in args] or [root/"samples"]
seen = set()
checked = worst = saved = 0
for folder in folders:
    for path in sorted(folder.glob("*.spp")):
        old = digest(path)
        if old in seen:
            continue
        print("Checking project",len(seen)+1,flush=True)
        seen.add(old)
        with TemporaryDirectory(dir=root/"work") as temp:
            count,error,maps = check_file(path,Path(temp))
        checked += count
        saved += maps
        worst = max(worst,error)
        print("SETS",count,"maximum loss",error,flush=True)
        assert digest(path)==old
assert checked
addon.unregister()
print("PASS editable selection to baked .spp mask reimported on",checked,"sets in",len(seen),
      "distinct projects. Maximum absolute error",worst,"embedded maps",saved)
