"""Keep untouched pixels matched and release the correction where paint changes."""
from pathlib import Path
import sys

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
import io_scene_spp as addon
from io_scene_spp import graph, detail, exporter, projection


def material():
    return bpy.context.active_object.active_material


def image(name, value):
    rgba = np.ones((256, 256, 4), dtype=np.float32)
    rgba[:, :, :3] = value
    if name == "height":
        rgba[:, :128, :3] -= 2.75
    return graph.packed(name, rgba, floating=True)


def sample(mat, keys):
    with exporter.baker(bpy.context, mat, 256) as read:
        fields = {key: read(key).copy() for key in keys}
        for key in ("color","glow"):
            if key in fields:
                rgb = fields[key]
                fields[key] = np.where(rgb<=.04045,rgb/12.92,((rgb+.055)/1.055)**2.4)
        return fields


def close(a, b, tolerance=.002):
    error = np.abs(a-b)
    assert np.isfinite(error).all()
    assert error.mean() < tolerance, (error.mean(), a.min(), a.max(), np.min(b), np.max(b))


addon.register()
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.mesh.primitive_plane_add()
ob = bpy.context.active_object
mat = bpy.data.materials.new("Signed test")
ob.data.materials.append(mat)
saved = {"color": (.65, .3, .42), "rough": .46, "metal": .44, "height": 1.25,
         "normal": (.55, .46, .95), "glow": (.04, .1, .24), "alpha": .63, "ao": .7}
images = {flag: image(key, saved[key]) for key, _, flag, *_ in graph.CHANNEL_INFO}
graph.initialize(mat, images, (.5, .5, .5))
cached = sample(mat, saved)
assert cached["height"].min() < -1.4 and cached["height"].max() > 1.2
mat.spp_ready = False
folder = mat.spp_layers.add()
folder.name = "Reconstructed"
folder.source = "REBUILD"
folder.folder = True
folder["resolution"] = 256
layer = mat.spp_layers.add()
layer.depth = 1
layer.name = "Editable"
layer.rough = .9
layer.height = -.3
layer.color = (.24, .12, .37)
layer.glow = (.11, .21, .31)
for key in saved:
    setattr(layer, "use_" + key, True)
mat.spp_index = 0
mat.spp_ready = True
graph.build(mat)
raw = sample(mat, saved)
close(raw["height"], -.3)
close(raw["rough"], .9)

assert not folder.follow_edits
folder.follow_edits = True
# The initial snapshot is taken before edits, as for an original stack.
assert detail.initial(bpy.context,mat,"CPU")=="CPU"
assert detail.preview_mode(folder,True)=="AUTO"
for key,field in sample(mat,saved).items():
    close(field,cached[key])

# Three regions with zero, partial and strong changes. Use the measured raw
# channel to check the same continuous response on a real Blender bake.
array = np.ones((256,256,4),np.float32)
array[:,:,:3] = raw["color"]
array[:,80:160,0] += .1375
array[:,160:,:3] = (.97,.85,.04)
layer.paint = graph.packed("Edits",array,floating=True,alpha=True)
layer.height = .1
layer.rough = .05
folder.retain_detail = False
now = sample(mat,("color","rough","height"))
folder.retain_detail = True
follow = sample(mat,now)
close(follow["height"],now["height"])
close(follow["rough"],now["rough"])
close(follow["color"][:,4:74],cached["color"][:,4:74])
close(follow["color"][:,165:250],now["color"][:,165:250])
ref = raw["color"]
delta = cached["color"]-ref
distance = np.linalg.norm(now["color"]-ref,axis=2)
x = np.clip((distance-detail.FADE_START)/(detail.FADE_END-detail.FADE_START),0.,1.)
weight = (1.-x*x*(3-2*x))[:,:,None]
close(weight[:,85:155],.5,.005)
for strength in (1.,.5,0.):
    folder.match = strength
    close(sample(mat,("color",))["color"],np.clip(now["color"]+weight*strength*delta,0,1))

folder.match = 1.
assert detail.preview_mode(folder,True)=="AUTO"
folder.follow_edits = False
static = sample(mat,now)
close(static["color"],np.clip(now["color"]+delta,0,1))
close(static["height"],cached["height"]+.4)
assert np.abs(static["height"]-follow["height"]).mean()>.3
folder.follow_edits = True
path = str(root/"work"/"adaptive-detail.blend")
bpy.ops.wm.save_as_mainfile(filepath=path,check_existing=False)
bpy.ops.wm.open_mainfile(filepath=path)
mat = material()
folder = mat.spp_layers[0]
assert folder.follow_edits and folder.retain_detail and detail.preview_mode(folder,True)=="AUTO"
for key,result in sample(mat,now).items():
    close(result,follow[key])
addon.unregister()
print("PASS follow edits, eight channels, signed relief, untouched and repainted pixels, smooth fade and reload")
