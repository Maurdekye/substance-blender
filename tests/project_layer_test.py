"""Opt-in precise edit tests on a local project with a small single-tile stack."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph, mask_tools, projection
from io_scene_spp.patterns import mask_pixels

addon.register()
args = sys.argv[sys.argv.index("--")+1:]
paths = [root/f for f in args] or [root/"samples/blue.spp"]
assert bpy.app.background


def open_file(path,rebuild=True):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert bpy.ops.import_scene.painter_spp(filepath=str(path),size="256")=={"FINISHED"}
    m = bpy.context.active_object.active_material
    m.spp_size = m.spp_rebuild_size = "256"
    if rebuild:
        assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
    return m


def export(path):
    assert bpy.ops.export_scene.painter_spp(filepath=str(path),size="256")=={"FINISHED"}


def change(image,values):
    image.pixels.foreach_set(values.ravel())
    image.update()


def near(a,b,tol=.004):
    distance = np.abs(np.asarray(a)-np.asarray(b))
    assert distance.max()<=tol,(float(distance.mean()),float(distance.max()),tol)


def exercise(path,tmp):
    m = open_file(path,False)
    assert bpy.ops.spp.edit(action="PAINT")=={"FINISHED"}
    layer = graph.selected(m)
    layer.name = "Channel coverage"
    y,x = np.mgrid[:256,:256].astype("f")
    px = projection.rgba(layer.paint)
    px[20:135,49:88] = (.6,.2,.8,1.)
    change(layer.paint,px)
    layer.rough = .375
    layer.use_rough = True
    stroke = ((x-130)**2+(y-70)**2<29**2).astype("f")
    layer.cover_rough = graph.packed("Stroke",mask_pixels(stroke))
    layer.use_height = True
    height = x/150.-.73
    layer.map_height = graph.packed("Height",mask_pixels(height),floating=True)
    layer.use_normal = True
    layer.normal = (.6,.7,.9)
    assert bpy.ops.spp.edit(action="MASK_WHITE")=={"FINISHED"}
    assert bpy.ops.spp.effect(action="FILL",paint=False)=={"FINISHED"}
    layer.masks[-1].value = .75
    mask = mask_tools.coverage(layer)
    assert bpy.ops.spp.edit(action="FILL")=={"FINISHED"}
    fill = graph.selected(m)
    fill.name = "Original fill"
    fill.color = (.1,.2,.4)
    fill.use_rough = True
    fill.rough = .41
    assert bpy.ops.spp.edit(action="FOLDER")=={"FINISHED"}
    m.spp_layers[0].name = "Test folder"
    m.spp_layers[1].depth = m.spp_layers[2].depth = 1
    graph.build(m)
    first = tmp/"layers.spp"
    export(first)
    m = open_file(first)
    group,fill,layer = m.spp_layers[1:4]
    assert group.name=="Test folder" and group.folder and fill.depth==layer.depth==2
    assert fill.name=="Original fill" and layer.name=="Channel coverage"
    ids = [entry["spp_origin"] for entry in (group,fill,layer)]
    near(fill.color,(.1,.2,.4))
    near(fill.rough,.41)
    near(projection.rgba(layer.paint),px)
    near(projection.rgba(layer.map_rough)[:,:,0],.375)
    near(projection.rgba(layer.cover_rough)[:,:,0],stroke)
    near(projection.rgba(layer.map_height)[:,:,0],height,.0001)
    near(projection.rgba(layer.map_normal)[:,:,:3],(.6,.7,.9),.0001)
    near(projection.rgba(layer.mask)[:,:,0],mask)
    assert layer.cover_height and layer.cover_normal
    near(projection.rgba(layer.cover_height)[:,:,0],px[:,:,3])
    # Paint on the bitmap of the reopened layer, modify the fill and mask.
    m.spp_index = 3
    px[173:231,100:170] = (.8,.6,.4,1.)
    change(layer.paint,px)
    assert bpy.ops.spp.effect(action="FILL",paint=False)=={"FINISHED"}
    layer.masks[-1].value = .385
    next_mask = mask_tools.coverage(layer)
    fill.color = (.2,.55,.13)
    fill.use_rough = False
    group.opacity = .65
    scene = tmp/"local.blend"
    assert bpy.ops.wm.save_as_mainfile(filepath=str(scene))=={"FINISHED"}
    assert bpy.ops.wm.open_mainfile(filepath=str(scene),load_ui=False)=={"FINISHED"}
    second = tmp/"modified.spp"
    export(second)
    m = open_file(second)
    group,fill,layer = m.spp_layers[1:4]
    assert ids==[entry["spp_origin"] for entry in (group,fill,layer)]
    near(group.opacity*group.opacity_color,.65)
    near(fill.color,(.2,.55,.13))
    assert not fill.use_rough
    near(projection.rgba(layer.paint),px)
    near(projection.rgba(layer.mask)[:,:,0],next_mask)
    near(projection.rgba(layer.cover_rough)[:,:,0],stroke)
    near(projection.rgba(layer.map_height)[:,:,0],height,.0001)


for p in paths:
    with TemporaryDirectory(dir=root/"work") as folder:
        exercise(p,Path(folder))
addon.unregister()
print("PASS native layers, mask effects, channel coverage, 16-bit maps and re-editing",len(paths))
