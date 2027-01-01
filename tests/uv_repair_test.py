"""Retain source UV maps whenever a set needs an alternate or fresh unwrap."""
from pathlib import Path
from io import StringIO
import sys

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph, region_paint, region_mesh, sets, uv_repair

ctx = bpy.context


def read(layer):
    data = np.empty((len(layer.uv),2),np.float32)
    layer.uv.foreach_get("vector",data.ravel())
    return data


def check():
    ob = ctx.active_object
    me = ob.data
    if not me.materials:
        me.materials.append(bpy.data.materials.new("First"))
    me.materials.append(bpy.data.materials.new("Second"))
    me.polygons[1].material_index = 1
    src = read(me.uv_layers[0])
    original = src.copy()
    coords = list(me.polygons[1].loop_indices)
    original[coords] = 0
    me.uv_layers[0].uv.foreach_set("vector",original.ravel())
    assert sets.uv_audit(ob)=={1}
    layer = me.uv_layers.new(name="Saved")
    alt = 1.-src
    layer.uv.foreach_set("vector",alt.ravel())
    me.uv_layers.active_index = 0
    me.uv_layers[0].active_render = True
    report = StringIO()
    assert not uv_repair.recover(ob,{1},report)
    assert "Saved" in report.getvalue()
    expected = original.copy()
    expected[coords] = alt[coords]
    assert me.uv_layers.active.active_render
    assert np.array_equal(read(me.uv_layers.active),expected)
    assert np.array_equal(read(me.uv_layers[0]),original)
    assert np.array_equal(read(me.uv_layers[1]),alt)
    try:
        uv_repair.create(ctx,ob,0)
        assert False
    except ValueError as exc:
        assert "already" in str(exc)

    me.uv_layers.remove(me.uv_layers[-1])
    me.uv_layers.active_index = 0
    moved = me.uv_layers[1]
    moved.uv.foreach_set("vector",(alt+1.3).ravel())
    assert uv_repair.alternate(me,1) is None
    me.uv_layers.remove(moved)
    other = ob.copy()
    ctx.collection.objects.link(other)
    assert me.users==2
    scene_count = len(bpy.data.scenes)
    object_count = len(bpy.data.objects)
    scene = ctx.scene
    assert bpy.ops.spp.generate_uv(slot=1)=={"FINISHED"}
    assert len(bpy.data.scenes)==scene_count and len(bpy.data.objects)==object_count
    assert ctx.scene==scene and ctx.active_object==ob and ctx.mode=="OBJECT"
    assert ob.active_material_index==1 and ob.data!=me and other.data==me
    assert np.array_equal(read(me.uv_layers[0]),original) and len(me.uv_layers)==1
    assert np.array_equal(read(ob.data.uv_layers[0]),original)
    new = read(ob.data.uv_layers.active)
    assert np.isfinite(new).all() and new.min()>=0 and new.max()<=1.
    assert np.any(new[coords])
    new[coords] = 0.
    assert np.array_equal(original,new) and not sets.uv_audit(ob)
    assert bpy.ops.spp.new_material()=={"FINISHED"}
    mat = ob.active_material
    graph.add_layer(mat,"Test")
    mat.spp_size = "256"
    image = region_paint.apply(ctx,mat,region_mesh.Mesh(ob.data,1).uv,ctx.window_manager.spp_region)
    assert graph.selected(mat).mask==image

    bpy.ops.mesh.primitive_plane_add()
    plane = ctx.active_object
    plane.data.uv_layers.remove(plane.data.uv_layers[0])
    assert bpy.ops.spp.generate_uv()=={"FINISHED"}
    assert not sets.uv_audit(plane) and len(plane.data.uv_layers)==1
    assert bpy.ops.spp.new_material()=={"FINISHED"}


addon.register()
check()
addon.unregister()
print("PASS saved UV recovery, separate unwrap, original and shared mesh protection, fresh UVs and painting")
