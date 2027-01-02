"""Test independent layer, folder and native face masks on a two-piece mesh."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import (exporter, geometry_masks as gm, graph, projection,
                          replay, spp_plan, stack_tools, topology)

addon.register()
bpy.ops.wm.read_factory_settings(use_empty=True)
ctx = bpy.context
mesh = bpy.data.meshes.new("Panels")
obj = bpy.data.objects.new("Panels",mesh)
ctx.collection.objects.link(obj)
ctx.view_layer.objects.active = obj
obj.select_set(True)
mesh.from_pydata([(x,y,z) for z in (0,1) for x,y in [(0,0),(1,0),(1,1),(0,1)]],
                 [],[(0,1,2,3),(4,5,6,7)])
uv = mesh.uv_layers.new()
uv.uv.foreach_set("vector",np.float32([(x*.5+i*.5,y) for i in (0,1)
                          for x,y in ((0,0),(1,0),(1,1),(0,1))]).ravel())
mesh.update()
assert bpy.ops.spp.new_material()=={"FINISHED"}
mat = obj.active_material
mat.spp_size = "256"
names,index = gm.catalog(replay.Target(obj))
assert len(names)==2 and index.tolist()==[1,1,2,2]
topology.write(mesh,topology.PART,[1,2])
mesh["spp_part_names"] = mat["spp_part_names"] = '["Outside","Inside"]'
mesh.update()
names,index = gm.catalog(replay.Target(obj))
assert names==("Outside","Inside")
assert gm.include(names,"")==[True,True]
for value in ("1",'[true,0]','["true",[]]','[false,[1]]'):
    try:
        gm.parse(value)
        raise AssertionError(value)
    except (ValueError,TypeError):
        pass

base = graph.add_layer(mat,"Base")
base.color = (0.,0.,0.)
layer = graph.add_layer(mat,"Thread",mask=graph.make_image("Grayscale",256,.5))
layer.color = (.8,.4,.2)
layer.use_rough = True
layer.rough = .79
mask = projection.rgba(layer.mask).copy()


def samples():
    with exporter.baker(ctx,mat,256) as read:
        # Export returns display-encoded base color. Compare to the linear fill values.
        s = read("color")[127,[64,192],0]
        return np.where(s<.04045,s/12.92,((s+.055)/1.055)**2.4)


def change(action,part=-1,**kw):
    assert bpy.ops.spp.geometry(action=action,part=part,**kw)=={"FINISHED"}


change("ONLY",0)
assert layer.geometry_count==1 and layer.geometry_total==2 and layer.geometry.packed_file
assert gm.matches_source(layer)
assert np.allclose(samples(),[.4,0],atol=.003)
change("ENABLE")
assert layer.geometry and not layer.use_geometry and np.allclose(samples(),[.4,.4],atol=.003)
layer.use_mask = False
change("ENABLE")
assert np.allclose(samples(),[.8,0],atol=.003)
layer.use_mask = True
change("EXCEPT",0)
assert np.allclose(samples(),[0,.4],atol=.003)
assert np.array_equal(mask,projection.rgba(layer.mask))
count = len(bpy.data.images)
for i in range(10):
    change("INVERT")
assert len(bpy.data.images)==count
change("NONE")
assert layer.geometry.size[0]==1 and np.allclose(samples(),[0,0],atol=.003)
change("TOGGLE",1)
assert layer.geometry.size[0]==256
change("REFRESH")
assert np.allclose(samples(),[0,.4],atol=.003)
assert bpy.ops.spp.edit(action="DUPLICATE")=={"FINISHED"}
clone,original = mat.spp_layers[:2]
assert clone.geometry!=original.geometry and clone.geometry_rule==original.geometry_rule
change("ONLY",0)
assert original.geometry_rule!=clone.geometry_rule
stack_tools.copy(mat,"CONTENT")
mat.spp_index = 1
before = mat.spp_layers[1].geometry_rule
stack_tools.paste(mat,"CONTENT")
assert mat.spp_layers[1].geometry_rule==before
mat.spp_index = 0
assert bpy.ops.spp.edit(action="DELETE")=={"FINISHED"}
graph.add_layer(mat,"Folder",folder=True)
mat.spp_layers[1].depth = 1
change("ONLY",0)
graph.build(mat)
assert np.allclose(samples(),[0,0],atol=.003)
mat.spp_index = 1
assert len(list(gm.paint_rules(mat)))==2
mesh.polygons[0].select = True
mesh.polygons[1].select = False
mesh.polygons[1].hide = True
mesh.update()
old = [(p.hide,p.select) for p in mesh.polygons]
gm.restrict_faces(obj,mat,True)
assert mesh.use_paint_mask and all(p.hide for p in mesh.polygons)
gm.restore_faces(mesh)
assert not mesh.use_paint_mask and [(p.hide,p.select) for p in mesh.polygons]==old
assert not any(a.name.startswith(".spp_excluded") for a in mesh.attributes)
change("ALL",index=0)
assert np.allclose(samples(),[0,.4],atol=.003)
mat["spp_tile_count"] = 2
assert spp_plan.check([mat]).combined
mat["spp_tile_count"] = 1
mat["spp_part_names"] = '["Outside"]'
assert spp_plan.check([mat]).combined
mat["spp_part_names"] = mesh["spp_part_names"]
assert not spp_plan.check([mat]).combined

with TemporaryDirectory(dir=root/"work") as folder:
    path = str(Path(folder)/"parts.blend")
    assert bpy.ops.wm.save_as_mainfile(filepath=path)=={"FINISHED"}
    assert bpy.ops.wm.open_mainfile(filepath=path)=={"FINISHED"}
    mat = ctx.active_object.active_material
    assert mat.spp_layers[1].geometry.packed_file and mat.spp_layers[1].mask.packed_file
    assert np.allclose(samples(),[0,.4],atol=.003)

addon.unregister()
print("PASS independent geometry masks, materials, folders, paint-through state and packed edits")
