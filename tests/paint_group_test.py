"""Replay mask paint groups once and keep their blend when unpacking."""
import json
from pathlib import Path
import sys

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import effects, graph, mask_history, mask_tools, patterns, replay


def group(*items,opacity=1.,mode=25,enabled=True):
    return dict(_class="DataActionGroup",enabled=enabled,
                perChannelBlending=[dict(blendingMode=mode,opacity=opacity)],
                subStack=dict(items=list(items)))


def face(value):
    point = dict(position=(.63,.25),granularity=1,color=(value,)*3,viewType=0,duplicateCount=0)
    return dict(_class="DataActionDecal",hits=[point])


def ink(erase=False):
    return dict(_class="DataActionEraser" if erase else "DataActionPaint",
                brush=dict(brushSize=.9,flow=1.),
                sourceColor=[dict(_class="DataSourceUniform",channelTypes=0,color=(1.,)*3)],
                strokes=[dict(duplicateCount=0,viewType=0,points=[dict(position=(.5,.5))])])


def compare(result,expected):
    e = np.abs(result-expected)
    assert np.isfinite(e).all() and e.max()<.01,(e.mean(),e.max())


addon.register()
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_plane_add()
obj = bpy.context.active_object
mat = bpy.data.materials.new("Masked trim")
obj.data.materials.append(mat)
graph.initialize(mat,{},(.2,.2,.2))
row = mat.spp_source.add()
row.name = "Painted group"
row.masked = row.mask_enabled = True
row.initial = False
target = replay.Target(obj)
fill = dict(_class="DataActionFill",sources=[dict(_class="DataSourceUniform",color=(.8,)*3)])
stack = dict(items=[fill,group(face(0.),enabled=False),
                    group(face(1.),face(.5),mode=29,opacity=.5)])
effects.record_mask(row,stack)
plan = json.loads(row.mask_plan)
assert plan[-1]==["stroke",2,.5,29] and len(plan)==2
# One blend at half opacity for the completed group, including both actions.
assert len(mask_history.instructions(row,True)[0])==2
covered = replay.replay(target,[[1,[1,1,1],None,None,[[.63,.25]],0,1]],256,False)[:,:,0]>.5
assert .4<covered.mean()<.6
expected = np.where(covered,.6,.8)
rgba = effects.render_mask(row,target,256,[])
compare(rgba[:,:,0],expected)
layer = graph.add_layer(mat,"Mask",mask=graph.packed("Base",rgba))
layer.original_index = 0
assert mask_history.unpack(obj,layer,individual=True)==2
assert layer.masks[1].blend=="MULTIPLY" and layer.masks[1].use_alpha
assert layer.masks[1].opacity==.5
compare(mask_tools.coverage(layer),expected)
layer.masks[1].visible = False
compare(mask_tools.coverage(layer),.8)
# Erasing a paint effect reveals the lower fill, including the center of the dab.
effects.record_mask(row,dict(items=[fill,group(ink(),ink(True),opacity=.8)]))
result = effects.render_mask(row,target,256,[])[:,:,0]
assert abs(result[128,128]-.8)<.005 and abs(result[10,10]-.8)<.005
effects.record_mask(row,dict(items=[fill,group(ink(),ink(True))]))
combined = effects.render_mask(row,target,256,[])[:,:,0]
steps,labels = mask_history.instructions(row,True)
assert steps[-1][0]=="erase" and steps[-1][1] in labels
separate = effects.render_mask(row,target,256,[],instructions=steps)[:,:,0]
compare(combined,separate)
assert abs(separate[128,128]-.8)<.005
# Separate adjacent groups must never share an opacity.
effects.record_mask(row,dict(items=[group(face(1.),opacity=.5),group(face(.25),opacity=.5)]))
assert len(json.loads(row.mask_plan))==2
compare(effects.render_mask(row,target,256,[])[:,:,0],np.where(covered,.375,0.))
addon.unregister()
print("PASS paint groups, mask opacity, disabled actions, eraser, unpack and UV coverage")
