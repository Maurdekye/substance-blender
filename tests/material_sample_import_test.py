"""Exercise a fixed eight-channel sample and paint stroke on every project."""
from hashlib import sha256
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root),str(root/"tests")]
import io_scene_spp as addon
from io_scene_spp import graph, project, projection, material_sample as sample, material_ink as ink


def digest(path):
    h = sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(2**20),b""):
            h.update(block)
    return h.digest()


def read(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert bpy.ops.import_scene.painter_spp(filepath=str(path),size="256")=={"FINISHED"}
    return bpy.context.active_object


def texel(mat):
    # The background test has no GPU. Read a fixed texel of each unlit
    # saved map and use the project defaults where no map was stored.
    result = {}
    for key,_,flag,default,_ in graph.CHANNEL_INFO:
        image = graph.get_image(mat,flag)
        if image:
            a = projection.rgba(image)
            y,x = a.shape[0]*3//8,a.shape[1]*5//8
            rgb = a[y,x,:3]
            if image.colorspace_settings.name=="sRGB" and not image.is_float:
                rgb = np.where(rgb<=.04045,rgb/12.92,((rgb+.055)/1.055)**2.4)
            result[key] = sample.normalize(key,rgb)
        elif key=="color":
            result[key] = tuple(mat.spp_diffuse)
        else:
            result[key] = default
    return result


def check_file(path,folder,source):
    obj = read(path)
    copy = folder/"Unchanged.spp"
    assert bpy.ops.export_scene.painter_spp(filepath=str(copy),size="256",all_sets=True)=={"FINISHED"}
    assert digest(copy)==source
    expected = {}
    y,x = np.mgrid[:256,:256]
    stroke = np.round(np.clip((51.-np.hypot(x-165,y-102))/18.,0.,1.)*255.)/255.
    for j,mat in enumerate(obj.data.materials):
        obj.active_material_index = j
        mat.spp_size = "256"
        values = texel(mat)
        ink.pin(bpy.context.scene,values,0)
        assert bpy.ops.spp.material_ink(action="USE",index=0)=={"FINISHED"}
        layer = graph.selected(mat)
        assert bpy.context.tool_settings.image_paint.canvas==layer.coverage
        name = layer.name
        assert name.startswith("Material ") and name.split()[-1].isdigit()
        pixels = projection.rgba(layer.coverage)
        pixels[:,:,:3] = stroke[:,:,None]
        layer.coverage.pixels.foreach_set(pixels.ravel())
        layer.coverage.update()
        bpy.ops.spp.edit(action="EXIT")
        expected[mat.spp_uid] = (name,values)
    assert len(expected)==len(obj.data.materials)
    out = folder/"Edited.spp"
    assert bpy.ops.export_scene.painter_spp(filepath=str(out),size="256",all_sets=True)=={"FINISHED"}
    with project.open_project(path) as a,project.open_project(out) as b:
        old,new = project.load(a),project.load(b)
        assert old.model_hash==new.model_hash
        for m in old.materials:
            uid = m.uid
            before = old.sets[uid]["stacks"][0]["stack"]["items"]
            after = new.sets[uid]["stacks"][0]["stack"]["items"]
            assert after[:-1]==before
            assert after[-1]["label"]==expected[str(uid)][0]
    obj = read(out)
    worst = 0.
    count = len(expected)
    for j,mat in enumerate(obj.data.materials):
        obj.active_material_index = j
        name,values = expected.pop(mat.spp_uid)
        mat.spp_rebuild_size = "256"
        assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
        layer = mat.spp_layers[1]
        assert layer.name==name and layer.use_mask and layer.mask
        assert layer.blend_height==layer.blend_normal=="MIX"
        delta = float(np.abs(stroke-projection.rgba(layer.mask)[:,:,0]).max())
        for k,v in values.items():
            assert getattr(layer,"use_"+k),k
            actual = getattr(layer,k)
            diff = float(np.abs(np.asarray(actual)-v).max())
            assert diff<.0001,(j,k,diff,actual,v)
            delta = max(delta,diff)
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
print("PASS eight-channel material samples and strokes on",checked,"sets in",len(seen),
      "distinct projects. Maximum absolute error",worst)
