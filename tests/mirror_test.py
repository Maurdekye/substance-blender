"""Verify pixels in a real 3D Texture Paint stroke, independent of button state."""
from pathlib import Path
import sys

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph, gestures, projection, symmetry

addon.register()
ctx = bpy.context
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_plane_add()
obj = ctx.object
mat = bpy.data.materials.new("Mirror test")
obj.data.materials.append(mat)
graph.initialize(mat,{},(.2,.12,.3))
mat.spp_size = "256"
paint = ctx.tool_settings.image_paint
a = next(area for area in ctx.screen.areas if area.type=="VIEW_3D")
r = next(region for region in a.regions if region.type=="WINDOW")


def dab():
    assert bpy.ops.spp.add(kind="PAINT")=={"FINISHED"}
    gestures.size_parent(paint).size = 7
    ctx.view_layer.update()
    xy = r.width*.56,r.height*.53
    gestures.line(ctx,xy,(xy[0]+2,xy[1]+2))
    return projection.rgba(paint.canvas)[:,:,3]


def matches(actual,expected):
    # Native jitter in edge alpha can differ by a few byte levels.
    assert np.array_equal(actual>.2,expected>.2)
    assert np.max(np.abs(actual-expected))<=5./255.


with ctx.temp_override(area=a,region=r):
    # Use the factory projection in background mode, where updating a
    # RegionView3D by hand can require an unavailable GPU context.
    obj.rotation_mode = "QUATERNION"
    obj.rotation_quaternion = ctx.region_data.view_rotation
    obj.scale = (3.,3.,3.)
    ctx.view_layer.update()
    bpy.ops.ed.undo_push(message="Mirror fixture")
    initial = dab()
    n = int((initial>.2).sum())
    assert n and not initial[:,:128].any()
    assert bpy.ops.spp.tool(action="MIRROR")=={"FINISHED"}
    assert obj.data.use_mirror_x and paint.use_symmetry_x
    x = dab()
    matches(x,np.maximum(initial,initial[:,::-1]))
    obj.data.use_mirror_y = True
    four = dab()
    matches(four,np.maximum(x,x[::-1]))
    assert int((four>.2).sum())==4*n
    assert bpy.ops.spp.tool(action="MIRROR")=={"FINISHED"}
    assert not symmetry.active(ctx) and symmetry.remembered(ctx)=="XY"
    assert np.array_equal(dab(),initial)
    assert bpy.ops.spp.tool(action="MIRROR")=={"FINISHED"}
    assert symmetry.active(ctx)=="XY"
    assert bpy.ops.spp.symmetry(action="X")=={"FINISHED"}
    y = dab()
    matches(y,np.maximum(initial,initial[::-1]))
    assert bpy.ops.spp.symmetry(action="Y")=={"FINISHED"}
    assert np.array_equal(dab(),initial)
    assert bpy.ops.spp.symmetry(action="Z")=={"FINISHED"}
    assert symmetry.active(ctx)=="Z" and paint.use_symmetry_z
    assert bpy.ops.spp.symmetry(action="TOGGLE")=={"FINISHED"}
    assert not symmetry.active(ctx) and not paint.use_symmetry_z
    assert bpy.ops.spp.symmetry(action="TOGGLE")=={"FINISHED"}
    assert symmetry.active(ctx)=="Z"
    bpy.ops.spp.edit(action="EXIT")
addon.unregister()
print("PASS mirrored paint pixels",n,n*2,n*4,"disabled restored")
