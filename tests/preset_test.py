"""Standalone Painter .sppr brush data, bulk import, shelf filters and save/reload."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root),str(root/"tests")]
import io_scene_spp as addon
from io_scene_spp import (brush_panel, brush_pad, graph, interaction, palette, preset_import,
                          preset_read, projection, shapes, tip_stack, tools, workspace)
from preset_fixture import alpha, preset

addon.register()
ctx = bpy.context
wm = ctx.window_manager
ctx.preferences.filepaths.save_version = 0
args = sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []


def bulk(paths):
    assert paths
    start = time.perf_counter()
    found,created,skipped = preset_import.load(paths,256)
    print("Batch",len(paths),"files",len(found),"read",created,"created",dict(skipped),
          "seconds",round(time.perf_counter()-start,3),flush=True)
    assert found and len(found)+sum(skipped.values())==len(paths)
    assert all(item.asset_data and item.mask_texture.image.packed_file for item in found)
    assert all(len(preset_import.preview(item))==preset_import.SIDE**2 for item in found)
    again,added,issues = preset_import.load(paths,256)
    assert again==found and not added and issues==skipped
    return [(item.name,item["spp_preset_id"]) for item in found]


with TemporaryDirectory(dir=root/"work") as td:
    tmp = Path(td)
    one = preset(tmp/"Fine strands.sppr",bitmap=True)
    two = preset(tmp/"Soft spots.sppr",shape="watercolor",version=0)
    three = preset(tmp/"Wet blend.sppr",smear=True)
    four = preset(tmp/"Legacy tip.sppr",bitmap=True,legacy=True,version=0)
    five = preset(tmp/"Falling.sppr",particle=True)
    six = preset(tmp/"Other.sppr",shape="unavailable_tool_name")
    broken = tmp/"Broken.sppr"
    broken.write_bytes(b"incomplete")
    a = preset_read.read(one)
    assert a.kind=="STAMP" and np.allclose(a.tip(256),alpha())
    assert np.allclose(preset_read.read(four).bitmap,alpha())
    assert preset_read.read(two).tip(256).shape==(256,256)
    assert abs(a.settings["min_flow"]-.25)<1.e-6
    assert bpy.ops.import_scene.painter_brushes(directory=str(tmp),files=[
        {"name":f.name} for f in (two,three,four,five,six,broken)])=={"FINISHED"}
    assert wm.spp_brush_category=="IMPORTED"
    assert len(palette.entries(ctx,{},"BRUSH"))==3
    assert bpy.ops.spp.new_material()=={"FINISHED"}
    mat = ctx.active_object.active_material
    mat.spp_size = "256"
    with workspace.override(ctx,workspace.viewport(ctx)):
        assert bpy.ops.import_scene.painter_brushes(filepath=str(one))=={"FINISHED"}
        settings = ctx.tool_settings.image_paint
        assert settings.canvas and ctx.mode=="PAINT_TEXTURE"
        draw = settings.brush
        assert draw.name.endswith("Fine strands"),draw.name
        assert draw.size==36 and draw.spacing==22 and draw.use_pressure_size and draw.use_pressure_strength
        assert np.isclose(draw.strength,.8*.67)
        assert np.allclose(projection.rgba(draw.mask_texture.image)[:,:,0],alpha())
        assert draw["spp_preset_bitmap"]
        preview = brush_panel.sample(ctx,draw,())
        assert len(preview.bitmap)==preset_import.SIDE**2
        assert brush_pad.texture(preview)[:,:,3].max()>.1
        wm.spp_brush_search = "STRAND bitmap"
        cards = palette.entries(ctx,{},"BRUSH")
        assert len(cards)==1 and cards[0][3]
        assert palette.preview(*cards[0][1]).shape==(96,96,4)
        wm.spp_brush_search = "Smudge"
        smudge = palette.entries(ctx,{},"BRUSH")
        assert len(smudge)==1
        _,tab,name = smudge[0][2]
        assert bpy.ops.spp.shelf_asset(tab=tab,key=name)=={"FINISHED"}
        assert tools.mode(ctx)=="SMEAR" and settings.brush.name==name
        assert ctx.scene.spp_paint.draw_brush==draw
        assert bpy.ops.spp.shelf_asset(tab="LOCAL",key=draw.name)=={"FINISHED"}
        assert tools.mode(ctx)=="PAINT" and settings.brush==draw
        assert bpy.ops.spp.brush_save(name="My strands")=={"FINISHED"}
        assert "spp_preset_id" not in settings.brush
        assert preset_import.preview(settings.brush)==preset_import.preview(draw)
        assert wm.spp_brush_search=="" and wm.spp_brush_category=="ALL"
        wm.spp_brush_category="STARTER"
        assert len(palette.entries(ctx,{},"BRUSH"))==len(shapes.TIPS)
        wm.spp_brush_search="avatar"
        assert len(palette.entries(ctx,{},"BRUSH"))>=4
        wm.spp_brush_category="SAVED"
        wm.spp_brush_search=""
        assert len(palette.entries(ctx,{},"BRUSH"))==1
        assert bpy.ops.spp.edit(action="EXIT")=={"FINISHED"}
    saved = bulk([one,two,three,four,five,six,broken])
    if args:
        paths = sorted(p for folder in args for p in (root/folder).glob("*.sppr"))
        saved += bulk(paths)
    scene = str(tmp/"local-brushes.blend")
    bpy.ops.wm.save_as_mainfile(filepath=scene)
    bpy.ops.wm.open_mainfile(filepath=scene)
    for name,token in saved:
        b = bpy.data.brushes[name]
        assert b["spp_preset_id"]==token and b.asset_data and b.mask_texture.image.packed_file
        assert len(preset_import.preview(b))==preset_import.SIDE**2

addon.unregister()
print("PASS Painter preset import, saved tips, filters, brush selection, smudge and reload",len(saved))
