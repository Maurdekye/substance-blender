"""Rebuild a saved-vector stack after repeated growth of its layer collection."""
from pathlib import Path
import sys

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph

addon.register()
for shader in (False,True):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.mesh.primitive_plane_add()
    assert bpy.ops.spp.new_material()=={"FINISHED"}
    mat = bpy.context.active_object.active_material
    mat.spp_rebuild_size = "256"
    mat.spp_ready = False
    mat.spp_layers.clear()
    mat.spp_source.clear()
    if shader:
        mat["spp_shader_defaults"] = True
    elif "spp_shader_defaults" in mat:
        del mat["spp_shader_defaults"]
    for index in range(6):
        overlay = mat.spp_layers.add()
        overlay.name = "Overlay "+str(index)
        overlay["sentinel"] = index
    start = len(mat.spp_layers)
    image = graph.packed("Badge",np.ones((32,32,4),np.float32),color=True,alpha=True)
    for index in range(52):
        row = mat.spp_source.add()
        row.name = "Source "+str(index)
        row.enabled = True
        row.opacity = 1.
        row.fill = True
        row["color"] = (.22,.11,.09)
        if index==49:
            row["saved_kind"] = "vector"
            ref = row.inputs.add()
            ref.role = "Color"
            ref.image = image
            ref.projection = 0
    mat.spp_ready = True
    assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
    assert len(mat.spp_layers)==start+53
    group = mat.spp_layers[start]
    assert group.folder and group.source=="REBUILD" and group["resolution"]==256
    assert mat.spp_layers[start+50].fill_image==image
    if shader:
        assert group.get("shader_backdrop") and not group.get("vector_backdrop")
    else:
        assert group.get("vector_backdrop")
    for index in range(start):
        assert mat.spp_layers[index]["sentinel"]==index
    assert not any(l.get("vector_backdrop") for l in mat.spp_layers[start+1:])
addon.unregister()
print("PASS safe rebuilt folder and late vector input across 52 new rows")
