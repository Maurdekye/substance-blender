"""Bake edited source inputs only on request. Keep a usable, hidden original."""
from hashlib import sha256
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import archive, exporter, graph, project, projection, spp_export, spp_plan


def digest(path):
    h = sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(2**20),b""):
            h.update(block)
    return h.digest()


def load(path,uid=None):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert bpy.ops.import_scene.painter_spp(filepath=str(path),size="256")=={"FINISHED"}
    obj = bpy.context.active_object
    if uid is not None:
        obj.active_material_index = next(i for i,m in enumerate(obj.data.materials) if m.spp_uid==uid)
    mat = obj.active_material
    mat.spp_size = mat.spp_rebuild_size = "256"
    assert spp_export.available(mat)
    return mat


def save(path,mode='LAYERS'):
    assert bpy.ops.export_scene.painter_spp(filepath=str(path),mode=mode,size="256")=={"FINISHED"}
    assert path.is_file()


def near(key,actual,target,limit=.0041):
    loss = abs(np.asarray(actual)-np.asarray(target))
    assert loss.max()<=limit,(key,float(loss.mean()),float(loss.max()))



def rows(path,uid):
    with archive.open_project(path) as data:
        doc = project.load(data)
        return doc.sets[int(uid)]["stacks"][0]["stack"]["items"]


def project_case(path,folder):
    mat = load(path)
    obj = bpy.context.active_object
    if mat.get("spp_tile_count",0)>1:
        match = next((i for i,m in enumerate(obj.data.materials) if m and spp_export.available(m)
                      and m.get("spp_tile_count",0)<=1),None)
        if match is None:
            print("No single-tile set",flush=True)
            return False
        obj.active_material_index = match
        mat = obj.active_material
        mat.spp_size = mat.spp_rebuild_size = "256"
    uid = mat.spp_uid
    for name,color in (("Lining",(.22,.17,.26)),("Outer",(.38,.67,.72))):
        assert bpy.ops.spp.edit(action="FILL")=={"FINISHED"}
        layer = graph.selected(mat)
        layer.name = name
        layer.color = color
        layer.use_rough = True
        layer.rough = .6
    assert bpy.ops.spp.edit(action="MASK_WHITE")=={"FINISHED"}
    shape = projection.rgba(layer.mask)
    shape[32:188,25:169,:3] = .3
    layer.mask.pixels.foreach_set(shape.ravel())
    layer.mask.update()
    original = folder/"native.spp"
    save(original)
    source = rows(original,uid)
    original_id = digest(original)
    mat = load(original,uid)
    assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
    mat.spp_index = 1
    assert graph.selected(mat).name=="Outer"
    assert bpy.ops.spp.finish(kind="DENIM",mode="REPLACE")=={"FINISHED"}
    mat.spp_layers[1].name = "Revised outer"
    mat.spp_layers[1].finish_density = 1.8
    mat.spp_layers[2].color = (.36,.77,.95)
    with exporter.baker(bpy.context,mat,256) as read:
        result = read("color")
        fabric = read("color",surface=1)
    plan = spp_plan.check([mat])
    assert plan.edited=="Revised outer" and not plan.combined and not plan.duplicate
    assert spp_plan.check([mat,mat]).duplicate
    refuse = folder/"declined.spp"
    try:
        save(refuse)
    except RuntimeError as exc:
        assert "Bake edited layers" in str(exc),exc
    else:
        raise AssertionError("The default mode should preserve the source")
    assert not refuse.exists()
    edited = folder/"edited.spp"
    save(edited,"EDITED")
    assert digest(original)==original_id
    after = rows(edited,uid)
    backup = after[0]
    assert backup["_class"]=="DataLayerGroup" and not backup["enabled"]
    assert backup["subStack"]["items"]==[source[-1]]
    assert after[1:-2]==source[:-2] and after[-2]["uid"]==source[-2]["uid"]
    assert after[-1]["uid"]!=source[-1]["uid"] and after[-1]["label"]=="Revised outer"
    mat = load(edited,uid)
    near("cache",projection.rgba(graph.get_image(mat,1))[:,:,:3],np.clip(result,0,1))
    assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
    outer,lining = mat.spp_layers[1:3]
    assert outer.paint and outer.mask and not lining.paint
    near("mask",projection.rgba(outer.mask)[:,:,0],shape[:,:,0])
    near("material",projection.rgba(outer.paint)[:,:,:3],np.clip(fabric,0,1))
    near("lining",lining.color,(.36,.77,.95))
    assert not mat.spp_layers[-2].visible and mat.spp_layers[-2].folder
    assert mat.spp_layers[-1].name=="Outer"
    near("original source",mat.spp_layers[-1].color,(.38,.67,.72))
    again = folder/"identical.spp"
    save(again,"EDITED")
    assert digest(again)==digest(edited)
    return True


addon.register()
assert bpy.app.background
args = sys.argv[sys.argv.index("--")+1:]
dirs = [root/s for s in args] or [root/"samples/blue.spp"]
files = [p for d in dirs for p in (sorted(d.glob("*.spp")) if d.is_dir() else [d])]
seen = set()
checked = 0
for file in files:
    token = digest(file)
    if token in seen:
        continue
    seen.add(token)
    print("MATERIAL",token.hex()[:12],flush=True)
    with TemporaryDirectory(dir=root/"work") as temp:
        checked += project_case(file,Path(temp))
    assert digest(file)==token
addon.unregister()
assert seen and checked
print("PASS selective source baking, unchanged neighbors, hidden original and re-export",checked,"of",len(seen))
