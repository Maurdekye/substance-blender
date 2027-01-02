"""Check live propagation, perceptive filters and independent branches."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import channels, color_links, exporter, graph, stack_tools


def check(mat,expected):
    layer,source = mat.spp_layers[0:2]
    assert color_links.source(layer)==source
    assert np.allclose(layer.color,expected,atol=1.e-6),(layer.color[:],expected)
    assert color_links.shared(mat)==[(1,source,1)]
    with exporter.baker(bpy.context,mat,256) as read:
        sample = read("color")[127,127]
    encoded = tuple(map(color_links.encoded,expected))
    assert np.allclose(sample,encoded,atol=.001),(sample,encoded)


addon.register()
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_plane_add()
obj = bpy.context.active_object
mat = bpy.data.materials.new("Shared fills")
obj.data.materials.append(mat)
graph.initialize(mat,{},(.21,.35,.8))
graph.add_layer(mat,"Blue").color = (.12,.41,.76)
graph.add_layer(mat,"Blue",mask=graph.make_image("Own mask",256,1.))
layer,source = mat.spp_layers[:]
source.visible = False
assert not color_links.available(None,None)
assert bpy.ops.spp.color_link(index=0)=={"CANCELLED"}
assert bpy.ops.spp.color_link(index=1)=={"FINISHED"}
check(mat,source.color)
source.color = (.07,.24,.59)
check(mat,source.color)
source.adjust = True
source.hue,source.saturation,source.value = .43,.61,.8
check(mat,color_links.color(source))
source.color_perceptive = True
check(mat,color_links.color(source))
# Hue and saturation at neutral. Lightness should interpolate in display space.
source.hue,source.saturation,source.value = .5,1.,1.4
expected = [color_links.linear(.4+.6*color_links.encoded(x)) for x in source.color]
check(mat,expected)
source.adjust = False
check(mat,source.color)
layer.color = (.9,.3,.2)
assert not layer.color_link and not color_links.shared(mat)
source.color = (.8,.01,.5)
assert np.allclose(layer.color,(.9,.3,.2))
assert bpy.ops.spp.color_link(index=1)=={"FINISHED"}
source.adjust = True
with TemporaryDirectory(dir=root/"work") as path:
    file = str(Path(path)/"source.blend")
    assert bpy.ops.wm.save_as_mainfile(filepath=file)=={"FINISHED"}
    assert bpy.ops.wm.open_mainfile(filepath=file)=={"FINISHED"}
    mat = bpy.context.active_object.active_material
    check(mat,color_links.color(mat.spp_layers[1]))
layer,source = mat.spp_layers[:]
source.source = "RECOVERED"
source["spp_origin"] = "7"
layer.marked = source.marked = True
stack_tools.group(mat)
assert len(mat.spp_layers)==3
# Duplicate and paste assign a new source identifier inside each copied branch.
channels.duplicate(mat)
assert len(mat.spp_layers)==6
stack_tools.copy(mat,"LAYER")
mat.spp_layers[0].folded = True
stack_tools.paste(mat,"LAYER")
assert len(mat.spp_layers)==9
links = set()
for i in (1,4,7):
    layer,source = mat.spp_layers[i:i+2]
    assert color_links.source(layer)==source and source.color_perceptive
    assert source.anchor_id not in links
    links.add(source.anchor_id)
    if i!=7:
        assert not source.get("spp_origin") and source.source!="RECOVERED"
    source.color = (.1,.1*i,.2)
for i in (1,4,7):
    layer,source = mat.spp_layers[i:i+2]
    assert np.allclose(layer.color,color_links.color(source))
    assert np.isclose(source.color[1],.1*i)
before = tuple(mat.spp_layers[1].color)
mat.spp_index = 2
stack_tools.remove(mat)
assert not mat.spp_layers[1].color_link
assert np.allclose(mat.spp_layers[1].color,before)
assert len(color_links.shared(mat))==2
addon.unregister()
print("PASS shared color updates, direct override, graph, folders, copies and deletion")
