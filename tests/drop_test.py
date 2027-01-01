"""Shelf destinations, paint switching, stencil positioning and safe cancellation."""
from pathlib import Path
import sys

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import drop, graph, hits, projection, targets, workspace

addon.register()
c = bpy.context
obj = c.active_object
obj.data.materials.clear()
for i in range(2):
    mat = bpy.data.materials.new("Part "+str(i))
    mat.spp_set = mat.name
    obj.data.materials.append(mat)
    graph.initialize(mat,{},(.2,.2,.2))
    mat.spp_size = "256"
a,b = obj.data.materials
for p in obj.data.polygons:
    p.material_index = 1 if p.index!=0 else 0
obj.active_material_index = 0
c.view_layer.update()
with workspace.override(c,workspace.viewport(c)):
    r = c.region
    xy = r.width//2,r.height//2
    hit = hits.surface(c,xy)
    assert hit and hit.obj==obj
    if hit.slot==0:
        obj.data.polygons[hit.face].material_index=1
        obj.data.polygons[1].material_index=0
        obj.data.update()
        c.view_layer.update()
    assert hits.surface(c,xy).slot==1
    op = bpy.ops.spp.drop
    assert bpy.ops.spp.add(kind="PAINT")=={"FINISHED"}
    assert bpy.ops.spp.add(kind="BLACK")=={"FINISHED"}
    old = c.tool_settings.image_paint.canvas
    assert old and old==a.spp_layers[0].mask
    n = len(bpy.data.images)
    assert op(tab="SURFACE",key="DENIM",row=0)=={"CANCELLED"}
    assert op(tab="SURFACE",key="DENIM",xy=xy,uid=str(a.session_uid))=={"CANCELLED"}
    assert op(tab="IMAGE",key="PEAK",slot=1)=={"CANCELLED"}
    assert op(tab="STENCIL_FILE",key="-1",xy=xy)=={"CANCELLED"}
    assert obj.active_material==a and not b.spp_layers and c.mode=="PAINT_TEXTURE"
    assert len(bpy.data.images)==n and c.tool_settings.image_paint.canvas==old

    c.window_manager.spp_finish_mode = "FILL"
    assert op(tab="SURFACE",key="JERSEY",xy=xy)=={"FINISHED"}
    assert obj.active_material==b and len(b.spp_layers)==1 and b.spp_layers[0].finish=="JERSEY"
    assert c.mode=="OBJECT" and not c.scene.spp_paint.owner
    assert bpy.ops.spp.add(kind="WHITE")=={"FINISHED"}
    mask = b.spp_layers[0].mask
    assert op(tab="SURFACE",key="WOOL",row=0)=={"FINISHED"}
    assert b.spp_layers[0].mask==mask and b.spp_layers[0].finish=="WOOL" and len(b.spp_layers)==1
    assert op(tab="BRUSH",key="ROUND",row=0,part="MASK")=={"FINISHED"}
    assert targets.current(b)[0]==mask==c.tool_settings.image_paint.canvas
    assert op(tab="STENCIL",key="PAW",xy=xy)=={"FINISHED"}
    brush = c.tool_settings.image_paint.brush
    assert np.allclose(brush.mask_stencil_pos,xy)
    assert brush.get("_spp_asset")=="STENCIL:PAW" and c.tool_settings.image_paint.canvas==mask
    assert bpy.ops.spp.texture_set(action="SELECT",slot=0)=={"FINISHED"}
    assert c.mode=="PAINT_TEXTURE" and c.tool_settings.image_paint.canvas==old
    pixels = np.ones((16,32,4),np.float32)
    pixels[:,:16,:3] = .3
    a.spp_stamp = graph.packed("Local",pixels,color=True,alpha=True)
    key = str(a.spp_stamp.session_uid)
    assert op(tab="STENCIL_FILE",key=key,xy=xy)=={"FINISHED"}
    assert c.tool_settings.image_paint.brush.get("_spp_asset")=="FILE:"+key
    assert bpy.ops.spp.texture_set(action="SELECT",slot=0)=={"FINISHED"}
    assert op(tab="IMAGE_FILE",key=key,xy=xy,width=.55,depth=.7)=={"FINISHED"}
    assert obj.active_material==b and graph.selected(b).stamp==a.spp_stamp and c.mode=="OBJECT"
    assert graph.selected(b).source=="DECAL" and np.any(projection.rgba(graph.selected(b).paint)[:,:,3])
    assert op(tab="IMAGE",key="PEAK",xy=xy,width=.5)=={"FINISHED"}
    assert graph.selected(b).stamp.get("_spp_patch")=="PEAK" and b.spp_layers[-1].mask==mask
    assert a.spp_layers[0].mask==old
    c.window_manager.spp_finish_mode = "PAINT"
    assert op(tab="SURFACE",key="WOOL",slot=0)=={"FINISHED"}
    assert c.mode=="PAINT_TEXTURE" and graph.selected(a).coverage==c.tool_settings.image_paint.canvas
    c.window_manager.spp_finish_mode = "REPLACE"
    count = len(a.spp_layers)
    # A masked drop on a row adds a new fill and leaves that row untouched.
    assert op(tab="SURFACE",key="DENIM",row=1,part="MASK",masked=True)=={"FINISHED"}
    layer = graph.selected(a)
    assert len(a.spp_layers)==count+1 and layer.finish=="DENIM" and a.spp_layers[2].mask==old
    assert a.spp_target=="MASK" and c.tool_settings.image_paint.canvas==layer.mask
    assert not projection.rgba(layer.mask)[:,:,0].any()
    assert c.window_manager.spp_finish_mode=="REPLACE"
    assert bpy.ops.spp.effect(action="PAINT")=={"FINISHED"}
    image = targets.current(a)[0]
    assert bpy.ops.spp.effect(action="LEVELS")=={"FINISHED"}
    assert op(tab="SURFACE",key="JERSEY",effect=0)=={"CANCELLED"}
    assert op(tab="BRUSH",key="SOFT",effect=52)=={"CANCELLED"}
    assert op(tab="BRUSH",key="SOFT",effect=0)=={"FINISHED"}
    assert a.spp_target=="EFFECT" and targets.current(a)[0]==image
    assert op(tab="STENCIL",key="PAW",effect=1)=={"FINISHED"}
    assert len(layer.masks)==3 and layer.mask_index==2 and targets.current(a)[0]==layer.masks[2].image
    assert bpy.ops.spp.edit(action="EXIT")=={"FINISHED"}
addon.unregister()
print("PASS validated idle drops, cross-slot material and brush, custom stencil, decal, mask and coverage")
