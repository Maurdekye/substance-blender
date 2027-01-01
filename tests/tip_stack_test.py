"""Native Texture Paint with an independent screen stencil and brush tip."""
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

def run(key):
    assert bpy.ops.spp.tool(action=key) == {"FINISHED"}, key


def paint():
    stroke = [dict(name="stroke", mouse=(region.width/2+i, region.height/2),
                   mouse_event=(region.width/2+i, region.height/2), pressure=1., size=28, location=(0,0,0),
                   x_tilt=0, y_tilt=0, time=i/60., is_start=i==0) for i in range(0, 2, 2)]
    c.view_layer.update()
    bpy.ops.ed.undo_push(message="Begin paint test")
    assert bpy.ops.paint.image_paint(stroke=stroke) == {"FINISHED"}


with c.temp_override(area=area, region=region):
    assert shortcuts._keymaps and not bpy.ops.spp.shortcut.poll()
    c.workspace[workspace.MARK] = True
    assert not bpy.ops.spp.shortcut.poll()
    c.window_manager.spp_keys = True
    assert bpy.ops.spp.shortcut.poll()
    del c.workspace[workspace.MARK]
    assert not bpy.ops.spp.shortcut.poll()
    assert bpy.ops.spp.add(kind="PAINT") == {"FINISHED"}
    layer = graph.selected(mat)
    image = layer.paint
    flags = addon.unified.flags(settings)
    flags.use_unified_size = True
    prefs.size = 28
    flags.use_unified_color = True
    prefs.color = (.9, .2, .1)
    flags.use_unified_strength = True
    prefs.strength = 1
    run("PAINT")

    from io_scene_spp import brush_assets, palette
    prefs.size = 32
    prefs.color = (.93,.14,.1)

    from io_scene_spp import tip_stack, deck
    c.workspace[workspace.MARK]=True
    c.workspace[deck.MARK]=True

    def dab():
        image.pixels.foreach_set(np.zeros(len(image.pixels),dtype="f"))
        image.update()
        paint()
        return projection.rgba(image)

    base = brush_assets.create(c,"Half",np.full((96,96),.5,dtype="f"))
    base.curve_distance_falloff_preset = "CONSTANT"
    base.spacing = 12
    base.mask_texture_slot.angle = 1.54
    untreated = dab()
    assert abs(untreated[:,:,3].max()-.5)<.005
    mat.spp_stamp = graph.make_image("Stencil",128,.5)
    mat.spp_stamp["_spp_user_stamp"] = True
    key = str(mat.spp_stamp.session_uid)
    palette.select_brush(c,mat,"STENCIL_FILE",key)
    b = settings.brush
    assert b!=base and b.texture and b.mask_texture and b.mask_texture_slot.angle==0
    assert tip_stack.plain(b)==base and b.spacing==12 and np.isclose(b.texture_slot.angle,1.54)
    assert b[tip_stack.IMAGE]==mat.spp_stamp and b.texture.image.packed_file
    second = dab()
    assert abs(second[:,:,3].max()-.25)<.005
    assert np.allclose(second[:,:,3]*2,untreated[:,:,3],atol=.009)
    assert np.array_equal(second[second[:,:,3]>.1,:3],untreated[second[:,:,3]>.1,:3])
    image.pixels.foreach_set(np.ones(len(image.pixels),dtype="f"))
    image.update()
    run("ERASE")
    eraser = settings.brush
    assert eraser!=b and eraser.blend=="ERASE_ALPHA" and b.blend=="MIX"
    assert tip_stack.painter(eraser)==b and tip_stack.plain(eraser)==base
    paint()
    erased = projection.rgba(image)
    assert abs(erased[:,:,3].min()-.75)<.008,erased[:,:,3].min()
    assert np.array_equal(erased[second[:,:,3]==0,3],np.ones_like(erased[second[:,:,3]==0,3]))
    assert bpy.ops.spp.brush_value(key="strength",value=50)=={"FINISHED"}
    image.pixels.foreach_set(np.ones(len(image.pixels),dtype="f"))
    image.update()
    paint()
    assert abs(projection.rgba(image)[:,:,3].min()-.875)<.009
    eraser.mask_stencil_pos = (53,54)
    run("STENCIL")
    run("PAINT")
    assert settings.brush==b and not b.mask_texture and tuple(b.mask_stencil_pos)==(53,54)
    assert np.isclose(prefs.strength,.5)
    prefs.strength = 1.
    run("STENCIL")
    brush_assets.fit(c,b)
    run("STENCIL")
    assert tip_stack.screen(b) and not b.mask_texture and b.texture
    assert np.array_equal(dab(),untreated)
    run("STENCIL")
    assert tip_stack.active(c)==b
    b.mask_stencil_pos = (3,5)
    assert not np.any(dab()[:,:,3])
    b.mask_texture_slot.angle = .47
    palette.select_brush(c,mat,"BRUSH","DASH")
    assert settings.brush==b and tip_stack.tag(b)=="DASH"
    assert b.texture_slot.use_rake and b.spacing==62 and np.isclose(b.mask_texture_slot.angle,.47)
    assert tuple(b.mask_stencil_pos)==(3.,5.)
    for tab,k in (("BRUSH","DASH"),("STENCIL",key)):
        assert any(checked and action[-1]==k for _,_,action,checked,_ in palette.entries(c,{},tab))
    brush_assets.fit(c,b)
    run("STENCIL")
    palette.select_brush(c,mat,"BRUSH","SOFT")
    assert tip_stack.active(c)==b and not b.mask_texture and b.texture
    assert c.scene.spp_paint.muted_brush==b
    assert tip_stack.tag(b)=="SOFT"
    run("STENCIL")
    air = tip_stack.plain(b)
    soft = dab()
    b.spacing = 59
    b.use_pressure_size = True
    b.use_pressure_strength = True
    b.texture_slot.angle = 2.01
    prefs.strength,prefs.size = .79,55
    saved = tip_stack.save(c,"Grain")
    assert saved!=b and saved!=air and saved.spacing==59 and saved.use_pressure_size
    assert np.isclose(saved.mask_texture_slot.angle,2.01) and saved.mask_texture==air.mask_texture
    assert saved.asset_data and saved[tip_stack.CUSTOM] and not tip_stack.screen(saved)
    shelf = palette.entries(c,{},"BRUSH")
    assert any(card[0]=="Grain" and card[1]==("tip","SOFT") for card in shelf)
    assert all(card[2][-1]!=b.name for card in shelf)
    tip_stack.unmount(c)
    assert settings.brush==air and not tip_stack.active(c)
    prefs.strength,prefs.size = 1.,32
    air.mask_texture_slot.angle = 0.
    assert np.allclose(soft[:,:,3]*2,dab()[:,:,3],atol=.009)
    palette.select_brush(c,mat,"STENCIL_FILE",key)
    alpha = b.texture
    for _ in range(3):
        palette.select_brush(c,mat,"STENCIL_FILE",key)
        assert b==settings.brush and alpha==b.texture
    run("ERASE")
    palette.select_brush(c,mat,"BRUSH","DASH")
    assert tools.mode(c)=="ERASE" and tip_stack.tag(settings.brush)=="DASH"
    assert tip_stack.painter(settings.brush)==b and settings.brush==eraser
    run("PAINT")
    assert settings.brush==b and tip_stack.tag(b)=="DASH"
    b[tip_stack.KEEP] = False
    palette.select_brush(c,mat,"LOCAL",saved.name)
    assert settings.brush==saved and prefs.size==55 and np.isclose(prefs.strength,.79)
    palette.select_brush(c,mat,"STENCIL_FILE",key)
    assert tip_stack.plain(b)==saved and b.spacing==59
    name = saved.name
    screen_name = b.name
    assert bpy.ops.wm.save_as_mainfile(filepath=path,check_existing=False)=={"FINISHED"}

assert bpy.ops.wm.open_mainfile(filepath=path)=={"FINISHED"}
saved = bpy.data.brushes[name]
b = bpy.data.brushes[screen_name]
assert tip_stack.plain(b)==saved and tip_stack.screen(b)
assert b.texture.image.packed_file and b.mask_texture.image.packed_file
assert b.get(tip_stack.IMAGE)==c.active_object.active_material.spp_stamp
assert saved.use_pressure_strength and np.isclose(saved.mask_texture_slot.angle,2.01)
assert b[tip_stack.KEEP]==False and b.spacing==59
assert saved.asset_data and b.asset_data
addon.unregister()
print("PASS independent tip and stencil, fractional coverage, mute, change tip, release, save and reopen")
