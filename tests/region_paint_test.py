"""Polygon Fill compositing, mask targets, stencils, brush coverage and packing."""
from pathlib import Path
from types import SimpleNamespace
import sys

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph, modes, region_paint as paint, projection, targets, stencils, quick, ui

c = bpy.context
opts = SimpleNamespace(antialias=True,blend="MIX",value=1.,opacity=1.)
full = np.float32([[[0,0],[1,0],[1,1]],[[1,1],[0,1],[0,0]]])
left = full*(.5,1.)
right = left+(.5,0.)
read = projection.rgba


def check_mix():
    import colorsys
    a = np.float32([.3,.25,.6])
    b = np.float32([.5,.35,.75])
    ha,sa,va = colorsys.rgb_to_hsv(*a)
    hb,sb,vb = colorsys.rgb_to_hsv(*b)
    for mode,hsv in (("HUE",(hb,sa,va)),("COLOR",(hb,sb,va)),("VALUE",(ha,sa,vb)),("SATURATION",(ha,sb,va))):
        assert np.allclose(paint.tint(mode,a[None,:],b),colorsys.hsv_to_rgb(*hsv))
    for mode,*_ in graph.MODES+modes.EXTRA:
        pix = np.float32([[(*a,.25),(0.,0.,0.,0.),(*a,1.)]])
        assert paint.composite(pix,np.array([[0.,.5,1.]]),b,.5,mode,True,False)
        assert np.isfinite(pix).all() and np.allclose(pix[0,0],(*a,.25))
        assert np.allclose(pix[0,1],(*b,.25))
    pix = np.float32([[(0.,0.,1.,.5)]])
    paint.composite(pix,np.ones((1,1)),(1.,0.,0.),.5,"MIX",True,False)
    assert np.allclose(pix,(2/3,0.,1/3,.75))


def check():
    check_mix()
    bpy.ops.mesh.primitive_plane_add()
    obj = c.active_object
    assert bpy.ops.spp.new_material()=={"FINISHED"}
    mat = obj.active_material
    mat.spp_size = "256"
    while mat.spp_layers:
        mat.spp_layers.remove(0)
    paint.brush(c).color = (.25,.5,.75)
    assert paint.resolve(c,mat).label=="New paint layer"
    im = paint.apply(c,mat,left,opts)
    l = graph.selected(mat)
    assert l.paint==im and im.packed_file
    assert np.allclose(read(im)[:,:128],(.25,.5,.75,1.),atol=.003)
    assert not read(im)[:,128:].any()
    opts.opacity = .25
    im = paint.apply(c,mat,left,opts,True)
    assert np.allclose(read(im)[:,:128,3],.75,atol=.003)
    opts.opacity = 1.
    l = graph.add_layer(mat,"Cotton")
    l.use_rough = True
    assert paint.resolve(c,mat).label=="New mask"
    im = paint.apply(c,mat,left,opts,True)
    assert im==l.mask and im["spp_white_mask"] and mat.spp_target=="MASK"
    assert not read(im)[:,:128,0].any() and read(im)[:,128:,0].all()
    assert l.paint is None and l.use_rough
    ui.start_paint(c,mat,True)
    value = np.zeros((128,128),np.float32)
    value[:64] = 1
    stencils.activate(c,value)
    before = len(bpy.data.images)
    for reverse in (False,True,False):
        im = paint.apply(c,mat,full,opts,reverse)
        assert c.tool_settings.image_paint.canvas==l.mask==im
        assert mat.node_tree.nodes["SPP 0 mask"].image==im
    assert len(bpy.data.images)<=before+1
    assert not read(im)[128:,:128,0].any() and read(im)[:128,:,0].all()
    stencils.clear(c.scene)
    step = l.masks.add()
    step.image = graph.make_image("Mask step",256,0)
    targets.select(c,mat,0,"EFFECT",True,item=0)
    effect = paint.apply(c,mat,right,opts)
    assert step.image==effect and l.mask==im
    step.live = True
    try:
        paint.apply(c,mat,right,opts)
        assert False
    except ValueError as exc:
        assert "paint effect" in str(exc)
    step.live = False
    l.coverage = graph.make_image("Shared",256,0)
    targets.select(c,mat,0,"STROKES",True)
    im = paint.apply(c,mat,right,opts)
    assert l.coverage==im and read(im)[:,128:,0].all()
    l.cover_rough = graph.make_image("One",256,0)
    mat.spp_layer_channel = "rough"
    targets.select(c,mat,0,"CHANNEL",True)
    im = paint.apply(c,mat,left,opts)
    assert l.cover_rough==im and read(im)[:,:128,0].all()
    l.map_rough = graph.make_image("Data",256,0)
    targets.select(c,mat,0,"CONTENT",True)
    paint.brush(c).color = (.25,.25,.25)
    im = paint.apply(c,mat,full,opts)
    assert l.map_rough==im and np.allclose(read(im)[:,:,0],.25,atol=.003)
    quick.begin(c,mat)
    im = paint.apply(c,mat,left,opts,True)
    assert c.scene.spp_paint.quick and mat.spp_quick_mask==im and c.tool_settings.image_paint.canvas==im
    assert not read(im)[:,:128,0].any() and read(im)[:,128:,0].all()
    quick.apply(c,mat)
    paint.brush(c).color = (1.,1.,1.)
    im = paint.apply(c,mat,full,opts)
    assert np.allclose(read(im)[:,:128,0],.25,atol=.003) and read(im)[:,128:,0].all()
    ui.end_paint(c)
    path = root/"work"/"filled.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(path))
    bpy.ops.wm.open_mainfile(filepath=str(path))
    l = graph.selected(c.active_object.active_material)
    assert read(l.map_rough)[:,128:,0].all() and read(l.masks[0].image)[:,128:,0].all()
    assert len(c.active_object.active_material.spp_layers)==2

addon.register()
check()
addon.unregister()
print("PASS Polygon Fill paint, erase, masks, effects, shared and channel strokes, stencils, quick mask and reload")
