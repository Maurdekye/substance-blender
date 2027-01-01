"""Check the optional Quick Mask with real texture-paint strokes and saved settings."""
from pathlib import Path
import sys,bpy,numpy as np
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph,projection
addon.register()
obj=bpy.context.object
mat=bpy.data.materials.new("Canvas")
obj.data.materials.clear()
obj.data.materials.append(mat)
graph.initialize(mat,{},(.1,.1,.1))
mat.spp_size="256"
bpy.ops.spp.edit(action='PAINT')
bpy.ops.spp.edit(action='MASK_BLACK')
bpy.ops.spp.edit(action='BRUSH')
canvas=mat.spp_layers[0].paint
area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D')
region=next(r for r in area.regions if r.type=='WINDOW')
with bpy.context.temp_override(area=area,region=region):
    print('mode',bpy.context.mode,area.type,region.width,region.height,bpy.ops.paint.image_paint.poll(),flush=True)
    bpy.ops.ed.undo_push(message='Begin tests')
    bpy.context.view_layer.update()
    prefs=bpy.context.tool_settings.image_paint.unified_paint_settings
    prefs.use_unified_color=True
    prefs.color=(1,0,0)
    brush=bpy.context.tool_settings.image_paint.brush
    brush.color=(1,0,0)
    stroke=[dict(name='test',mouse=(region.width/2+i,region.height/2),
                 mouse_event=(region.width/2+i,region.height/2),
                 pressure=1.0,size=24,location=(0,0,0),x_tilt=0,y_tilt=0,
                 time=i/60.0,is_start=i==0) for i in range(0,40,2)]

    settings=bpy.context.tool_settings.image_paint
    layer=mat.spp_layers[0]
    previous=graph.make_image("User stencil",256,1)
    settings.stencil_image=previous
    settings.invert_stencil=False
    settings.use_stencil_layer=False
    clip=bpy.ops.spp.clip_strokes
    def paint():
        bpy.context.view_layer.update()
        assert bpy.ops.paint.image_paint(stroke=stroke)=={"FINISHED"}
        return projection.rgba(canvas)[:,:,3]
    from io_scene_spp import exporter, mask_tools
    quick=bpy.ops.spp.quick_mask
    assert quick(action="EDIT")=={"FINISHED"}
    assert settings.canvas==mat.spp_quick_mask and mat.spp_edit_quick
    assert max(prefs.color)<.01 and not settings.use_stencil_layer
    nodes=mat.node_tree.nodes
    assert nodes["SPP Output"].inputs[0].links[0].from_node==nodes["SPP quick overlay"]
    assert all("SPP quick" not in link.from_node.name for link in nodes["SPP result color"].inputs[0].links)
    paint()
    px=projection.rgba(mat.spp_quick_mask)[:,:,0]
    assert px.min()<.1 and px.max()>.9
    assert quick(action="INVERT")=={"FINISHED"}
    assert np.allclose(projection.rgba(settings.canvas)[:,:,0],1-px,atol=.005)
    assert quick(action="EDIT")=={"FINISHED"}
    assert settings.canvas==canvas and not mat.spp_edit_quick and bpy.context.scene.spp_clip.quick
    assert settings.use_stencil_layer and np.allclose(prefs.color,(1,0,0))
    assert quick(action="CLEAR")=={"FINISHED"}
    assert not settings.use_stencil_layer and settings.stencil_image==previous
    assert not mat.spp_quick_mask and not any(n.name.startswith("SPP quick") for n in nodes)
    assert quick(action="FROM_LAYER")=={"FINISHED"}
    assert settings.canvas==canvas and settings.use_stencil_layer
    assert paint().max()==0
    assert quick(action="INVERT")=={"FINISHED"}
    assert paint().max()>.9
    assert quick(action="EDIT")=={"FINISHED"}
    saved=root/"work"/"quick.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(saved),check_existing=False)
bpy.ops.wm.open_mainfile(filepath=str(saved))
mat=bpy.context.active_object.active_material
layer=graph.selected(mat)
settings=bpy.context.tool_settings.image_paint
assert mat.spp_edit_quick and settings.canvas==mat.spp_quick_mask and mat.spp_quick_mask.packed_file
assert bpy.ops.spp.quick_mask(action="TO_LAYER")=={"FINISHED"}
assert bpy.context.mode=="OBJECT" and layer.mask and len(layer.masks)==1
assert not mat.spp_quick_mask and not mat.spp_edit_quick
assert projection.rgba(layer.masks[0].image)[:,:,0].min()>.9
assert not settings.use_stencil_layer and settings.stencil_image.name=="User stencil"
assert mask_tools.coverage(layer).max()==0
with exporter.baker(bpy.context,mat,256) as read:
    px=read("color")
    assert np.allclose(px,1.055*.1**(1/2.4)-.055,atol=.003)
addon.unregister()
print("PASS quick mask paint, invert, stroke blocking, clear and restore, reopen, transfer and export")
