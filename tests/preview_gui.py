"""Run with Blender graphics, a blank factory startup and -- --preview-test."""
from pathlib import Path
import sys
import traceback

import bpy
import numpy as np

required = {"--factory-startup", "--disable-autoexec", "--preview-test"}
if bpy.app.background or bpy.data.filepath or not required.issubset(sys.argv):
    raise RuntimeError("See docs/format.md for the standalone graphical test command")

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph, sheet, sheet_render, exporter, workspace, material_sample as sample

addon.register()
ctx = bpy.context
ctx.preferences.view.show_splash = False
size = 128


def make(name,values,color=False,alpha=False):
    pixels = np.ones((size,size,4),"f")
    for i,value in enumerate(values):
        pixels[:,:,i] = value
    return graph.packed(name,pixels,color=color,alpha=alpha)


def compose(view,mat,key):
    field = sheet.Stack(mat).build(key)
    if not isinstance(field,sheet.Pass):
        field = sheet.Pass("LAYER",(sheet.WHITE,field))
    tex = view.compose(field,(size,size))
    # Blender 5.1 exposes reversed strides through the buffer protocol.
    raw = tex.read()
    image = np.asarray(raw).ravel(order="K").reshape(size,size,4)[:,:,:3].copy()
    if key in {"color","glow"}:
        image = np.maximum(image,0.)
        image = np.where(image<=.0031308,12.92*image,1.055*image**(1/2.4)-.055)
    elif key!="normal":
        image = image@np.array([.2126,.7152,.0722],"f")
    return image


def probe_pixels(mat,keys):
    probe = sample.Probe()
    points = [(12,24),(54,119),(82,75),(105,11)]
    fields = [k for k in keys if k!="MASK"]
    for x,y in points:
        uv = ((x+.5)/size,(y+.5)/size)
        results = probe.sample(mat,uv,fields) if fields else {}
        if "MASK" in keys:
            results.update(probe.sample(mat,uv,gray=sheet.Stack(mat).build("MASK")))
        yield x,y,results


def check(view,mat,keys,label,tolerance=.003):
    # Procedural tiling uses a resolution-dependent mip. The picker samples
    # a point, so compare only stacks without those footprint-dependent tiles.
    samples = [] if any(layer.finish for layer in mat.spp_layers) else list(probe_pixels(mat,keys))
    with exporter.baker(ctx,mat,size) as read:
        for key in keys:
            expected = read("mask" if key=="MASK" else key)
            actual = compose(view,mat,key)
            for x,y,values in samples:
                v = np.asarray(values[key])
                if key in {"color","glow"}:
                    v = np.where(v<=.0031308,12.92*v,1.055*v**(1/2.4)-.055)
                reference = actual[y,x]
                if key!="height":
                    reference = np.clip(reference,0.,1.)
                assert np.allclose(v,reference,atol=.001),(label,key,x,y,v,reference)
                assert np.allclose(v,np.clip(expected[y,x],-1. if key=="height" else 0.,1.),
                                   atol=.014),(label,key,x,y,v,expected[y,x])
            err = np.abs(actual-expected)
            print("Preview",label,key,"mean",float(err.mean()),"peak",float(err.max()),flush=True)
            assert np.isfinite(err).all() and err.mean()<tolerance, (label,key,err.mean())


def exercise():
    area = workspace.viewport(ctx)
    with workspace.override(ctx,area):
        assert bpy.ops.spp.new_material()=={"FINISHED"}
    mat = ctx.active_object.active_material
    mat.spp_size = "256"
    y,x = np.mgrid[:size,:size].astype("f")/(size-1)
    graph.initialize(mat,{1:make("Base",(.1+.65*x,.48,.15+y*.7),True)},(.5,.6,.3))
    low = graph.add_layer(mat,"Fabric",mask=make("Undercoat",(x,x,x)))
    low.color = (.15,.18,.9)
    low.opacity = .66
    low.use_rough = low.use_height = low.use_normal = low.use_metal = True
    low.rough = .75
    low.height = -.21
    low.normal = (.2,.4,.84)
    low.metal = .8
    high = graph.add_layer(mat,"Ink",paint=make("Ink",(y,.86,.22,x),True,True),
                           mask=make("Ink mask",(y,y,y)))
    high.opacity = .82
    high.use_rough = high.use_height = high.use_normal = high.use_metal = True
    high.use_alpha = high.use_glow = True
    high.rough = .24
    high.height = .16
    high.blend_normal = "RNM"
    high.normal = (.73,.11,.83)
    high.metal = .3
    high.alpha = .6
    high.glow = (.7,.3,.15)
    high.coverage = make("Strokes",(.68,.68,.68))
    high.use_coverage = True
    high.cover_metal = make("Channel",(y,y,y))
    levels = high.masks.add()
    levels.live = True
    levels.black = .04
    levels.white = .76
    levels.gamma = 1.42
    levels.opacity = .35
    levels.blend = "MIX"
    graph.build(mat)
    view = sheet_render.Canvas()
    check(view,mat,["color","height","rough","metal","normal","alpha","glow","MASK"],"stack")
    assert bpy.ops.spp.effect(action="FILL",paint=False)=={"FINISHED"}
    fill = high.masks[1]
    fill.value = .266
    fill.opacity = .6
    fill.blend = "HARD_LIGHT"
    assert bpy.ops.spp.effect(action="PAINT",paint=False)=={"FINISHED"}
    paint = high.masks[2]
    paint.image = make("Paint mask",(x,x,x,y),alpha=True)
    paint.blend = "MIX"
    paint.opacity = .77
    check(view,mat,["MASK","color"],"live grayscale fill and transparent mask")
    assert bpy.ops.spp.mask_link(index=1)=={"FINISHED"}
    mat.spp_layers[1].invert = True
    high = mat.spp_layers[0]
    high.adjust = True
    high.hue = .72
    high.saturation = .33
    high.value = .74
    check(view,mat,["MASK"],"linked")
    for mode in sheet.BLENDS[:-3]:
        high.blend = mode
        check(view,mat,["color"],mode)
    with workspace.override(ctx,area):
        assert bpy.ops.spp.finish(kind="JERSEY")=={"FINISHED"}
    layer = graph.selected(mat)
    layer.use_normal = True
    layer.finish_scale = (1.,1.)
    layer.finish_density = 1.
    keys = ["color","height","rough","normal","ao"]
    check(view,mat,keys,"tile")
    layer.finish_rotation = .74
    layer.finish_offset = (.12,-.23)
    layer.finish_scale = (1.5,.83)
    layer.finish_density = 2.2
    check(view,mat,keys,"rotated tile",.006)
    for name in ("DIGITAL","WOODLAND"):
        with workspace.override(ctx,area):
            assert bpy.ops.spp.finish(kind=name)=={"FINISHED"}
        layer = graph.selected(mat)
        check(view,mat,["color"],name,.005)
        before = compose(view,mat,"color")
        layer.print_a = (.02,.74,.94)
        layer.print_b = (.38,.06,.09)
        layer.finish_mix = .83
        check(view,mat,["color"],name+" editable dyes",.005)
        assert np.abs(compose(view,mat,"color")-before).mean()>.02
    print("PASS GUI combined preview against Cycles, masks, blends, tiling, normals and print colors",flush=True)


def run():
    try:
        exercise()
    except Exception:
        traceback.print_exc()
    finally:
        addon.unregister()
        bpy.ops.wm.quit_blender()


bpy.app.timers.register(run,first_interval=.5)
