"""Exercise linked model updates, source protections and separate parts after reopening."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph, model_binding, project, spp_export

ctx = bpy.context


def load(path,parts=False,restore=True):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert bpy.ops.import_scene.painter_spp(filepath=str(path),restore=restore,size="256",
            target="PARTS" if parts else "NEW",polygons=parts)=={"FINISHED"}
    return ctx.active_object


def save(path,mode="SURFACE"):
    assert bpy.ops.export_scene.painter_spp(filepath=str(path),mesh_mode=mode,size="256")=={"FINISHED"}


def blocked(path,out,word):
    try:
        spp_export.export(ctx,ctx.active_object.active_material,path,out,True,False,"256",
                          mesh_mode="SURFACE")
    except ValueError as exc:
        assert word.lower() in str(exc).lower(),str(exc)
    else:
        raise AssertionError("Expected "+word)
    assert not out.exists()


def scene(path):
    with project.open_project(path) as a:
        p = project.load(a)
        return p


def check(folder):
    path = folder/"Original.spp"
    obj = ctx.active_object
    obj.name = "Coat"
    obj.location = (12.,-2.,3.)
    obj.scale = (2.,.5,1.)
    mesh = obj.data
    color = mesh.color_attributes.new(name="Zones",type="FLOAT_COLOR",domain="CORNER")
    for i,c in enumerate(color.data):
        c.color = (i/24.,.8,.1,1.)
    assert bpy.ops.spp.new_material()=={"FINISHED"}
    mat = obj.active_material
    mat.spp_size = "256"
    mat.spp_set = "Jacket"
    layer = graph.add_layer(mat,"Ink")
    layer.color = (.5,.2,.04)
    bpy.ops.mesh.primitive_cube_add(location=(12.,-2.,5.))
    other = ctx.active_object
    other.name = "Hood"
    other.data.materials.append(mat)
    obj.select_set(True)
    ctx.view_layer.objects.active = obj
    assert bpy.ops.export_scene.painter_model(filepath=str(path),size="256")=={"FINISHED"}
    original = scene(path)
    assert original.placement==((12.,-2.,4.),2.)
    same = folder/"Same.spp"
    obj = load(path)
    assert np.allclose(obj.location,(12.,-2.,4.)) and np.allclose(obj.scale,(2.,)*3)
    assert obj.data.color_attributes.active_color.name=="Color"
    assert len(obj.data.color_attributes["Color"].data)==len(obj.data.vertices)
    arr = np.array([np.array(c.color) for c in obj.data.color_attributes["Color"].data])
    assert np.array_equal(arr[:len(original.surfaces[0].vertices)],original.surfaces[0].color_sets[0])
    save(same)
    assert same.read_bytes()==path.read_bytes()
    assert obj[model_binding.MODEL]==obj.active_material.spp_report[model_binding.MODEL]
    missing = folder/"Blocked.spp"
    duplicate = obj.copy()
    ctx.collection.objects.link(duplicate)
    blocked(path,missing,"Duplicate")
    bpy.data.objects.remove(duplicate,do_unlink=True)
    mod = obj.modifiers.new(name="More polygons",type="SUBSURF")
    mod.levels = 1
    blocked(path,missing,"topology")
    obj.modifiers.remove(mod)
    obj.scale.x *= -1.
    blocked(path,missing,"negative scale")
    obj.scale.x *= -1.
    mesh = obj.data
    a = mesh.uv_layers.active
    # An address shared by two corners in the triangle mesh must stay shared.
    ids = [loop.vertex_index for loop in mesh.loops]
    corner = next(i for i,v in enumerate(ids) if ids.count(v)>1)
    value = a.uv[corner].vector.copy()
    a.uv[corner].vector.x += .15
    mesh.update()
    blocked(path,missing,"new UV seams")
    safe = folder/"Shape only.spp"
    save(safe,"POSITIONS")
    assert safe.read_bytes()==path.read_bytes()
    a.uv[corner].vector = value
    old = np.array([v.vector[:] for v in a.uv])
    uv = mesh.uv_layers.new(name="Working")
    uv.uv.foreach_set("vector",np.asarray(old*.625,np.float32).ravel())
    mesh.uv_layers.active = uv
    mesh.update()
    active = folder/"Working.spp"
    save(active,"ACTIVE")
    doc = scene(active)
    assert doc.fingerprint==original.fingerprint
    assert np.allclose(doc.surfaces[0].uv_sets[0],original.surfaces[0].uv_sets[0]*.625)
    assert doc.model_hash!=original.model_hash
    for a,b in zip(doc.surfaces,original.surfaces,strict=True):
        assert np.array_equal(a.normals,b.normals)
        assert np.array_equal(a.vertices,b.vertices)
    report = obj.active_material.spp_report
    hash_value = report["spp_model_hash"]
    report["spp_model_hash"] = "0"*64
    blocked(path,missing,"differs")
    report["spp_model_hash"] = hash_value
    obj = load(path,parts=True)
    assert len(ctx.scene.objects)==2
    assert all(len(ob.data.polygons)==6 for ob in ctx.scene.objects)
    hood = bpy.data.objects["Hood"]
    hood.location.z += .25
    obj.active_material.spp_rebuild_size = "256"
    assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
    obj.active_material.spp_layers[1].name = "Trim"
    work = folder/"Current pose.blend"
    assert bpy.ops.wm.save_as_mainfile(filepath=str(work))=={"FINISHED"}
    bpy.ops.wm.open_mainfile(filepath=str(work))
    update = folder/"Changed.spp"
    save(update)
    authored = scene(update)
    assert authored.model_hash!=original.model_hash
    assert authored.fingerprint!=original.fingerprint
    assert np.array_equal(authored.surfaces[0].vertices,original.surfaces[0].vertices)
    assert np.allclose(authored.surfaces[1].vertices-original.surfaces[1].vertices,(0,.125,0))
    assert next(iter(authored.sets.values()))["stacks"][0]["stack"]["items"][-1]["label"]=="Trim"
    obj = load(path,restore=False)
    assert np.allclose(obj.location,0.) and np.allclose(obj.scale,1.)
    obj.shape_key_add(name="Basis")
    raised = obj.shape_key_add(name="Raised")
    raised.data[1].co.z += .125
    raised.value = .5
    key = folder/"Pose.spp"
    save(key,"POSITIONS")
    delta = scene(key).surfaces[0].vertices-original.surfaces[0].vertices
    assert np.allclose(delta[1],(0,.0625,0)) and np.count_nonzero(delta)==1
    assert obj.data.shape_keys.key_blocks["Raised"].value==.5
    keep = folder/"Original mesh.spp"
    save(keep,"ORIGINAL")
    assert keep.read_bytes()==path.read_bytes()


addon.register()
with TemporaryDirectory(dir=root/"work") as folder:
    check(Path(folder))
addon.unregister()
print("PASS same topology, placement, colors, seams, active UV, source identity, shape keys and parts")
