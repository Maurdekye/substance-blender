"""Native Texture Paint with an rotating and tiled stencils in the dedicated workspace."""
from pathlib import Path
import sys
import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
import io_scene_spp as addon
from io_scene_spp import graph, tools, workspace, projection, stencil_view as view

addon.register()
c = bpy.context
ob = c.active_object
assert bpy.ops.spp.new_material() == {"FINISHED"}
mat = ob.active_material
mat.spp_size = "256"
c.preferences.filepaths.save_version = 0
path = str(root/'work'/'stencil_view.blend')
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

    from io_scene_spp import brush_assets
    prefs.size = 9
    prefs.color = (.93,.14,.1)

    from io_scene_spp import tip_stack, deck
    c.workspace[workspace.MARK]=True
    c.workspace[deck.MARK]=True

    def dab():
        image.pixels.foreach_set(np.zeros(len(image.pixels),dtype="f"))
        image.update()
        paint()
        return projection.rgba(image)

    base = brush_assets.create(c,"Solid",np.ones((64,64),dtype="f"))
    base.curve_distance_falloff_preset="CONSTANT"
    stripes = np.zeros((64,64),dtype="f")
    stripes[:,32:] = 1.
    b = brush_assets.create(c,"Stripe",stripes,screen=True)
    tip_stack.mount(b,base)
    cx,cy = region.width/2,region.height/2
    b.mask_stencil_dimension = (80.,60.)
    b.mask_stencil_pos = (cx,cy)
    start = view.read(b)
    assert view.enabled(b) and view.opacity(b)==45 and b.mask_overlay_alpha==0
    assert view.counts(b)==(1,1)

    def covers(dx,dy,expected):
        b.mask_stencil_pos = (cx-dx,cy-dy)
        alpha = dab()[:,:,3].max()
        assert abs(float(alpha)-expected)<.01,(dx,dy,expected,alpha,view.read(b))

    covers(40,0,1.)
    covers(-40,0,0.)
    covers(200,0,0.)
    view.toggle(b,view.X)
    assert view.repeat(b)==1 and view.dimension(b)==(80.,60.)
    for i in (-3,-2,-1,0,1,2,3):
        covers(160*i+40,0,1.)
        covers(160*i-40,0,0.)
    covers(200,120,0.)
    view.toggle(b,view.Y)
    covers(200,120,1.)
    covers(-120,-240,1.)
    covers(-200,-120,0.)
    view.toggle(b,view.X)
    covers(200,120,0.)
    covers(40,240,1.)
    b.mask_texture_slot.angle = np.pi/2
    covers(0,40,1.)
    covers(0,-40,0.)
    covers(-240,40,1.)
    covers(0,200,0.)
    view.write(b,start)
    assert view.read(b)==start and view.counts(b)==(1,1)
    test = view.change(start,"TURN",(cx+60,cy),(cx-12,cy+60),True)
    assert np.isclose(test.angle,np.pi/2)
    assert view.change(test,"MOVE",(1,1),(10,12)).center==(cx+9,cy+11)
    assert view.change(test,"SIZE",(cx+60,cy),(cx+120,cy)).half==(160.,120.)
    view.toggle(b,view.X)
    view.set_opacity(b,37)
    run("ERASE")
    e = settings.brush
    assert view.read(e)==view.read(b) and view.opacity(e)==37
    view.toggle(e,view.Y)
    view.resize(e,(90.,65.))
    run("PAINT")
    assert view.read(b)==view.read(e) and view.repeat(b)==3
    counts = len(bpy.data.textures),len(bpy.data.images)
    for i in range(10):
        if i%2:
            run("STENCIL")
        run("ERASE")
        run("PAINT")
        if i%2:
            run("STENCIL")
        assert view.read(b)==view.read(e) and b.mask_texture
    assert counts==(len(bpy.data.textures),len(bpy.data.images)),counts
    final = view.read(b)
    name = b.name
    assert bpy.ops.wm.save_as_mainfile(filepath=path,check_existing=False)=={"FINISHED"}

assert bpy.ops.wm.open_mainfile(filepath=path)=={"FINISHED"}
b = bpy.data.brushes[name]
assert view.read(b)==final and view.opacity(b)==37
assert b.mask_texture.image.packed_file and b.mask_overlay_alpha==0
view._warned = True
view.native_guides()
assert b.mask_overlay_alpha==37
b.use_secondary_overlay = False
view.sync_native(b)
assert b.mask_overlay_alpha==0
b.use_secondary_overlay = True
view.reset()
addon.unregister()
assert not view.enabled(b) and b.mask_overlay_alpha==37
print("PASS screen stencil coordinates, X/Y tiling, rotation, tool switch and save/reopen")
