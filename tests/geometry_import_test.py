"""Exercise mesh selections on every imported set and round-trip one per distinct project."""
from hashlib import sha256
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import geometry_masks as gm, graph, project, projection, replay, spp_plan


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
    count = sources = 0
    choices = []
    for j,mat in enumerate(obj.data.materials):
        obj.active_material_index = j
        mat.spp_size = mat.spp_rebuild_size = "256"
        target = replay.Target(obj,recorded=True)
        names,ids = gm.catalog(target)
        assert len(names) and len(ids)==len(target.uv)
        if any("mesh_rule" in row for row in mat.spp_source):
            assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
            for row,layer in zip(mat.spp_source,list(mat.spp_layers)[1:]):
                if "mesh_rule" in row:
                    assert layer.geometry_rule==row["mesh_rule"]
                    chosen = gm.include(names,layer.geometry_rule)
                    assert layer.geometry_count==sum(chosen)
                    assert layer.geometry_total==len(names)
                    assert bool(layer.geometry)==(not all(chosen))
                    if any(chosen) and not all(chosen):
                        result = projection.rgba(layer.geometry)[:,:,0]
                        assert np.array_equal(result,np.array([0,*chosen])[gm.raster(target,256)])
                    sources += 1
        assert bpy.ops.spp.edit(action="FILL")=={"FINISHED"}
        layer = graph.selected(mat)
        layer.name = "Geometry control"
        layer.color = (.19,.58,.36)
        assert bpy.ops.spp.edit(action="MASK_WHITE")=={"FINISHED"}
        mask = projection.rgba(layer.mask)
        mask[64:128,:,:3] = .2
        layer.mask.pixels.foreach_set(mask.ravel())
        layer.mask.update()
        assert bpy.ops.spp.geometry(action="NONE")=={"FINISHED"}
        assert layer.geometry_count==0 and layer.geometry
        assert bpy.ops.spp.geometry(action="INVERT")=={"FINISHED"}
        assert layer.geometry_count==len(names) and not layer.geometry
        assert bpy.ops.spp.geometry(action="ONLY",part=0)=={"FINISHED"}
        assert layer.geometry_count==1
        assert list(gm.include(names,layer.geometry_rule))==[True]+[False]*(len(names)-1)
        assert bpy.ops.spp.geometry(action="ENABLE")=={"FINISHED"}
        assert not layer.use_geometry
        assert bpy.ops.spp.geometry(action="ENABLE")=={"FINISHED"} and layer.use_geometry
        assert np.abs(projection.rgba(layer.mask)-mask).max()<.004
        if mat.get("spp_tile_count",0)<=1:
            choices.append((len(names),j,mat.spp_uid,names[0]))
        else:
            assert spp_plan.check([mat]).combined
        count += 1
    assert choices
    total,index,uid,part = max(choices)
    obj.active_material_index = index
    mat = obj.active_material
    # Alter an original named selection too. A new mesh mask always travels
    # independently from the white/gray painted mask on the added layer.
    origin = ""
    for i,row in enumerate(mat.spp_layers):
        if row.get("spp_origin") and row.geometry_rule:
            assert bpy.ops.spp.geometry(action="INVERT",index=i)=={"FINISHED"}
            origin = row["spp_origin"],row.geometry_rule
            break
    blend = folder/"mask.blend"
    out = folder/"copy.spp"
    assert bpy.ops.wm.save_as_mainfile(filepath=str(blend))=={"FINISHED"}
    assert bpy.ops.wm.open_mainfile(filepath=str(blend))=={"FINISHED"}
    mat = bpy.context.active_object.active_material
    assert mat.spp_uid==uid
    layer = mat.spp_layers[0]
    assert layer.geometry_count==1 and layer.geometry_total==total
    assert layer.mask and (total==1 or layer.geometry.packed_file)
    assert bpy.ops.export_scene.painter_spp(filepath=str(out),size="256",all_sets=False)=={"FINISHED"}
    with project.open_project(out) as archive:
        doc = project.load(archive)
        records = list(project.walk(doc.sets[int(uid)]["stacks"][0]["stack"]["items"]))
        item = records[0][1]
        assert item["geometryMaskType"]==1 and item["enabledGeometryMask"]
        assert not item["enabledMeshDefault"]
        assert item["enabledMeshList"]==[dict(_class="DataByteArrayBox",value=part)]
        assert item["maskActions"] and item["maskEnabled"]
    obj = load(out)
    obj.active_material_index = next(j for j,m in enumerate(obj.data.materials) if m.spp_uid==uid)
    mat = obj.active_material
    mat.spp_rebuild_size = "256"
    assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
    layer = mat.spp_layers[1]
    assert layer.geometry_rule==gm.rule(False,[part]) and layer.geometry_count==1
    assert layer.geometry_total==total and layer.use_geometry
    assert np.abs(projection.rgba(layer.mask)[:,:,0]-mask[:,:,0]).max()<.005
    if origin:
        row = next(row for row in mat.spp_layers if row.get("spp_origin")==origin[0])
        assert row.geometry_rule==origin[1]
    return count,sources,bool(origin)


addon.register()
args = sys.argv[sys.argv.index("--")+1:]
folders = [root/arg for arg in args] or [root/"samples"]
seen = set()
checked = recovered = changed = 0
for folder in folders:
    for path in sorted(folder.glob("*.spp")):
        old = digest(path)
        if old in seen:
            continue
        print("Checking project",len(seen)+1,flush=True)
        seen.add(old)
        with TemporaryDirectory(dir=root/"work") as temp:
            count,sources,edited = check_file(path,Path(temp))
        checked += count
        recovered += sources
        changed += edited
        assert digest(path)==old
assert checked
addon.unregister()
print("PASS geometry masks",checked,"sets across",len(seen),"unique projects,",recovered,
      "source rules,",changed,"original masks edited")
