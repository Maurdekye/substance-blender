"""Raw, saved and corrected material channels, live edits and packed baselines."""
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
        return {key: read(key).copy() for key in keys}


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
assert bpy.ops.spp.match_color() == {"FINISHED"}
mat.spp_layer_channel = "height"
assert bpy.ops.spp.match_channels(action="CURRENT") == {"FINISHED"}
assert folder.reference and folder.reference_height and not folder.reference_rough
assert bpy.ops.spp.match_channels() == {"FINISHED"}
assert all(ready for _, _, ready in detail.candidates(mat, folder))
matched = sample(mat, saved)
for key in saved:
    close(matched[key], cached[key])
folder.retain_detail = False
check = sample(mat, saved)
for key in saved:
    close(check[key], raw[key])
folder.retain_detail = True
# A live change adds only the difference to the baseline, even for negative heights.
layer.height = -.1
layer.rough = .8
folder.match_rough = .5
changed = sample(mat, ["rough", "height"])
close(changed["height"], cached["height"] + .2)
close(changed["rough"], .8 + .5*(.46-.9))
folder.visible = False
close(sample(mat, ["height"])["height"], cached["height"])
folder.visible = True
path = str(root / "work" / "detail.blend")
bpy.ops.wm.save_as_mainfile(filepath=path, check_existing=False)
bpy.ops.wm.open_mainfile(filepath=path)
mat = material()
folder = graph.selected(mat)
for key in saved:
    base = getattr(folder, detail.baseline(key))
    assert base.is_float and base.packed_file
close(projection.rgba(folder.reference_height)[:, :, 0], -.3)
check = sample(mat, changed)
for key in changed:
    close(check[key], changed[key])
assert bpy.ops.spp.match_channels(action="REMOVE") == {"FINISHED"}
assert not any(ready for _, _, ready in detail.candidates(mat, folder))
check = sample(mat, ["height", "rough"])
close(check["height"], -.1)
close(check["rough"], .8)
addon.unregister()
print("PASS signed height, eight saved channels, edit deltas, mute, per-channel strengths, .blend reload and clear")
