"""Local material generation, UV sampling, editing, brush coverage and persistence."""
from pathlib import Path
import sys

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
import io_scene_spp as addon
from io_scene_spp import graph, surface, finishes, exporter, projection, channels


def sample(mat, keys=("color", "height", "rough", "normal", "ao", "metal")):
    with exporter.baker(bpy.context, mat, 256) as bake:
        return {key: bake(key) for key in keys}


def active():
    return bpy.context.active_object.active_material


def inspect():
    rng = np.random.default_rng(2000)
    u, v = (rng.random((48, 48)) for _ in (0, 1))
    for key in finishes.FINISHES:
        x = finishes.fields(key, u, v)
        y = finishes.fields(key, u + 1., v - 1.)
        assert np.max(np.abs(x - y)) < .0001, key
        img = finishes.texture(key, 128)
        assert img.dtype == np.float32 and img.shape == (128, 128, 4)
        assert img.min() >= 0 and img.max() <= 1 and img[:, :, 0].std() > .02
        preview = finishes.preview(key)
        assert preview.shape == (96, 96, 4) and np.isfinite(preview).all()
        n = finishes.normals(img)[:, :, :3] * 2 - 1
        assert np.allclose(np.linalg.norm(n, axis=2), 1., atol=1e-5)


inspect()
addon.register()
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.mesh.primitive_plane_add()
assert bpy.ops.spp.new_material() == {"FINISHED"}
mat = active()
mat.spp_size = "256"
assert bpy.ops.spp.finish(kind="JERSEY") == {"FINISHED"}
layer = graph.selected(mat)
assert layer.finish_tile.packed_file and layer.finish_normal.packed_file
assert layer.use_height and layer.use_ao and not layer.use_normal
layer.use_normal = True
layer.finish_scale = (1., 1.)
layer.finish_density = 1.
a = sample(mat)
for key, px in a.items():
    assert np.isfinite(px).all(), key
    if key != "metal":
        assert px.std() > .002, (key, px.std())
assert a["height"].mean() < 0 and a["rough"].mean() > .7
assert a["normal"][:, :, 2].mean() > .93
layer.finish_detail = False
muted = sample(mat)
assert np.allclose(muted["rough"], .7, atol=.001) and np.allclose(muted["height"], 0., atol=.001)
assert np.allclose(muted["ao"], 1., atol=.001)
assert np.allclose(muted["normal"], (.5, .5, 1.), atol=.001)
layer.finish_detail = True
layer.finish_rotation = np.pi * .5
rot = sample(mat, ("height", "normal"))
# UVs are stored bottom to top. World +90 around Z turns the horizontal normal toward +V.
assert np.mean(np.abs(rot["height"] - np.rot90(a["height"], -1))) < .001
nr = np.rot90(a["normal"], -1)
assert np.mean(np.abs(rot["normal"][:, :, 1] - nr[:, :, 0])) < .001
assert np.mean(np.abs(rot["normal"][:, :, 0] - (1. - nr[:, :, 1]))) < .001
layer.finish_rotation = 0.
layer.finish_offset = (.25, -.25)
moved = sample(mat, ("height",))
assert np.mean(np.abs(moved["height"] - np.roll(a["height"], (-64, 64), axis=(0, 1)))) < .001
layer.finish_offset = (0., 0.)
layer.height = -.14
layer.rough = .42
layer.finish_tint = (.7, .1, .3)
b = sample(mat, ("color", "height", "rough"))
assert np.allclose(b["height"], a["height"] - .14, atol=.001)
assert np.allclose(b["rough"], a["rough"] - .28, atol=.001)
assert bpy.ops.spp.channel(channel="height") == {"FINISHED"}
assert bpy.context.tool_settings.image_paint.canvas == layer.map_height
assert layer.map_height.is_float and layer.map_height.packed_file
assert bpy.ops.spp.edit(action="EXIT") == {"FINISHED"}
layer.finish_amplitude = 0.
layer.rough = .1
c = sample(mat, ("height", "rough"))
assert np.mean(np.abs(b["height"] - c["height"])) < .001
assert abs(c["rough"].mean() - b["rough"].mean()) > .25
assert bpy.ops.spp.channel(action="CLEAR", channel="height") == {"FINISHED"}
assert np.allclose(sample(mat, ("height",))["height"], -.14, atol=.001)
# A surface brush starts empty. A copied coverage image remains independent.
assert bpy.ops.spp.finish(kind="DENIM", mode="PAINT") == {"FINISHED"}
layer = graph.selected(mat)
assert layer.coverage and bpy.context.tool_settings.image_paint.canvas == layer.coverage
assert bpy.ops.spp.edit(action="EXIT") == {"FINISHED"}
assert np.allclose(sample(mat, ("height",))["height"], -.14, atol=.001)
cover = projection.rgba(layer.coverage)
cover[:128, :, :3] = 1.
layer.coverage.pixels.foreach_set(cover.ravel())
layer.coverage.update()
layer.coverage.pack()
channels.duplicate(mat)
assert mat.spp_layers[0].coverage != mat.spp_layers[1].coverage
assert mat.spp_layers[0].finish_tile == mat.spp_layers[1].finish_tile
mat.spp_layers[0].visible = False
x = sample(mat)
assert np.allclose(x["height"][128:], -.14, atol=.001)
assert np.abs(x["height"][:128] + .14).mean() > .01
path = str(root / "work" / "finish.blend")
bpy.ops.wm.save_as_mainfile(filepath=path, check_existing=False)
bpy.ops.wm.open_mainfile(filepath=path)
mat = active()
graph.build(mat)
y = sample(mat)
for key in x:
    assert np.max(np.abs(x[key] - y[key])) < .002, key
before = len(mat.spp_layers)
for key in finishes.FINISHES:
    assert bpy.ops.spp.finish(kind=key, mode="REPLACE") == {"FINISHED"}
    layer = graph.selected(mat)
    assert layer.finish == key and layer.coverage
    assert layer.finish_tile == surface.image(key)
assert len(mat.spp_layers) == before
addon.unregister()
print("PASS",len(finishes.FINISHES),"surface presets, UV repeat, normal rotation, edited values, brush, freeze, clone and reload")
