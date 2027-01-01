"""Re-edit paths and mask steps after .blend reload without losing manual work."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import (graph, mask_stack, mask_tools, path_curve, path_layers as paths,
                          path_surface, projection, spp_bridge, targets)

addon.register()
ctx = bpy.context
ctx.preferences.filepaths.save_version = 0
bpy.ops.mesh.primitive_plane_add()
assert bpy.ops.spp.new_material()=={"FINISHED"}
obj = ctx.active_object
mat = obj.active_material
mat.spp_size = "512"
surface = path_surface.capture(ctx)
knots = [surface.uv_point(p) for p in [(.1,.35),(.5,.5),(.85,.35)]]
assert all(knots)
# A mirrored decal must reflect its transverse gradient as well as its center.
tip = np.zeros((64,160,4),"f")
tip[:,:,0] = np.linspace(.14,.9,64)[:,None]
tip[:,:,3] = 1.
symbol = graph.packed("Asymmetric gradient",tip,color=True,alpha=True)
paired = [surface.uv_point(p) for p in ((.064,.23),(.26,.36),(.405,.22))]
proof = dict(source="DECAL",fit="STRETCH",symmetry=True,width=.078)
mirror,_ = paths.prepare(surface,paired,512,proof,False,symbol)
assert mirror[:,:,3].sum()>6000
err = np.abs(mirror-np.fliplr(mirror))[:,:,3]
assert err.max()<.001,err.max()
ink = mirror[:,:,3]>.9
assert np.max(np.abs(mirror[ink]-np.fliplr(mirror)[ink]))<.001
# Prevent a partially matched mirror from landing on the wrong surface.
shifted = obj.location.copy()
obj.location.x += .47
obj.scale = (-.9,1.4,.7)
ctx.view_layer.update()
scaled = path_surface.capture(ctx)
mirror,_ = paths.prepare(scaled,paired,256,proof,False,symbol)
assert np.max(np.abs(mirror[:,:,3]-np.fliplr(mirror)[:,:,3]))<.001
obj.location = shifted
obj.scale = (1.,1.,1.)
ctx.view_layer.update()
opts = ctx.window_manager.spp_path
opts.width = .098
opts.color = (.7,.32,.1)
opts.source = "STITCH"
saved = paths.values(opts)
count = len(mat.spp_layers)
assert not paths.commit(ctx,surface,knots,saved)
assert len(mat.spp_layers)==count+1
layer = graph.selected(mat)
assert paths.unchanged(layer,False)
a = projection.rgba(layer.coverage)
assert np.count_nonzero(a[:,:,0]>.5)>3000
assert np.array_equal(a[:,:,0],spp_bridge.mask_values(layer))
layer.use_rough = True
layer.rough = .14
layer.use_metal = True
layer.metal = .53
layer.opacity = .42
layer.name = "Contrast seam"
layer.color = (.04,.47,.78)
graph.build(mat)
with TemporaryDirectory(dir=root/"work") as td:
    file = str(Path(td)/"trim.blend")
    def reload():
        global mat,surface,obj,layer
        assert bpy.ops.wm.save_as_mainfile(filepath=file)=={"FINISHED"}
        assert bpy.ops.wm.open_mainfile(filepath=file)=={"FINISHED"}
        obj = ctx.active_object
        mat = obj.active_material
        layer = graph.selected(mat)
        surface = path_surface.capture(ctx)
    reload()
    assert paths.unchanged(layer,False)
    points,data,source = paths.load_path(mat,surface)
    assert not source and points==knots and data["source"]=="STITCH"
    assert np.allclose(data["color"],(.04,.47,.78))
    points[1] = surface.uv_point((.5,.74))
    data["source"] = "DOUBLE"
    assert not paths.commit(ctx,surface,points,data,edit=True)
    assert graph.selected(mat).name=="Contrast seam" and len(mat.spp_layers)==count+1
    assert np.allclose([layer.opacity,layer.rough,layer.metal],(.42,.14,.53))
    assert np.allclose(layer.color[:],(.04,.47,.78))
    assert not np.array_equal(a,projection.rgba(layer.coverage))
    # Directly painted strokes belong to the artist.
    layer.coverage.pixels[:4] = [1.,1.,1.,1.]
    layer.coverage.update()
    manual = layer.coverage
    assert not paths.unchanged(layer,False)
    assert paths.commit(ctx,surface,knots,saved,edit=True)
    assert len(mat.spp_layers)==count+2 and mat.spp_layers[1].coverage==manual
    assert manual.pixels[0]==1.
    layer = graph.selected(mat)
    layer.mask = graph.make_image("Black",512,0)
    targets.select(ctx,mat,mat.spp_index,"MASK")
    dark = mask_tools.coverage(layer)
    assert not dark.max()
    line = dict(saved,source="SOLID",width=.08)
    assert not paths.commit(ctx,surface,knots,line)
    step = mask_stack.active(layer)
    assert step.use_alpha and paths.unchanged(step,True)
    assert paths.selected(mat)==step and mat.spp_target=="EFFECT"
    assert paths.on_mask(mat)
    a = mask_tools.coverage(layer)
    assert a[256,256]>.99 and a[10,10]==0.
    assert not paths.commit(ctx,surface,knots,dict(line,reveal=False,width=.032))
    assert len(layer.masks)==2
    b = mask_tools.coverage(layer)
    assert b[256,256]<.01 and 0<b.sum()<a.sum()
    reload()
    step = mask_stack.active(layer)
    assert paths.unchanged(step,True)
    assert np.max(abs(mask_tools.coverage(layer)-b))<.005
    points,data,source = paths.load_path(mat,surface)
    assert not data["reveal"] and not source
    assert not paths.commit(ctx,surface,points,dict(data,width=.055),edit=True)
    assert len(layer.masks)==2 and mask_tools.coverage(layer).sum()<b.sum()
    assert not paths.commit(ctx,surface,knots,dict(saved,source="TEXT",text="NORTH",fit="STRETCH"))
    assert len(layer.masks)==3
    targets.select(ctx,mat,mat.spp_index,"CONTENT")
    from io_scene_spp import letters
    graphic = letters.decal("86","CENTER",1.2,256,(.9,.12,.05))
    graphic.use_fake_user = False
    assert not paths.commit(ctx,surface,knots,dict(saved,source="DECAL",fit="COUNT",repeat=3),graphic)
    layer = graph.selected(mat)
    assert layer.path_input==graphic and layer.paint and not layer.coverage
    name = graphic.name
    reload()
    assert paths.unchanged(layer,False)
    points,data,source = paths.load_path(mat,surface)
    assert source.name==name
    layer.coverage = layer.paint
    assert not paths.unchanged(layer,False)
    layer.coverage = None
    assert paths.unchanged(layer,False)
    rgba = projection.rgba(layer.paint)
    assert np.count_nonzero(rgba[:,:,3]>.5)>300
    assert np.allclose(rgba[rgba[:,:,3]>.99,:3],(.9,.12,.05),atol=.009)
    # Repeated shapes, dabs, text, default fallbacks, and invalid paths.
    for kind in paths.LABELS:
        info = dict(saved,source=kind,stroke="DABS",spacing=1.1)
        pixels,_ = paths.prepare(surface,knots,256,info,False,source)
        assert np.count_nonzero(pixels[:,:,-1 if kind=="DECAL" else 0]>.2)>25,kind
    for points,config in [([knots[1]]*2,saved),(knots,dict(saved,width=-.2)),
            (knots,dict(saved,source="TEXT",text="")), (knots,dict(saved,opacity=0.))]:
        try:
            paths.commit(ctx,surface,points,config,edit=True)
        except ValueError:
            pass
        else:
            raise AssertionError("Expected validation failure")
        assert paths.unchanged(layer,False)
    uv = obj.data.uv_layers.active.uv
    uv[0].vector.x += .01
    obj.data.update()
    ctx.view_layer.update()
    try:
        path_curve.read(path_surface.capture(ctx),layer.path_recipe)
    except ValueError as exc:
        assert "UV" in str(exc)
    else:
        raise AssertionError("Edited a path on a new UV layout")
addon.unregister()
print("PASS path layers, channels, mask steps, all sources, manual edits and .blend reload")
