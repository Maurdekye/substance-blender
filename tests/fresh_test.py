"""Create projects from scratch, including optional local templates."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import struct
import sys

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph, project, workspace, spp_fresh
from io_scene_spp.archive_write import Builder, contents
from io_scene_spp.document import Document
from io_scene_spp.project_create import defaults
from io_scene_spp.scene import Reader

ctx = bpy.context


def must_fail(callback,word):
    try:
        callback()
    except (ValueError,RuntimeError) as exc:
        assert word.lower() in str(exc).lower(),str(exc)
    else:
        raise AssertionError("Expected "+word)


def check_plain(path,mat):
    image = graph.packed("Denim",np.full((8,8,4),(.4,.7,.6,.35),np.float32),color=True,alpha=True)
    tree = mat.node_tree
    bsdf = next(n for n in tree.nodes if n.type=="BSDF_PRINCIPLED")
    node = tree.nodes.new("ShaderNodeTexImage")
    node.image = image
    tree.links.new(node.outputs[0],bsdf.inputs["Base Color"])
    tree.links.new(node.outputs[1],bsdf.inputs["Alpha"])
    assert bpy.ops.export_scene.painter_model(filepath=str(path),size="256")=={"FINISHED"}
    with project.open_project(path) as a:
        d = project.load(a)
        assert len(d.materials)==len(d.surfaces)==1
        assert d.indexed and d.normal==1
        assert np.allclose(d.data(d.materials[0],1)[0,0,:3]/255.,(.4,.7,.6),atol=.004)
        assert abs(d.data(d.materials[0],8)[0,0,0]/255.-.35)<.004
    before = path.read_bytes()
    must_fail(lambda:spp_fresh.export(ctx,path),"never overwritten")
    assert path.read_bytes()==before
    noise = tree.nodes.new("ShaderNodeTexNoise")
    tree.links.new(noise.outputs[1],bsdf.inputs["Base Color"])
    bad = path.with_name("Unsupported.spp")
    must_fail(lambda:spp_fresh.export(ctx,bad),"Image Texture")
    assert not bad.exists()
    assert bpy.ops.export_scene.painter_model(filepath=str(bad),size="256",mode="MODEL")=={"FINISHED"}


def check_scene(path,triangles):
    with project.open_project(path) as a:
        p = project.load(a)
        assert len(p.materials)==2 and len(p.surfaces)==3
        assert sum(len(s.triangles) for s in p.surfaces)==triangles
        raw = a.dataset(a.group(a.group(a.root)["paint"])["scene.assbin"])
        assert struct.unpack_from("<QI",raw,512)==(len(raw)-512,8)
        r = Reader(raw,524)
        root_node = r.record()
        assert root_node.string()=="RootNode"
        root_node.take(64)
        n = len(p.surfaces)
        assert [root_node.u32() for _ in range(4)]==[n,0,0,n]
        for i in range(n):
            child = root_node.record()
            assert child.string()==p.surfaces[i].name
            child.take(64)
            assert [child.u32() for _ in range(5)]==[0,1,1,i,0]
            assert bytes(child.take(10))==b"\x01"+bytes(9)
        assert r.u32()==n
        x = r.record()
        x.string()
        x.take(8)
        assert x.u32()==0x10307
        for _ in range(4):
            assert np.isfinite(x.vectors()).all()
        assert np.allclose(x.vectors(4),(.2,.5,.77,1))
        assert len(p.surfaces[0].uv_sets)==2
        assert np.allclose(p.surfaces[0].uv_sets[0],p.surfaces[0].uv_sets[1]*.625)
        coords = np.concatenate([s.vertices for s in p.surfaces])
        assert np.allclose(coords.min(0)+coords.max(0),0.,atol=2e-6)
        assert abs(np.abs(coords).max()-1.)<2e-6
        for part in p.surfaces:
            a,b,c = part.vertices[part.triangles].transpose(1,0,2)
            cross = np.cross(b-a,c-a)
            normals = part.normals[part.triangles].mean(1)
            assert np.all((normals*cross).sum(1)>0.)
        assert sum(np.count_nonzero(s.polygon_starts) for s in p.surfaces)==triangles//2


def check_templates(folder,templates):
    obj = ctx.active_object
    synthetic = folder/"Own.spt"
    with synthetic.open("wb") as target:
        Builder(target,None).write_tree(defaults())
    for i,tpl in enumerate([synthetic,*templates]):
        before = sha256(tpl.read_bytes()).digest()
        out = folder/f"Template {i:02d}.spp"
        assert bpy.ops.export_scene.painter_model(filepath=str(out),size="256",
                selected=False,template=str(tpl))=={"FINISHED"}
        with project.open_project(tpl) as a,project.open_project(out) as b:
            old,new = contents(a),contents(b)
            def keep(orig,other):
                for k,v in orig.items():
                    if isinstance(v,dict):
                        keep(v,other[k])
                    else:
                        assert v.digest==other[k].digest
            for key in ("resources","baking","editor"):
                if key in old:
                    keep(old[key],new[key])
            assert old["paint"]["default_material.bin"].digest==new["paint"]["default_material.bin"].digest
            orig = Document(a.dataset(old["paint"]["document.bin"].addr)).parse()
            p = project.load(b)
            assert p.normal==orig["normalMapSyscoord"]
            assert len(p.materials)==1 and p.materials[0].name==obj.active_material.spp_set
            assert p.data(p.materials[0],1).shape==(256,256,4)
        assert sha256(tpl.read_bytes()).digest()==before


def cases(folder,templates):
    obj = ctx.active_object
    mesh = obj.data
    check_plain(folder/"Plain.spp",obj.active_material)
    assert bpy.ops.spp.new_material()=={"FINISHED"}
    mat = obj.active_material
    mat.spp_size = "256"
    mat.spp_set = "Vest · 紺"
    check_templates(folder,templates)
    mesh.uv_layers.new(name="Scaled")
    uv = mesh.uv_layers["Scaled"]
    for point in uv.uv:
        point.vector *= .625
    mesh.uv_layers.active = uv
    colors = mesh.color_attributes.new(name="Ink",type="FLOAT_COLOR",domain="CORNER")
    for c in colors.data:
        c.color = (.2,.5,.77,1.)
    obj.scale = (-1.2,.65,1.)
    obj.location = (7.,-6.,8.)
    obj.rotation_euler.z = .355
    other = bpy.data.materials.new("Trim")
    other.use_nodes = True
    mesh.materials.append(other)
    mesh.polygons[3].material_index = 1
    mesh.update()
    bpy.ops.mesh.primitive_cube_add(location=(7.,-6.,11.))
    second = ctx.active_object
    second.data.materials.append(other)
    modifier = second.modifiers.new(name="Subdivided",type="SUBSURF")
    modifier.levels = 1
    obj.select_set(True)
    ctx.view_layer.objects.active = obj
    ctx.view_layer.update()
    with workspace.override(ctx,workspace.viewport(ctx)):
        assert bpy.ops.spp.smart_material(asset="smart:base:INDIGO",mode="FILL")=={"FINISHED"}
    names = [l.name for l in mat.spp_layers]
    inputs = (set(bpy.data.meshes),set(bpy.data.objects),set(bpy.data.materials))
    out = folder/"Layers.spp"
    assert bpy.ops.export_scene.painter_model(filepath=str(out),size="256")=={"FINISHED"}
    assert not mat.spp_uid and [l.name for l in mat.spp_layers]==names and not mat.spp_report
    assert inputs==(set(bpy.data.meshes),set(bpy.data.objects),set(bpy.data.materials))
    assert second.modifiers[0].levels==1 and len(second.data.polygons)==6
    check_scene(out,60)
    layers = folder/"Single.spp"
    assert bpy.ops.export_scene.painter_model(filepath=str(layers),size="256",mode="COMBINED",
                                             selected=False)=={"FINISHED"}
    with project.open_project(layers) as a:
        p = project.load(a)
        assert len(p.surfaces)==2
        for data in p.sets.values():
            assert len(data["stacks"][0]["stack"]["items"])==1
    with project.open_project(out) as a:
        full = project.load(a)
        with project.open_project(layers) as b:
            flat = project.load(b)
            for flag in full.cache[full.materials[0].uid]:
                assert np.array_equal(full.data(full.materials[0],flag),flat.data(flat.materials[0],flag))
    second.data.uv_layers.remove(second.data.uv_layers.active)
    second.data.update()
    ctx.view_layer.update()
    assert second in ctx.selected_objects and not second.data.uv_layers
    missing = folder/"No UV.spp"
    must_fail(lambda:spp_fresh.export(ctx,missing),"unwrap")
    assert not missing.exists()
    bpy.ops.mesh.primitive_circle_add(vertices=7,fill_type="NGON")
    polygon = ctx.active_object
    if not polygon.data.uv_layers:
        polygon.data.uv_layers.new(name="Map")
    for loop,xy in zip(polygon.data.loops,polygon.data.uv_layers.active.uv):
        v = polygon.data.vertices[loop.vertex_index].co
        xy.vector = (v.x*.5+.5,v.y*.5+.5)
    polygon.data.update()
    poly = folder/"Polygon.spp"
    assert bpy.ops.export_scene.painter_model(filepath=str(poly),selected=False,size="256")=={"FINISHED"}
    with project.open_project(poly) as a:
        p = project.load(a)
        assert len(p.surfaces[0].triangles)==5 and sum(p.surfaces[0].polygon_starts)==1
        assert len(p.surfaces[0].vertices)==7
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert bpy.ops.import_scene.painter_spp(filepath=str(out),size="256")=={"FINISHED"}
    obj = ctx.active_object
    obj.active_material_index = 0
    mat = obj.active_material
    mat.spp_rebuild_size = "256"
    assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
    assert [l.name for l in mat.spp_layers[1:-1]]==names
    copy = folder/"Second.spp"
    assert bpy.ops.export_scene.painter_spp(filepath=str(copy),size="256")=={"FINISHED"}
    assert copy.read_bytes()==out.read_bytes()
    mat.spp_layers[1].name = "Edited"
    edit = folder/"Third.spp"
    assert bpy.ops.export_scene.painter_spp(filepath=str(edit),size="256")=={"FINISHED"}
    with project.open_project(edit) as a:
        p = project.load(a)
        assert p.sets[int(mat.spp_uid)]["stacks"][0]["stack"]["items"][-1]["label"]=="Edited"


addon.register()
args = sys.argv[sys.argv.index("--")+1:]
templates = [p for a in args if not a.startswith("--") for p in sorted((root/a).glob("*.spt"))]
keep = next((root/a.split("=",1)[1] for a in args if a.startswith("--cases=")),None)
if keep:
    keep.mkdir(parents=True)
    cases(keep,templates)
else:
    with TemporaryDirectory(dir=root/"work") as scratch:
        cases(Path(scratch),templates)
addon.unregister()
print("PASS fresh projects, PBR materials, modifiers, normals, UVs, colors, masks and edits.",
      len(templates),"optional templates")
