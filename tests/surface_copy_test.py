"""Bake local material inputs in place, with independent masks and native neighbors."""
from hashlib import sha256
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import exporter, graph, mask_tools, projection, spp_export, spp_plan


def digest(path):
    h = sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(2**20),b""):
            h.update(block)
    return h.digest()


def load(path,uid=None):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert bpy.ops.import_scene.painter_spp(filepath=str(path),size="256")=={"FINISHED"}
    obj = bpy.context.active_object
    if uid is not None:
        obj.active_material_index = next(i for i,m in enumerate(obj.data.materials) if m.spp_uid==uid)
    mat = obj.active_material
    mat.spp_size = mat.spp_rebuild_size = "256"
    assert spp_export.available(mat)
    return mat


def save(path):
    assert bpy.ops.export_scene.painter_spp(filepath=str(path),mode="LAYERS",size="256")=={"FINISHED"}
    assert path.is_file()


def near(key,actual,target,limit=.0041):
    loss = abs(np.asarray(actual)-np.asarray(target))
    assert loss.max()<=limit,(key,float(loss.mean()),float(loss.max()))


def project_case(path,folder):
    mat = load(path)
    uid = mat.spp_uid
    rows = len(mat.spp_source)
    assert bpy.ops.spp.edit(action="FILL")=={"FINISHED"}
    base = graph.selected(mat)
    base.name = "Separate lining"
    base.color = (.04,.07,.25)
    base.use_normal = True
    base.normal = (.6,.23,.91)
    base.use_height = base.use_rough = base.use_ao = True
    base.rough = .32
    base.height = -.13
    base.ao = .56
    assert bpy.ops.spp.finish(kind="JERSEY")=={"FINISHED"}
    layer = graph.selected(mat)
    layer.name = "Tinted material"
    layer.use_normal = True
    layer.blend_normal = "RNM"
    layer.finish_density = 1.7
    layer.finish_scale = (1.4,2.1)
    layer.finish_rotation = .43
    layer.opacity = .67
    layer.opacity_normal = .8
    layer.opacity_height = .6
    layer.adjust = True
    layer.hue = .61
    layer.value = .85
    layer.saturation = 1.15
    assert bpy.ops.spp.edit(action="MASK_WHITE")=={"FINISHED"}
    rgba = projection.rgba(layer.mask)
    rgba[12:175,111:212,:3] = .32
    layer.mask.pixels.foreach_set(rgba.ravel())
    layer.mask.update()
    assert bpy.ops.spp.effect(action="FILL",paint=False)=={"FINISHED"}
    layer.masks[-1].value = .86
    layer.masks[-1].opacity = .56
    assert bpy.ops.spp.edit(action="PAINT")=={"FINISHED"}
    stripe = graph.selected(mat)
    stripe.name = "Adjusted brush"
    stripe.adjust = True
    stripe.hue = .3
    stripe.saturation = .75
    rgba = projection.rgba(stripe.paint)
    for j,strength in enumerate((.02,.13,.35,.5,.67,.8,.95,1.)):
        left = 24+j*26
        rgba[85:157,left:left+24] = (.7,.21,.43,strength)
    stripe.paint.pixels.foreach_set(rgba.ravel())
    stripe.paint.update()
    scene = str(folder/"materials.blend")
    assert bpy.ops.wm.save_as_mainfile(filepath=scene)=={"FINISHED"}
    assert bpy.ops.wm.open_mainfile(filepath=scene,load_ui=False)=={"FINISHED"}
    mat = bpy.context.active_object.active_material
    stripe,layer,base = mat.spp_layers[:3]
    plan = spp_plan.check([mat])
    assert plan.sets==1 and plan.materials==2 and plan.masks==1
    assert not plan.combined and not plan.edited
    stripe.blend = "OVERLAY"
    assert spp_plan.check([mat]).edited=="Adjusted brush"
    stripe.blend = "MIX"
    mask = mask_tools.coverage(layer)
    opacity = layer.opacity
    alpha = projection.rgba(stripe.paint)[:,:,3]
    with exporter.baker(bpy.context,mat,256) as read:
        detail = {k:read(k,surface=1) for k in ("rough","height","normal","ao")}
        detail["color"] = read("color",adjusted=1)
        tint = read("color",adjusted=0)
        preview = read("color")
        active = {key:read(key) for key in ("rough","height","normal","ao")}
    before = len(bpy.data.materials),len(bpy.data.images),len(bpy.data.scenes)
    output = folder/"exported.spp"
    save(output)
    assert before==(len(bpy.data.materials),len(bpy.data.images),len(bpy.data.scenes))
    assert layer.finish=="JERSEY" and layer.adjust and layer.masks
    mat = load(output,uid)
    assert len(mat.spp_source)==rows+3,(len(mat.spp_source),rows)
    near("preview",projection.rgba(graph.get_image(mat,1))[:,:,:3],np.clip(preview,0,1))
    assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
    stripe,layer,base = mat.spp_layers[1:4]
    assert (stripe.name,layer.name,base.name)==("Adjusted brush","Tinted material","Separate lining")
    assert not base.paint and base.use_color
    near("untouched uniform",base.color,(.04,.07,.25))
    near("mask",projection.rgba(layer.mask)[:,:,0],mask)
    near("paint input",projection.rgba(stripe.paint)[alpha>0,:3],np.clip(tint[alpha>0],0,1))
    near("paint alpha",projection.rgba(stripe.paint)[:,:,3],alpha)
    near("layer opacity",layer.opacity*layer.opacity_color,opacity)
    near("height weight",projection.rgba(layer.cover_height)[:,:,0],.6*opacity)
    near("normal weight",projection.rgba(layer.cover_normal)[:,:,0],.8*opacity)
    for key,values in detail.items():
        image = layer.paint if key=="color" else getattr(layer,"map_"+key)
        assert image and image.packed_file,key
        data = projection.rgba(image)
        data = data[:,:,:3] if values.ndim==3 else data[:,:,0]
        high = key in {"normal","height"}
        near(key,data,np.clip(values,-1 if key=="height" else 0,1),.0001 if high else .0041)
    assert layer.blend_normal=="RNM" and layer.blend_height=="ADD"
    assert base.blend_normal=="MIX" and base.blend_height=="MIX"
    with exporter.baker(bpy.context,mat,256) as read:
        for key,px in active.items():
            near("blended "+key,read(key),px,.006)
        near("blended color",read("color"),preview,.009)
    repeat = folder/"unchanged.spp"
    save(repeat)
    assert digest(output)==digest(repeat)
    base.color = (.9,.27,.3)
    layer.opacity = .61
    layer.opacity_normal = .91
    layer.opacity_height = .73
    layer.use_mask = False
    stripe.visible = False
    saved_ids = [item["spp_origin"] for item in mat.spp_layers[1:4]]
    with exporter.baker(bpy.context,mat,256) as read:
        targets = {k:read(k) for k in ("color","height","normal","rough","ao")}
    second = folder/"changed.spp"
    save(second)
    mat = load(second,uid)
    assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
    stripe,layer,base = mat.spp_layers[1:4]
    assert not stripe.visible and layer.visible and layer.mask and not layer.use_mask
    assert layer.blend_normal=="RNM" and layer.blend_height=="ADD"
    assert saved_ids==[item["spp_origin"] for item in mat.spp_layers[1:4]]
    near("new color",base.color,(.9,.27,.3))
    near("retained mask",projection.rgba(layer.mask)[:,:,0],mask)
    near("second height",projection.rgba(layer.cover_height)[:,:,0],.6*opacity*.61*.73)
    near("second detail",projection.rgba(layer.cover_normal)[:,:,0],.8*opacity*.61*.91)
    with exporter.baker(bpy.context,mat,256) as read:
        for key,px in targets.items():
            near("second "+key,read(key),px,.007)


addon.register()
assert bpy.app.background
args = sys.argv[sys.argv.index("--")+1:]
dirs = [root/s for s in args] or [root/"samples/blue.spp"]
files = [p for d in dirs for p in (sorted(d.glob("*.spp")) if d.is_dir() else [d])]
seen = set()
for file in files:
    token = digest(file)
    if token in seen:
        continue
    seen.add(token)
    print("MATERIAL",token.hex()[:12],flush=True)
    with TemporaryDirectory(dir=root/"work") as temp:
        project_case(file,Path(temp))
    assert digest(file)==token
addon.unregister()
assert seen
print("PASS material layers, HSV, strokes, masks, height and normal, re-editing",len(seen))
