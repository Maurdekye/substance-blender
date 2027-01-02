"""A pinned material paints real multichannel strokes after saving and reopening."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph, projection, material_sample as sample, material_ink as ink, ink_panel

addon.register()
ctx = bpy.context
obj = ctx.object
mat = bpy.data.materials.new("Canvas")
obj.data.materials.clear()
obj.data.materials.append(mat)
graph.initialize(mat,{},(.1,.1,.1))
mat.spp_size = "256"


def dab():
    im = ctx.tool_settings.image_paint.canvas
    assert im and im==graph.selected(active()).coverage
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



def active():
    return ctx.active_object.active_material


def press(action,**kw):
    assert bpy.ops.spp.material_ink(action=action,**kw)=={"FINISHED"}


assert bpy.ops.spp.add(kind="PAINT")=={"FINISHED"}
press("SET",key="color",color=(.45,.08,.23))
assert np.allclose(ink.current(ctx,mat)[0]["color"],(.45,.08,.23))
assert len(mat.spp_layers)==1
press("TOGGLE",key="rough")
assert len(mat.spp_layers)==2 and sample.defaults(mat)=={"color","rough"}
assert np.allclose(graph.selected(mat).color,(.45,.08,.23))
press("SET",key="rough",value=.24)
press("SET",key="height",value=-.34)
press("SET",key="normal",normal=(.4,.6,.93))
press("SET",key="glow",color=(.1,.01,.03))
press("SET",key="metal",value=.7)
assert len(mat.spp_layers)==2
light = dict(color=(.45,.08,.23),rough=.24,height=-.34,normal=(.4,.6,.93),
             glow=(.1,.01,.03),metal=.7)
press("PIN")
press("PIN")
bank = ink.pins(ctx.scene)
assert len(bank)==1 and set(bank[0])==set(light)
for key,v in light.items():
    assert np.allclose(bank[0][key],v)
ball = ink_panel.swatch(ink_panel.payload(bank[0]))
assert ball.shape==(80,80,4) and np.isfinite(ball).all()
assert np.abs(ball-ink_panel.swatch(ink_panel.payload({"rough":.9}))).mean()>.02
first = dab()
assert first[:,:,0].max()>.9 and first[:,:,0].min()==0.
press("SET",key="rough",value=.93)
assert len(mat.spp_layers)==3
assert np.isclose(mat.spp_layers[1].rough,.24) and np.isclose(mat.spp_layers[0].rough,.93)
assert np.array_equal(first,projection.rgba(mat.spp_layers[1].coverage))
assert not projection.rgba(mat.spp_layers[0].coverage)[:,:,0].any()
press("ALL")
assert len(sample.defaults(mat))==8
press("PIN")
press("SOLO",key="height")
assert sample.defaults(mat)=={"height"}
press("TOGGLE",key="rough")
assert np.isclose(graph.selected(mat).rough,.93)
press("SOLO",key="height")
press("PIN")
press("COLOR")
assert sample.defaults(mat)=={"color"}
press("PIN",index=2)
assert len(ink.pins(ctx.scene))==3 and list(ink.pins(ctx.scene)[2])==["color"]
press("REMOVE",index=2)
assert len(ink.pins(ctx.scene))==2
assert bpy.ops.spp.add(kind="BLACK")=={"FINISHED"}
assert not bpy.ops.spp.material_ink.poll()
assert ctx.tool_settings.image_paint.canvas==graph.selected(mat).mask
bpy.ops.spp.edit(action="EXIT")
with TemporaryDirectory(dir=root/"work") as temp:
    blend = str(Path(temp)/"Pinned.blend")
    assert bpy.ops.wm.save_as_mainfile(filepath=blend)=={"FINISHED"}
    bpy.ops.wm.open_mainfile(filepath=blend)
    mat = active()
    assert len(ink.pins(ctx.scene))==2 and ink.pins(ctx.scene)[0]==bank[0]
    assert np.allclose(projection.rgba(mat.spp_layers[1].coverage),first,atol=.0041)
    assert bpy.ops.spp.add(kind="PAINT")=={"FINISHED"}
    press("USE",index=0)
    assert sample.defaults(mat)==set(light)
    assert all(np.allclose(getattr(graph.selected(mat),k),v) for k,v in light.items())
    assert dab()[:,:,0].max()>.9
    press("USE",index=1)
    assert len(sample.defaults(mat))==8
    bpy.ops.spp.edit(action="EXIT")
for raw in ["bad","[null]",'{"color":0}', '[{"rough":NaN}]','[{"color":[1,0]}]',
            '[{"normal":[0,0,-1]}]','[{"rough":true}]','[{"rough":"0"}]',
            '[{"height":1e200}]',"["*8000]:
    ctx.scene[ink.PINS] = raw
    assert ink.pins(ctx.scene)==[]
for i in range(ink.LIMIT):
    ink.pin(ctx.scene,{"rough":i/10.})
try:
    ink.pin(ctx.scene,{"color":(.8,.7,.6)})
except ValueError:
    assert len(ink.pins(ctx.scene))==ink.LIMIT
else:
    raise AssertionError("Unexpected replacement of pinned material")
addon.unregister()
print("PASS toggles, eight channels, scene material pins, brush changes, rendered chip, paint and save/reopen")
