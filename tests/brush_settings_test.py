"""Direct brush controls, precision, pressure, native ownership and preview bounds."""
from pathlib import Path
import sys
import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
import io_scene_spp as addon
from io_scene_spp import graph, tools, shortcuts, workspace, projection, studio

addon.register()
c = bpy.context
ob = c.active_object
assert bpy.ops.spp.new_material() == {"FINISHED"}
mat = ob.active_material
mat.spp_size = "256"
c.preferences.filepaths.save_version = 0
path = str(root/'work'/'simultaneous.blend')
area = next(a for a in c.screen.areas if a.type == "VIEW_3D")
region = next(r for r in area.regions if r.type == "WINDOW")
settings = c.tool_settings.image_paint
prefs = settings.unified_paint_settings


from io_scene_spp import (brush_panel as panel, brush_pad as pad, brush_settings as fx, deck,
                          drawkit, gestures, palette, shapes, tip_stack)

def set_field(key,value):
    assert bpy.ops.spp.brush_value(key=key,value=value)=={"FINISHED"}


def layout(b):
    for w,h in ((329,490),(350,397),(330,398),(397,465),(476,489),(1300,678)):
        for pos in (None,(-999,2345),(8888,-1234)):
            bounds = panel.box(w,h,pos)
            if not bounds:
                assert w<330 or h<398
                continue
            for tab,_ in panel.TABS:
                panel.state(c)["brush_tab"] = tab
                p = drawkit.Page(w,h,1.)
                panel.render(p,c,b,bounds)
                l,t,width,height = bounds[:4]
                assert 0<=l and 0<=t and l+width<=w and t+height<=h
                for hit in p.hits:
                    x,y,r,s = hit.box
                    assert 0<r and 0<s and x>=l and x+r<=l+width+.1,(tab,hit)
                    assert y>=t and y+s<=t+height+.1,(tab,hit,bounds)


with c.temp_override(area=area,region=region):
    c.workspace[workspace.MARK] = True
    c.workspace[deck.MARK] = True
    assert bpy.ops.spp.add(kind="PAINT")=={"FINISHED"}
    settings = c.tool_settings.image_paint
    prefs = settings.unified_paint_settings
    flags = addon.unified.flags(settings)
    flags.use_unified_size = flags.use_unified_strength = True
    flags.use_unified_color = True
    prefs.color = (.44,.13,.8)
    assert panel.eligible(c)
    old = settings.brush
    original = gestures.curve_state(old)
    total = len(bpy.data.brushes)
    session = fx.Change(c,"hardness")
    session.set(c,.55)
    assert settings.brush!=old and settings.brush.get("spp_local_tip")
    session.cancel(c)
    assert settings.brush==old and len(bpy.data.brushes)==total
    assert original==gestures.curve_state(old)
    set_field("size",40.)
    set_field("strength",65)
    assert settings.brush==old and prefs.size==40 and np.isclose(prefs.strength,.65)
    b = old
    layout(b)
    variants = set()
    for key in shapes.TIPS:
        palette.select_brush(c,mat,"BRUSH",key)
        b = settings.brush
        sketch = panel.sample(c,b,())
        a = pad.texture(sketch)
        assert a.shape==(80,280,4) and 0<=a.min() and a.max()<=1
        assert a[:,:,3].any() and np.isfinite(a).all()
        variants.add(a.tobytes())
        t = pad.texture(panel.sample(c,b,((.2,.5),(.8,.5))))
        assert not np.array_equal(a,t) and np.array_equal(t,pad.texture(panel.sample(c,b,((.2,.5),(.8,.5)))))
    assert len(variants)==len(shapes.TIPS)
    for key,prop in fx.PRESSURE.items():
        before = getattr(b,prop)
        fx.toggle(c,key)
        assert getattr(b,prop)!=before
    for key,x in (("spacing",27),("angle",-34),("hardness",81),("jitter",42),("random_angle",33),
                  ("radius",74),("lag",86)):
        set_field(key,x)
        f = fx.FIELDS[key]
        current = fx.value(c,key,b)
        assert np.isclose(current,x/f.scale)
        edit = fx.Change(c,key)
        edit.set(c,f.low+.001)
        edit.cancel(c)
        assert np.isclose(fx.value(c,key,b),current)
    for key in ("follow","lazy","accumulate"):
        fx.toggle(c,key)
    layout(b)
    chosen = b
    palette.select_brush(c,mat,"STENCIL","PAW")
    b = settings.brush
    assert tip_stack.plain(b)==chosen
    set_field("width",288)
    assert np.allclose(b.mask_stencil_dimension,(144.,144.))
    set_field("rotation",96)
    set_field("overlay",28)
    assert fx.value(c,"overlay",b)==28 and b.mask_overlay_alpha==0
    assert np.isclose(b.mask_texture_slot.angle,np.deg2rad(96))
    fx.toggle(c,"show")
    assert not b.use_secondary_overlay and b.mask_texture
    fx.toggle(c,"show")
    set_field("angle",72)
    assert np.isclose(b.texture_slot.angle,np.deg2rad(72))
    assert np.isclose(chosen.mask_texture_slot.angle,b.texture_slot.angle)
    assert np.isclose(b.mask_texture_slot.angle,np.deg2rad(96))
    layout(b)
    assert bpy.ops.spp.brush_save(name="Working") == {"FINISHED"}
    assert settings.brush==b and tip_stack.plain(b).name=="Painter • Working"
    assert not projection.rgba(settings.canvas).any()
    assert bpy.ops.spp.add(kind="BLACK")=={"FINISHED"}
    layout(settings.brush)
    assert projection.rgba(settings.canvas)[:,:,0].max()==0.
addon.unregister()
print("PASS brush settings, local ownership, curve cancel, pressure, native controls and live sketch")
