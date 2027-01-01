"""Check fallback blends, analytic strokes and reconstructed versus saved height."""
from hashlib import sha256
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import detail, exporter, graph, projection, spp_export, spp_plan, stack_tools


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


def save(path,mode='LAYERS'):
    assert bpy.ops.export_scene.painter_spp(filepath=str(path),mode=mode,size="256")=={"FINISHED"}
    assert path.is_file()


def near(key,actual,target,limit=.0041):
    loss = abs(np.asarray(actual)-np.asarray(target))
    assert loss.max()<=limit,(key,float(loss.mean()),float(loss.max()))


def project_case(path,folder):
    mat = load(path)
    uid = mat.spp_uid
    with exporter.baker(bpy.context,mat,256) as read:
        prior = read("height")
    if mat.spp_source:
        assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
        with exporter.baker(bpy.context,mat,256) as read:
            original_input = read("height")
        mat = load(path,uid)
    else:
        original_input = np.zeros_like(prior)
    assert bpy.ops.spp.edit(action="FILL")=={"FINISHED"}
    layer = graph.selected(mat)
    layer.name = "Undercoat"
    layer.color = (.17,.39,.78)
    layer.use_normal = layer.use_rough = True
    layer.normal = (.72,.25,.87)
    layer.rough = .45
    for j,kind in enumerate(("SCREEN","OVERLAY","DIFFERENCE","EXCLUSION")):
        assert bpy.ops.spp.edit(action="PAINT")=={"FINISHED"}
        item = graph.selected(mat)
        item.name = "Ink "+kind
        item.blend = kind
        item.opacity = .71
        paint = projection.rgba(item.paint)
        paint[12:196,j*58+11:j*58+65] = (.37,.68,.31,.62)
        item.paint.pixels.foreach_set(paint.ravel())
        item.paint.update()
        assert bpy.ops.spp.edit(action="MASK_WHITE")=={"FINISHED"}
        mask = projection.rgba(item.mask)
        mask[48:112,:,:3] = .13
        item.mask.pixels.foreach_set(mask.ravel())
        item.mask.update()
    assert bpy.ops.spp.edit(action="FILL")=={"FINISHED"}
    layer = graph.selected(mat)
    layer.name = "Detail"
    layer.use_color = False
    layer.use_normal = layer.use_rough = True
    layer.blend_normal = "WHITEOUT"
    layer.normal = (.43,.6,.98)
    layer.blend_rough = "DARKEN"
    layer.rough = .28
    layer.opacity = .68
    plan = spp_plan.check([mat])
    assert plan.blends==6 and plan.edited=="Detail" and not plan.combined
    # Include an adjusted group and translucent shared coverage. Its
    # disabled mask must be inspectable and must not gate the brush.
    assert bpy.ops.spp.edit(action="PAINT")=={"FINISHED"}
    item = graph.selected(mat)
    item.name = "Masked seam"
    brush = projection.rgba(item.paint)
    brush[33:159,47:187] = (.52,.29,.15,.74)
    item.paint.pixels.foreach_set(brush.ravel())
    item.paint.update()
    item.use_rough = item.use_height = item.use_normal = True
    item.rough = .64
    item.height = -.17
    item.normal = (.29,.63,.89)
    item.blend_normal = "RNM"
    item.blend_height = "ADD"
    coverage = np.ones((256,256,4),np.float32)
    coverage[50:122,:,:3] = .41
    item.coverage = graph.packed("Stroke coverage",coverage)
    assert bpy.ops.spp.edit(action="MASK_BLACK")=={"FINISHED"}
    item.use_mask = False
    assert bpy.ops.spp.edit(action="FOLDER")=={"FINISHED"}
    group = mat.spp_layers[0]
    mat.spp_layers[1].depth = 1
    group.name = "Fabric tint"
    group.opacity = .84
    group.opacity_rough = .74
    group.adjust = True
    group.hue = .67
    group.saturation = .5
    group.blend_rough = "SCREEN"
    graph.build(mat)
    plan = spp_plan.check([mat])
    assert plan.blends==8 and plan.edited=="Fabric tint" and not plan.combined,plan
    with exporter.baker(bpy.context,mat,256) as read:
        targets = {k:read(k) for k in ("color","normal","rough","height")}
    output = folder/"baked.spp"
    stack_tools.solo(mat,1)
    assert mat.spp_solo
    save(output,"EDITED")
    assert mat.spp_solo
    assert mat.spp_layers[2].blend_normal=="WHITEOUT" and mat.spp_layers[3].blend=="EXCLUSION"
    mat = load(output,uid)
    heightcache = projection.rgba(graph.get_image(mat,2))[:,:,0]
    # The source reconstruction can already differ from the saved map.
    # Check the final cache, the absolute edit and its effect on that
    # independent reconstruction before measuring any saved-detail correction.
    base_error = float(abs(prior-original_input).max())
    near("saved height",heightcache,targets["height"],.003)
    near("analytic stroke",targets["height"]-prior,-.17*.84*brush[:,:,3]*coverage[:,:,0],.001)
    near("whole stack",projection.rgba(graph.get_image(mat,1))[:,:,:3],np.clip(targets["color"],0,1))
    assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
    group,combined,seam = mat.spp_layers[1:4]
    assert group.folder and group.name=="Fabric tint" and not group.adjust
    assert combined.name=="Baked folder result" and combined.depth==seam.depth==2
    assert combined.paint and combined.map_rough and not combined.use_normal and not combined.use_height
    assert seam.name=="Masked seam" and seam.mask and not seam.use_mask
    near("disabled",projection.rgba(seam.mask)[:,:,0],0.)
    near("group weight",group.opacity*group.opacity_rough,.84*.74)
    alpha = brush[:,:,3]*coverage[:,:,0]
    near("alpha",projection.rgba(seam.paint)[:,:,3],alpha)
    for key in ("height","rough","normal"):
        near(key+" strokes",projection.rgba(getattr(seam,"cover_"+key))[:,:,0],alpha)
    assert seam.blend_normal=="RNM" and seam.blend_height=="ADD"
    assert mat.spp_layers[4].name=="Detail"
    for item in mat.spp_layers[5:9]:
        assert item.paint and item.mask and item.blend=="MIX"
        near("mask",projection.rgba(item.mask)[:,:,0],mask[:,:,0])
        near("weight",item.opacity*item.opacity_color,.71)
    with exporter.baker(bpy.context,mat,256) as read:
        for key,expected in targets.items():
            actual = read(key)
            if key=="height":
                error = (actual-original_input)-(expected-prior)
                near("height change",error,0.,.0015)
                print("HEIGHT initial gap",base_error,"stroke error",float(abs(error).max()),
                      "saved error",float(abs(heightcache-expected).max()),flush=True)
            else:
                near(key,actual,expected,.006)
    repeat = folder/"unchanged.spp"
    save(repeat)
    assert digest(output)==digest(repeat)
    if base_error>.001:
        mat.spp_index = 0
        detail.capture(bpy.context,mat,["height"])
        with exporter.baker(bpy.context,mat,256) as read:
            near("matched height",read("height"),targets["height"],.004)
        # The original stack remains responsive after the correction.
        mat.spp_layers[3].visible = False
        with exporter.baker(bpy.context,mat,256) as read:
            near("remove seam",read("height"),prior,.004)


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
    print("BLENDS",token.hex()[:12],flush=True)
    with TemporaryDirectory(dir=root/"work") as temp:
        project_case(file,Path(temp))
    assert digest(file)==token
addon.unregister()
assert seen
print("PASS layer and folder blends, saved maps, height deltas, matched detail and unchanged save",len(seen))
