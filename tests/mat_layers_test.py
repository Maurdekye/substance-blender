"""Exercise executable-free material recipes, local assets and nested layer edits."""
from collections import Counter
from hashlib import sha256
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
from io_scene_spp import (graph, mask_tools, mat_apply, mat_recipe, mat_ui,
                          palette, preset_import, projection, workspace, thumbs, effect_ui, targets)
from preset_fixture import preset, smart_material

addon.register()
ctx = bpy.context
ctx.preferences.filepaths.save_version = 0
wm = ctx.window_manager
args = sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
obj = ctx.active_object
obj.data.materials.clear()
mat = bpy.data.materials.new("Jacket")
mat.spp_set = mat.name
obj.data.materials.append(mat)
graph.initialize(mat,{},(.1,.25,.39))
mat.spp_size = "256"
graph.add_layer(mat,"Trim")
ctx.view_layer.update()


def invalid(raw):
    try:
        mat_recipe.decode(raw)
    except ValueError:
        return
    raise AssertionError("Invalid recipe accepted")


def batch(paths):
    assert paths and all(p.parent==paths[0].parent for p in paths)
    result = bpy.ops.import_scene.painter_brushes(directory=str(paths[0].parent),
        files=[dict(name=p.name) for p in paths])
    assert result=={"FINISHED"}


def cleanup(n):
    mat.spp_ready = False
    for _ in range(n):
        mat.spp_layers.remove(0)
    mat.spp_ready = True
    mat.spp_index = 0
    graph.build(mat)
    for im in list(bpy.data.images):
        if not im.users and im.packed_file and not im.get("spp_surface"):
            bpy.data.images.remove(im)


def exercise(card,rows,counts):
    key = mat_ui.key(card)
    preview = palette.preview("layers",key)
    assert preview.shape==(112,112,4) and np.isfinite(preview).all() and preview[:,:,:3].max()>.08
    assert bpy.ops.spp.smart_material(asset=key,mode="FILL")=={"FINISHED"}
    assert len(mat.spp_layers)==len(rows)+1
    assert mat.spp_layers[0].folder and mat.spp_layers[len(rows)].name=="Trim"
    for r,l in zip(rows,mat.spp_layers):
        assert r["depth"]==l.depth and r["folder"]==l.folder and l.visible==r["enabled"]
        assert l.name==r["name"]
        counts["rows"] += 1
        if r["detail"]:
            assert l.finish_tile and l.finish_normal and l.finish in mat_recipe.finishes.FINISHES
        if r["mask"]:
            assert l.mask and l.mask.packed_file
            counts["masks"] += 1
            p = mask_tools.coverage(l)
            assert np.isfinite(p).all()
            counts["vary"] += int(p.std()>.001)
        for field in {f[0] for f in r["fields"]}:
            im = l.paint if field=="color" else getattr(l,"map_"+field)
            assert im and im.packed_file
            counts["images"] += 1
    cleanup(len(rows))
    return sha256(preview).digest()


count = Counter()
known = set()
for arg in args:
    paths = sorted((root/arg).glob("*.spsm"))
    if not paths:
        continue
    start = perf_counter()
    batch(paths)
    cards = list(mat_ui.assets())
    assert len(cards)==len({mat_recipe.read(p)[2] for p in paths})
    assert len([c for c in palette.entries(ctx,{},"SURFACE") if not c[1][1].startswith("smart:base:")])==len(cards)
    for card in cards:
        rows = mat_recipe.decode(card["spp_material_recipe"])
        known.add(exercise(card,rows,count))
    print("Library",len(cards),"folders,",len(known),"different previews,",dict(count),
          "in",round(perf_counter()-start,2),"seconds",flush=True)

wm.spp_finish_category = "SMART"
builtins = [card for card in palette.entries(ctx,{},"SURFACE") if card[1][1].startswith("smart:base:")]
assert len(builtins)>=18
chips = set()
with workspace.override(ctx,workspace.viewport(ctx)):
    for label,(_,key),action,_,_ in builtins:
        assert action==("FINISH",key)
        rows,token = mat_ui.recipe(key)
        assert token==key and rows[0]["name"]==label
        chips.add(sha256(mat_ui.preview(key)).digest())
        assert bpy.ops.spp.smart_material(asset=key)=={"FINISHED"}
        assert len(mat.spp_layers)==6 and all(l.mask and l.masks for l in mat.spp_layers[1:4])
        assert mat.spp_layers[4].finish_tile and mat.spp_layers[4].finish_normal
        assert mat_ui.current(mat)==key
        assert effect_ui.focus(mat,effect_ui.rows(mat),7)[0]==4
        targets.select(ctx,mat,3,"CONTENT")
        assert mat_ui.current(mat)==key
        for layer in mat.spp_layers[1:4]:
            raw = thumbs.mask_summary(layer)
            assert raw and len(raw[1])==16*16*4
        cleanup(len(rows))
assert len(chips)==len(builtins)
with TemporaryDirectory(dir=root/"work") as temp:
    folder = Path(temp)
    a = smart_material(folder/"Night.spsm","Night stripe",finish=True,pattern=True)
    b = smart_material(folder/"Morning.spsm","Morning stripe",version=0,group_mask=True)
    copy = folder/"renamed.SPSM"
    copy.write_bytes(a.read_bytes())
    bad = folder/"bad.spsm"
    bad.write_bytes(b"missing preset")
    brush = preset(folder/"Brush.sppr")
    total = len(list(mat_ui.assets()))
    batch([a,copy,b,bad])
    assert wm.spp_finish_category=="SMART"
    assert len(list(mat_ui.assets()))==total+2
    library = []
    brushes,added,issues = preset_import.load([b,brush,copy],256,library)
    assert len(brushes)==1 and len(library)==2 and added==1 and not issues
    wm.spp_finish_search = "night raised band"
    found = palette.entries(ctx,{},"SURFACE")
    assert len(found)==1 and found[0][0]=="Night stripe"
    wm.spp_finish_search = ""
    key = found[0][1][1]
    rows,raw,token = mat_recipe.read(a)
    assert mat_ui.lookup(key)["spp_material_id"]==token
    assert mat_recipe.encode(mat_recipe.decode(raw))==raw and "resource:" not in raw
    for text in ("",raw[:111],"[{}]",raw.replace('"depth":2','"depth":12'),
                 raw.replace('"enabled":true','"enabled":1'),raw.replace('"rough":','"other":')):
        assert text!=raw
        invalid(text)
    assert mat_apply.resolution(rows,4096)<4096
    assert mat_apply.resolution(rows,1024)==1024
    assert mat_apply.resolution(rows,256,True)==256
    for p in folder.iterdir():
        p.unlink()
    # A failed assignment must not leave half a folder, an extra mask, or
    # overwrite the selected layer's values or its paint target.
    try:
        with mat_apply.prepared(obj,0,mat,rows,"FILL") as (plans,ink,_):
            plans[-1] = (None,None,None)
            mat_apply.insert(mat,rows,token,plans,ink)
    except TypeError:
        pass
    else:
        raise AssertionError("Broken plan accepted")
    assert mat.spp_ready and len(mat.spp_layers)==1 and graph.selected(mat).name=="Trim"
    assert all(im.users or im.get("spp_surface") for im in list(bpy.data.images) if im.packed_file)
    assert bpy.ops.spp.smart_material(asset=key,mode="REPLACE")=={"CANCELLED"}
    assert graph.selected(mat).name=="Trim"
    assert bpy.ops.spp.smart_material(asset=key)=={"FINISHED"}
    assert [l.depth for l in mat.spp_layers]==[0,1,2,2,1,0]
    assert np.allclose(mat.spp_layers[3].color,(.87,.27,.04))
    assert abs(mat.spp_layers[3].opacity_color-.74)<1e-5
    assert mat.spp_layers[2].map_height and mat.spp_layers[4].finish_tile
    mat.spp_layers[3].color = (.07,.54,.4)
    mat.spp_layers[3].masks[0].opacity = .37
    before = mask_tools.coverage(mat.spp_layers[3])
    layer = mat.spp_layers[3]
    thumb = thumbs.mask_summary(layer)
    assert thumb and np.frombuffer(thumb[1],"u1").reshape(16,16,4)[:,:,0].max()>0
    layer.masks[0].opacity = 0.
    assert np.frombuffer(thumbs.mask_summary(layer)[1],"u1").reshape(16,16,4)[:,:,0].max()==0
    layer.masks[0].opacity = .37
    assert thumbs.mask_summary(layer)==thumb
    assert bpy.ops.spp.smart_material(asset=key)=={"FINISHED"}
    assert len(mat.spp_layers)==11 and mat.spp_layers[0].depth==mat.spp_layers[5].depth==0
    assert np.allclose(mat.spp_layers[3].color,(.87,.27,.04))
    assert mat.spp_layers[3].mask!=mat.spp_layers[8].mask
    assert mat.spp_layers[3].masks[0].image!=mat.spp_layers[8].masks[0].image
    assert mat.spp_layers[4].finish_tile==mat.spp_layers[9].finish_tile
    assert np.allclose(mask_tools.coverage(mat.spp_layers[8]),before)
    with workspace.override(ctx,workspace.viewport(ctx)):
        assert bpy.ops.spp.drop(tab="SMART_SURFACE",key=mat_ui.key(library[0]),row=1,masked=True)=={"FINISHED"}
        top = mat.spp_layers[1]
        assert top.name=="Morning stripe" and top.depth==1 and top.coverage and top.mask
        assert mat.spp_target=="STROKES" and ctx.mode=="PAINT_TEXTURE"
        assert not projection.rgba(top.coverage)[:,:,0].any()
        assert mask_tools.coverage(top).std()>.01
        bpy.ops.object.mode_set(mode="OBJECT")
    path = folder/"Materials.blend"
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path))=={"FINISHED"}
    bpy.ops.wm.open_mainfile(filepath=str(path))
    with workspace.override(ctx,workspace.viewport(ctx)):
        mat = ctx.active_object.active_material
        assert len(mat.spp_layers)==16
        assert np.allclose(mask_tools.coverage(mat.spp_layers[13]),before,atol=1/255)
        assert np.allclose(mat.spp_layers[13].color,(.07,.54,.4))
        assert mat.spp_layers[1].mask and mat.spp_layers[1].coverage
        card = next(m for m in mat_ui.assets() if m["spp_material_id"]==token)
        assert bpy.ops.spp.smart_material(asset=mat_ui.key(card))=={"FINISHED"}
        assert len(mat.spp_layers)==21 and graph.selected(mat).name=="Night stripe"
addon.unregister()
print("PASS layered materials, batch import, validation, packed maps, masks, rollback, .blend",
      dict(count),"distinct previews",len(known))
