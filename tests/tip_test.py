"""Paint with native brush assets and check a recorded pressure curve."""
from pathlib import Path
import sys,bpy,numpy as np
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph,projection,tips,replay
import json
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
    original=settings.brush
    op=bpy.ops.spp.brush_tip
    def dab():
        bpy.context.view_layer.update()
        assert bpy.ops.paint.image_paint(stroke=stroke)=={"FINISHED"}
        rgba=projection.rgba(canvas)
        return rgba[:,:,3].max()
    stamp=np.ones((64,128,4),np.float32)
    stamp[:,:,:3]=0
    stamp[:,:,3]=.5
    mat.spp_stamp=graph.packed("Half",stamp,color=True,alpha=True)
    assert op(mode="LUMA")=={"FINISHED"}
    black=settings.brush
    assert black!=original and not original.mask_texture
    assert black.asset_data and not black.library
    assert dab()==0.
    assert op(mode="ALPHA")=={"FINISHED"}
    half=settings.brush
    assert half!=black and half.mask_texture!=black.mask_texture
    assert .45<dab()<.55
    assert op(mode="RESTORE")=={"FINISHED"} and settings.brush==original
    assert op(mode="LOCAL",brush_name=black.name)=={"FINISHED"} and settings.brush==black
    row=mat.spp_source.add()
    row.name="Pressure"
    press={"points":[{"position":p,"time":t} for p,t in [((.125,.25),0),((.125,.5),1),((.125,.75),2)]],
           "pressure":[{"x":0.,"value":0.},{"x":2.,"value":1.}],"duplicateCount":0,"viewType":0}
    action={"_class":"DataActionPaint","enabled":True,"strokes":[press],
            "sourceColor":[{"_class":"DataSourceUniform","channelTypes":1,"color":[1,.0,.0]}],
            "sourceTransparent":[{"procedural":{"urlToSbsRes":"resource://brush/square_rectangle",
                     "tweaks":[{"identifier":"Size_xy","value":(1.,.5)}]}}],
            "brush":{"brushSize":.4,"flow":1,"stampsEmitter":{"pressureSizeEnabled":True,
                    "pressureSizeMinimum":.1,"rotation":.75,"spacing":.16}}}
    row.paint_ops=replay.recipe({"items":[action]},False)
    tip=json.loads(row.paint_ops)[0][7]
    assert tip["pressure"]==[0.,.5,1.] and tip["kind"]=="BOX"
    row.tip_settings=tips.presets(row)
    assert op(mode="SOURCE",index=0)=={"FINISHED"}
    active=settings.brush
    assert active.spacing==16 and active.use_pressure_size and not active.use_pressure_strength
    assert abs(active.mask_texture_slot.angle-.75)<1e-5
    assert active.mask_texture.image.packed_file
    assert dab()>.8
    assert op(mode="RESTORE")=={"FINISHED"} and settings.brush==original
    bpy.ops.spp.edit(action="EXIT")
    out=replay.replay(replay.Target(obj),row.paint_ops,256)
    assert out[188:195,:,3].sum()>out[62:69,:,3].sum()*2
    assert out[:,:,0][out[:,:,3]>.1].min()>.99
    # A custom bitmap paints only the right half of the footprint.
    ref=row.inputs.add()
    ref.role="Brush tip"
    ref.action_uid="a"*40+".image"
    stamp[:,64:,:]=1
    ref.image=graph.packed("Right",stamp,color=True,alpha=True)
    command=[-1,[1.,0.,0.],None,None,[[.5,.5]],1.,1.,dict(tip,angle=0,kind="BITMAP",
                                                                bitmap=ref.action_uid,pressure=[1.])]
    out=replay.replay(replay.Target(obj),[command],256,inputs=row.inputs)
    assert out[:,:126,3].sum()==0. and out[:,130:,3].sum()>100
    bpy.context.preferences.filepaths.save_version=0
    filename=str(root/"work"/"local-tips.blend")
    saved=half.name
    bpy.ops.wm.save_as_mainfile(filepath=filename,check_existing=False)
bpy.ops.wm.open_mainfile(filepath=filename)
brush=bpy.data.brushes[saved]
assert brush.mask_texture.image.packed_file and brush.asset_data
assert bpy.ops.spp.edit(action='BRUSH')=={"FINISHED"}
assert bpy.ops.spp.brush_tip(mode="LOCAL",brush_name=saved)=={"FINISHED"}
assert bpy.context.tool_settings.image_paint.brush==brush
bpy.ops.spp.edit(action="EXIT")
addon.unregister()
print("PASS native brush tips, pressure, bitmap replay, restoration and saved assets")
