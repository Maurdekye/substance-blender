"""Real Texture Paint dabs on color, mask and multi-channel coverage targets."""
from pathlib import Path
import sys

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph, projection, material_sample as sample, unified

addon.register()
ctx = bpy.context
obj = ctx.object
mat = bpy.data.materials.new("Canvas")
obj.data.materials.clear()
obj.data.materials.append(mat)
graph.initialize(mat,{},(.1,.1,.1))
mat.spp_size = "256"

settings = ctx.tool_settings.image_paint
assert sample.defaults(mat)=={"color"}
assert sample.point((0.,1.))==(0.,1.)
for bad in [(0,1.1),(-.1,0),(float("nan"),.5)]:
    try:
        sample.point(bad)
    except ValueError:
        continue
    raise AssertionError(bad)
for value in [{},{"bad":.1},{"height":-2.},{"rough":-.1},{"color":(.2,.4,float("inf"))}]:
    try:
        sample.layer_for(mat,value)
    except ValueError:
        continue
    raise AssertionError(value)
assert not mat.spp_layers
assert sample.normalize("normal",(.1,.6,2.))==(.1,.6,1.)
assert abs(sample.normalize("height",(-.4,)*3)+.4)<1e-6
assert abs(sample.normalize("rough",(.5,.4,.3))-.41404)<1e-5


def dab():
    im = settings.canvas
    area = next(a for a in ctx.screen.areas if a.type=="VIEW_3D")
    r = next(r for r in area.regions if r.type=="WINDOW")
    with ctx.temp_override(area=area,region=r):
        bpy.ops.ed.undo_push(message="Begin tests")
        ctx.view_layer.update()
        stroke = [dict(name="test",mouse=(r.width/2+i,r.height/2),
                       mouse_event=(r.width/2+i,r.height/2),pressure=1.,size=24,
                       location=(0,0,0),x_tilt=0.,y_tilt=0.,time=i/60.,is_start=i==0)
                  for i in range(0,40,2)]
        assert bpy.ops.paint.image_paint(stroke=stroke)=={"FINISHED"}
    return projection.rgba(im)


assert bpy.ops.spp.add(kind="PAINT")=={"FINISHED"}
paint = graph.selected(mat).paint
sample.apply(ctx,mat,{"color":(.25,.1,.05)})
assert len(mat.spp_layers)==1 and settings.canvas==paint
rgb = dab()
assert np.allclose(rgb.max((0,1)),(.5371,.3492,.2478,1.),atol=.004)
assert bpy.ops.spp.add(kind="BLACK")=={"FINISHED"}
mask = graph.selected(mat).mask
sample.apply(ctx,mat,{"MASK":.25})
assert len(mat.spp_layers)==1 and settings.canvas==mask
gray = dab()
assert np.allclose(gray.max((0,1)),(.25,.25,.25,1.),atol=.004)
bpy.ops.spp.edit(action="EXIT")
mat.spp_target = "CONTENT"
values = dict(color=(.25,.1,.05),height=-.2,rough=.23,metal=.81,
              normal=(.6,.4,.97),glow=(.01,.02,.03),ao=.8,alpha=.7)
sample.apply(ctx,mat,values)
layer = graph.selected(mat)
assert len(mat.spp_layers)==2 and settings.canvas==layer.coverage and not layer.mask
assert sample.defaults(mat)==set(sample.KEYS)
assert layer.blend_height==layer.blend_normal=="MIX"
for key,value in values.items():
    assert np.allclose(getattr(layer,key),value)
assert np.allclose(unified.owner(settings,"color").color,1.)
coverage = settings.canvas
ink = dab()
assert ink[:,:,0].max()>.9 and ink[:,:,0].min()==0.
sample.apply(ctx,mat,{"metal":.9,"rough":.12})
assert settings.canvas!=coverage and not projection.rgba(settings.canvas)[:,:,0].any()
assert np.allclose(ink,projection.rgba(coverage))
assert np.allclose(gray,projection.rgba(mask))
assert np.allclose(rgb,projection.rgba(paint))
assert sample.defaults(mat)=={"metal","rough"}
blank = settings.canvas
sample.apply(ctx,mat,{"metal":.52,"rough":.43})
assert settings.canvas==blank and abs(graph.selected(mat).metal-.52)<.00001
dab()
sample.apply(ctx,mat,{"metal":.52,"rough":.43})
assert settings.canvas==blank and len(mat.spp_layers)==3
# Repacking outside the add-on can clear is_dirty without clearing an old empty flag.
blank.pack()
assert not blank.is_dirty
sample.apply(ctx,mat,{"metal":.72,"rough":.33})
assert settings.canvas!=blank and len(mat.spp_layers)==4
bpy.ops.spp.edit(action="EXIT")
addon.unregister()
print("PASS Color, mask and eight-channel material samples painted with native dabs")
