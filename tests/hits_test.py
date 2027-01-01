"""Occlusion, evaluated slots, scaled decal proportions and world-space distances."""
from pathlib import Path
import sys

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from mathutils import Vector, Euler
from types import SimpleNamespace
from io_scene_spp import graph, hits, projection, projectors, sets

addon.register()
c = bpy.context
bpy.ops.wm.read_factory_settings(use_empty=True)
meshes = []
for z in [0,1,2]:
    bpy.ops.mesh.primitive_plane_add(size=2,location=(0,0,z))
    obj = c.active_object
    obj.scale = (-.55,2.1,4.) if z == 1 else (.9,.9,.2)
    meshes.append(obj)
back,middle,front = meshes
front.display_type = "WIRE"
c.view_layer.update()
deps = c.evaluated_depsgraph_get()
ray = Vector((.1,.2,5)),Vector((0,0,-1))
assert hits.cast(deps,meshes,*ray,reach=3.) is None
hit = hits.cast(deps,meshes,*ray)
assert hit.obj==middle and abs(hit.distance-4)<1.e-5 and np.allclose(hit.point.z,0,atol=1e-6)
assert hits.cast(deps,reversed(meshes),*ray).obj==middle
front.display_type = "SOLID"
c.view_layer.update()
assert hits.cast(deps,meshes,*ray).obj==front
assert hits.cast(deps,[middle,back],*ray).obj==middle
front.scale.z = 0.
c.view_layer.update()
assert hits.cast(deps,meshes,*ray).obj==middle

for name in ("Empty","Target"):
    mat = bpy.data.materials.new(name)
    graph.initialize(mat,{},(.3,.3,.3))
    mat.spp_size = "256"
    middle.data.materials.append(mat)
middle.data.polygons[0].material_index = 1
middle.active_material_index = 1
middle.modifiers.new("Subdivision","SUBSURF").levels = 2
sets.visibility(middle,(),1)
c.view_layer.update()
ev = middle.evaluated_get(deps)
hit = hits.cast(deps,[middle],*ray)
assert hit and hit.slot==1 and ev.data.polygons[hit.face].material_index==1 and hit.material()==mat
view = SimpleNamespace(view_rotation=Euler((0,0,.2)).to_quaternion())
box = projection.surface_frame(ev,view,hit,(32,16),.21,.4,.35)
axes = np.asarray(ev.matrix_world.to_3x3()) @ np.linalg.inv(box[1])
sizes = np.linalg.norm(axes,axis=0)
assert np.allclose(sizes/sizes[0],(1,.5,.4))
assert np.allclose(axes.T@axes,np.diag(sizes*sizes),atol=1e-6),axes.T@axes
assert np.linalg.det(axes)>0, np.linalg.det(axes)
mat.spp_stamp = graph.packed("Patch",np.ones((16,32,4),np.float32),color=True,alpha=True)
layer = projection.place(middle,ev.data,box,"DECAL")
assert np.max(projection.rgba(layer.paint)[:,:,3]) > .9
handle = bpy.data.objects.new("Box",None)
handle.parent = middle
c.collection.objects.link(handle)
projectors.set_box(handle,middle,projectors.matrix(layer))
c.view_layer.update()
assert np.allclose(handle.matrix_world.to_3x3(),axes,atol=1e-5) and min(handle.scale)>0
middle.hide_select = True
assert not hits.selectable(c,middle)
addon.unregister()
print("PASS visible mesh order, wire and singular objects, evaluated slots, mirrored decal and projector")
