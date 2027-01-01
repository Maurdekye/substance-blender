"""Read mixed local .sppr tools, apply the material, save and reopen the blend."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root),str(Path(__file__).resolve().parent)]
import io_scene_spp as addon
from io_scene_spp import (graph, material_preset, palette, particle_shelf, particle_styles,
                          preset_import, preset_read, surface, workspace, exporter)
from preset_fixture import preset

addon.register()
ctx = bpy.context
ctx.preferences.filepaths.save_version = 0
wm = ctx.window_manager
args = sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []


def batch(paths):
    mats = []
    brushes,count,issues = preset_import.load(paths,256,mats)
    physical = [b for b in brushes if "spp_particles" in b]
    kinds = {particle_shelf.local(b)["kind"] for b in physical}
    assert all(b.mask_texture.image.packed_file for b in physical)
    assert len(brushes)+len(mats)+sum(issues.values())==len(paths)
    print("Batch",len(paths),"brushes",len(brushes),"dynamic",len(physical),len(kinds),
          "materials",len(mats),"skipped",dict(issues),"created",count,flush=True)
    more = []
    seen,added,problems = preset_import.load(paths,256,more)
    assert seen==brushes and more==mats and added==0 and problems==issues
    return brushes,mats,issues,kinds


def check(mat):
    assert mat.use_fake_user and mat.asset_data
    config = material_preset.recipe(mat)
    thumb = palette.preview("fill",material_preset.key(mat))
    assert thumb.shape==(112,112,4) and np.isfinite(thumb).all() and thumb.max()>0.
    return config


with TemporaryDirectory(dir=root/"work") as td:
    tmp = Path(td)
    fill = preset(tmp/"Cobalt.sppr",fill={1:(.14,.28,.64),128:(.24,)*3,8192:(.75,)*3,2:(-.12,)*3})
    glass = preset(tmp/"Fracture.sppr",physics=("EmitSingle","RcvGlass"))
    invalid = preset(tmp/"Unknown.sppr",physics=("Unmapped","RcvGlass"))
    assert preset_read.read(glass).kind=="PARTICLES"
    draw,materials,issues,kinds = batch([fill,glass,invalid])
    assert kinds=={"WEB"} and len(materials)==1 and sum(issues.values())==1
    assert np.isclose(particle_shelf.local(draw[0])["flow"],.67*.8)
    assert bpy.ops.import_scene.painter_brushes(filepath=str(fill))=={"FINISHED"}
    assert wm.spp_finish_category=="LOCAL"
    cards = palette.entries(ctx,{},"SURFACE")
    assert len(cards)==1 and cards[0][2][0]=="FINISH",cards
    key = cards[0][2][1]
    assert material_preset.lookup(key)==materials[0]
    wm.spp_finish_search = "COBA"
    assert palette.entries(ctx,{},"SURFACE")==cards
    wm.spp_finish_search = ""
    assert bpy.ops.spp.new_material()=={"FINISHED"}
    mat = ctx.active_object.active_material
    mat.spp_size = "256"
    expected = {m.name:check(m) for m in materials}
    with workspace.override(ctx,workspace.viewport(ctx)):
        assert surface.apply_finish(key,"FILL")=={"FINISHED"}
        layer = graph.selected(mat)
        assert np.isclose(layer.metal,.75) and np.isclose(layer.height,-.12)
        assert np.allclose(layer.color,(.14,.28,.64)) and layer.use_rough and not layer.use_normal
        with exporter.baker(ctx,mat,256) as bake:
            srgb = 1.055*np.array([.14,.28,.64])**(1/2.4)-.055
            assert np.allclose(bake("color"),srgb,atol=.001)
            assert np.allclose(bake("rough"),.24,atol=.001)
        before = len(mat.spp_layers)
        assert bpy.ops.spp.finish(kind="DENIM",mode="REPLACE")=={"FINISHED"}
        assert graph.selected(mat).finish_tile
        assert surface.apply_finish(key,"REPLACE")=={"FINISHED"}
        assert len(mat.spp_layers)==before and not graph.selected(mat).finish_tile
        for mode in ("PAINT","MASKED"):
            assert surface.apply_finish(key,mode)=={"FINISHED"}
            layer = graph.selected(mat)
            image = layer.mask if mode=="MASKED" else layer.coverage
            assert image and image==ctx.tool_settings.image_paint.canvas
            assert ctx.mode=="PAINT_TEXTURE"
            assert bpy.ops.spp.edit(action="EXIT")=={"FINISHED"}
        if args:
            paths = sorted(p for folder in args for p in (root/folder).glob("*.sppr"))
            brushes,mats,issues,kinds = batch(paths)
            for m in mats:
                config = check(m)
                expected[m.name] = config
                assert surface.apply_finish(material_preset.key(m),"FILL")=={"FINISHED"}
                layer = graph.selected(mat)
                for k,value in config["channels"].items():
                    assert np.allclose(getattr(layer,k),value,atol=.0001),k
                if config["detail"]:
                    assert layer.finish==config["detail"]["kind"] and layer.finish_tile.packed_file
            assert len(kinds)<=len(particle_styles.PRESETS)
    path = str(tmp/"preset.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    bpy.ops.wm.open_mainfile(filepath=path)
    assert {m.name:check(m) for m in material_preset.assets()}==expected
    asset = next(b for b in bpy.data.brushes if b.name.endswith("Fracture"))
    assert particle_shelf.local(asset)["kind"]=="WEB"
    for raw in ("{}",'{"channels":{"metal":1e309}}','{"channels":{"rough":null}}'):
        item = next(material_preset.assets())
        item["spp_fill_recipe"] = raw
        try:
            material_preset.recipe(item)
        except ValueError:
            continue
        raise AssertionError(raw)
addon.unregister()
print("PASS mixed tools, local particle settings, material shelf, masks, painting, persistence and validation")
