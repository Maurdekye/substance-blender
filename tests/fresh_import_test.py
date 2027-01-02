"""Start fresh with each distinct test model. Check geometry and repeat a masked edit."""
from hashlib import sha256
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph, project, projection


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


def geometry(obj):
    mesh = obj.data
    mesh.calc_loop_triangles()
    a = np.empty((len(mesh.vertices),3),np.float32)
    mesh.vertices.foreach_get("co",a.ravel())
    slots = np.empty(len(mesh.polygons),np.int32)
    mesh.polygons.foreach_get("material_index",slots)
    faces = np.empty(len(mesh.loop_triangles),np.int32)
    mesh.loop_triangles.foreach_get("polygon_index",faces)
    loops = np.empty((len(mesh.loop_triangles),3),np.int32)
    mesh.loop_triangles.foreach_get("loops",loops.ravel())
    index = np.empty(len(mesh.loops),np.int32)
    mesh.loops.foreach_get("vertex_index",index)
    uv = np.empty((len(mesh.loops),2),np.float32)
    mesh.uv_layers.active.uv.foreach_get("vector",uv.ravel())
    return a[index[loops]],uv[loops],slots[faces]


def check_file(path,folder):
    obj = load(path)
    positions,uv,slots = geometry(obj)
    lo,hi = positions.min(axis=(0,1)),positions.max(axis=(0,1))
    expected = (positions-(lo+hi)*.5)/((hi-lo).max()*.5)
    mask = np.ones((256,256,4),np.float32)
    mask[:,:,:3] = .13
    mask[38:171,21:188,:3] = .88
    used = np.unique(slots)
    for j in used:
        obj.active_material_index = int(j)
        mat = obj.active_material
        mat.spp_size = "256"
        layer = graph.add_layer(mat,"Fixed patch",mask=graph.packed("Swatch",mask))
        layer.color = (.23,.52,.19)
        layer.opacity = .76
        graph.build(mat)
    dest = folder/"New model.spp"
    assert bpy.ops.export_scene.painter_model(filepath=str(dest),size="256")=={"FINISHED"}
    with project.open_project(dest) as archive:
        data = project.load(archive)
        assert len(data.materials)==len(used)
        assert sum(len(s.triangles) for s in data.surfaces)==len(uv)
        for j,slot in enumerate(used):
            parts = [s for s in data.surfaces if s.material==j]
            actual = np.concatenate([s.vertices[s.triangles] for s in parts])
            actual = actual[:,:,[0,2,1]]
            actual[:,:,1] *= -1
            tex = np.concatenate([s.uv_sets[0][s.triangles] for s in parts])
            check = slots==slot
            assert np.allclose(actual,expected[check],atol=.000003),j
            assert np.array_equal(tex,uv[check]),j
    obj = load(dest)
    worst = 0.
    assert len(obj.data.materials)==len(used)
    for j,mat in enumerate(obj.data.materials):
        obj.active_material_index = j
        mat.spp_rebuild_size = "256"
        assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
        layer = mat.spp_layers[1]
        assert layer.name=="Fixed patch" and layer.mask and layer.use_mask
        assert np.allclose(layer.color,(.23,.52,.19),atol=1.e-5)
        loss = np.abs(projection.rgba(layer.mask)[:,:,0]-mask[:,:,0]).max()
        assert loss<=.00201,loss
        worst = max(worst,float(loss))
        layer.name = "Fixed patch edited"
        layer.opacity_color = .58
    edit = folder/"Changed model.spp"
    assert bpy.ops.export_scene.painter_spp(filepath=str(edit),size="256",all_sets=True)=={"FINISHED"}
    obj = load(edit)
    for j,mat in enumerate(obj.data.materials):
        obj.active_material_index = j
        mat.spp_rebuild_size = "256"
        assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
        layer = mat.spp_layers[1]
        assert layer.name=="Fixed patch edited"
        assert abs(layer.opacity_color-.58)<.00001,(layer.opacity,layer.opacity_color)
    return len(used),worst,len(uv)


addon.register()
args = sys.argv[sys.argv.index("--")+1:]
folders = [root/arg for arg in args] or [root/"samples"]
seen = set()
checked = worst = triangles = 0
for folder in folders:
    for path in sorted(folder.glob("*.spp")):
        old = digest(path)
        if old in seen:
            continue
        print("Checking project",len(seen)+1,flush=True)
        seen.add(old)
        with TemporaryDirectory(dir=root/"work") as temp:
            count,error,n = check_file(path,Path(temp))
        checked += count
        worst = max(worst,error)
        triangles += n
        print("SETS",count,"maximum loss",error,"triangles",n,flush=True)
        assert digest(path)==old
assert checked
addon.unregister()
print("PASS new .spp and second edit on",checked,"sets in",len(seen),
      "distinct projects. Triangles",triangles,"maximum mask error",worst)
