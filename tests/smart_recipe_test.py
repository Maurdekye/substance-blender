"""Smart mask batch import, generated inputs, filters, shelf persistence and portability."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root),str(root/"tests")]
import io_scene_spp as addon
from io_scene_spp import (graph, mask_file, mask_presets, mask_tools, mesh_maps, palette,
                          pattern_edit, patterns, projection, smart_fields, smart_masks, smart_recipe, workspace)
from preset_fixture import mask_preset

addon.register()
ctx = bpy.context
wm = ctx.window_manager
args = sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
ctx.preferences.filepaths.save_version = 0
obj = ctx.active_object
obj.data.materials.clear()
mat = bpy.data.materials.new("Trim")
mat.spp_set = mat.name
obj.data.materials.append(mat)
graph.initialize(mat,{},(.1,.25,.4))
mat.spp_size = "256"
graph.add_layer(mat,"Stitch")
ctx.view_layer.update()


def bulk(paths):
    start = perf_counter()
    assert paths and all(p.parent==paths[0].parent for p in paths)
    return_code = bpy.ops.spp.smart_import(directory=str(paths[0].parent),
        files=[dict(name=p.name) for p in paths])
    assert return_code=={"FINISHED"}
    print("BATCH",len(paths),"in",round(perf_counter()-start,3),"seconds",flush=True)


def drop(key):
    assert bpy.ops.spp.drop(tab="MASK",key=key,masked=True)=={"FINISHED"}
    layer = graph.selected(ctx.active_object.active_material)
    assert layer.mask and layer.use_mask and layer["_spp_smart"]==key
    a = mask_tools.coverage(layer)
    assert np.isfinite(a).all() and 0<=a.min()<=a.max()<=1
    return layer,a


def controls(obj):
    # A UV transform can cross the origin on either axis. Check both seams.
    v = np.linspace(-8.,8.,1000,dtype="f")
    a = np.full_like(v,1e-5)
    assert np.abs(patterns.noise(a,v,3)-patterns.noise(-a,v,3)).max()<1e-5
    assert np.abs(patterns.noise(v,a,7)-patterns.noise(v,-a,7)).max()<1e-5
    mesh = smart_masks.target(obj,0)
    # The automatic fallback must work on a mesh without assigned maps.
    for kind in sorted(smart_fields.MESH|smart_fields.NOISE):
        d = mask_presets.pattern(kind,kind,8,seed=10)["recipe"]
        a = mask_presets.generate(d,128,mesh)
        assert np.isfinite(a).all() and a.shape==(128,128)
        assert np.array_equal(a,mask_presets.generate(d,128,mesh))
        if kind in smart_fields.NOISE:
            assert a.std()>.005 and not np.array_equal(a,mask_presets.generate(dict(d,seed=11),128,mesh))
    # Two separated UV charts placed at identical 3D coordinates must agree
    # in triplanar mode, while the original UV-space pattern remains distinct.
    from types import SimpleNamespace
    tile = np.array([[(0,0),(.5,0),(0,1)],[(.5,0),(.5,1),(0,1)]],float)
    uv = np.concatenate((tile,tile+(.5,0)))
    xyz = np.concatenate((tile,tile),axis=0)
    target = SimpleNamespace(co=np.dstack((xyz,np.zeros((4,3)))),uv=uv)
    d = mask_presets.pattern("Sample","GRUNGE",6,seed=23)["recipe"]
    a = mask_presets.generate(d,128,target)
    b = mask_presets.generate(dict(d,tri_blend=.56),128,target)
    assert abs(a[:,:64]-a[:,64:]).mean()>.04
    assert b.std()>.01 and np.allclose(b[:,:64],b[:,64:],atol=1e-5)
    # Assigned maps take priority over the approximation and stay local.
    y,x = np.mgrid[:256,:256]/255
    for k,v in ((1,x),(2,.5+.47*np.sin(19*x)),(3,y),(5,1-y)):
        tex = np.stack((v,1-v,v,np.ones_like(v)),axis=-1).astype("f")
        mesh_maps.add(mat,k,tex,"Test fixture")
    target = smart_masks.target(obj,0)
    assert np.allclose(smart_fields.field(target,256,1),x,atol=.004)
    assert np.allclose(smart_fields.field(target,256,3,1),1-y,atol=.004)
    assert np.allclose(smart_fields.field(target,256,5),1-y,atol=.004)


controls(obj)
with TemporaryDirectory(dir=root/"work") as t:
    folder = Path(t)
    a = mask_preset(folder/"Seam snow.spmsk")
    b = mask_preset(folder/"Top fade.SPMSK","mg_mask_builder",
                    {"Top_Down_Gradient":.91,"Gradient_Range":.45},version=0)
    bad = folder/"broken.spmsk"
    bad.write_bytes(b"invalid")
    unsupported = mask_preset(folder/"Other.spmsk","unavailable")
    duplicate = folder/"Other copy.spmsk"
    duplicate.write_bytes(a.read_bytes())
    bulk([a,b,duplicate,bad,unsupported])
    masks = ctx.scene.spp_smart_masks
    assert len(masks)==2 and wm.spp_mask_category=="IMPORTED"
    bulk([b,a])
    assert len(masks)==2
    cards = palette.entries(ctx,{},"MASK")
    assert len(cards)==2 and all(card[4].startswith("Translated") for card in cards)
    wm.spp_mask_search = "SNOW edge"
    assert len(palette.entries(ctx,{},"MASK"))==1
    wm.spp_mask_category = "SAVED"
    assert not palette.entries(ctx,{},"MASK")
    wm.spp_mask_search = ""
    wm.spp_mask_category = "STARTER"
    assert len(palette.entries(ctx,{},"MASK"))==len(mask_presets.STOCK)
    wm.spp_mask_category = "ALL"
    p = next(p for p in masks if p.name=="Seam snow")
    token = p.key
    with workspace.override(ctx,workspace.viewport(ctx)):
        layer,before = drop(token)
        assert before.std()>.01
        assert len(layer.masks)==3 and layer.masks[-1].live
        rec = smart_masks.recipe(layer.masks[0].recipe)
        assert rec["kind"]=="CONVEX"
        assert "radius" in pattern_edit.fields(rec["kind"])
        assert layer.masks[1].image.packed_file
        tri = dict(smart_masks.recipe(layer.masks[1].recipe),tri_blend=.6)
        assert smart_masks.recipe(json.dumps(tri))==tri
        mask_file.recipe(tri)
        layer.masks[-1].gamma = .47
        assert abs(mask_tools.coverage(layer)-before).max()>.05
        layer.masks[-1].gamma = 1.
        portable = folder/"Mobile.sbmask"
        assert bpy.ops.spp.smart_export(key=token,filepath=str(portable))=={"FINISHED"}
        assert mask_file.read(portable)[1:]==smart_masks.read(ctx.scene,token)
        bulk([portable])
        assert len(masks)==3 and not masks[0].get("spp_token")
        assert np.array_equal(drop(masks[0].key)[1],before)
        assert bpy.ops.spp.smart_import(filepath=str(bad))=={"CANCELLED"}
        assert len(masks)==3
        for path in (a,b,duplicate,portable):
            path.unlink()
    count = fingerprints = textured = 0
    for arg in args:
        paths = sorted((root/arg).glob("*.spmsk"))
        if not paths:
            continue
        bulk(paths)
        keys = {m.get("spp_token"):m.key for m in masks}
        length = len(masks)
        bulk(paths)
        assert len(masks)==length
        previews = set()
        with workspace.override(ctx,workspace.viewport(ctx)):
            for path in paths:
                payload,data,ident,skipped = smart_recipe.read(path)
                assert mask_file.decode(payload)==(data,b"")
                key = keys[ident]
                item = smart_masks.find(ctx.scene,key)
                assert item["spp_notes"]==", ".join(skipped)
                previews.add(item.thumb)
                layer,a = drop(key)
                assert len(layer.masks)==len(data["rows"])-1
                assert all(s.live or (s.recipe and s.image.packed_file) for s in layer.masks)
                textured += a.std()>.003
                count += 1
        fingerprints += len(previews)
        print("Library",count,"applied,",fingerprints,"different previews,",textured,"nonuniform",flush=True)
    blend = folder/"Masks.blend"
    assert bpy.ops.wm.save_as_mainfile(filepath=str(blend))=={"FINISHED"}
    bpy.ops.wm.open_mainfile(filepath=str(blend))
    with workspace.override(ctx,workspace.viewport(ctx)):
        assert np.array_equal(drop(token)[1],before)
    assert len(ctx.scene.spp_smart_masks)>=3
addon.unregister()
print("PASS mask batch, previews, search, duplicates, generated maps, .sbmask and .blend.",
      count,"additional presets,",fingerprints,"distinct previews,",textured,"nonuniform on test maps")
