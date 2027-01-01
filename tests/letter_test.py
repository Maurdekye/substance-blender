"""Typeset fresh assets and verify they remain usable after scene save and reload."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import letters, thumbs, palette, projection, tip_stack, workspace

addon.register()
ctx = bpy.context
ctx.preferences.filepaths.save_version = 0

def check(name):
    im = bpy.data.images[name]
    pixels = projection.rgba(im)
    assert im.packed_file and pixels[:,:,3].max()>.99 and pixels[:,:,3].min()==0
    assert im.size[0]>im.size[1] and im.size[0]<=512
    assert letters.values(im)["value"]=="Pilot 86\nWings"
    key = thumbs.asset_key(im)
    assert key[0]=="graphic"
    preview = thumbs.graphic(*key[1])
    rows,cols = np.where(preview[:,:,3]>.2)
    rr,cc = np.where(pixels[:,:,3]>.2)
    assert abs(np.ptp(cols)/np.ptp(rows)-np.ptp(cc)/np.ptp(rr))<.08
    assert not np.any(preview[:2]) and not np.any(preview[-2:])
    assert np.all(preview[:,:,:3]<=preview[:,:,3:])
    return pixels


with TemporaryDirectory(dir=root/"work") as td:
    assert bpy.ops.spp.new_material()=={"FINISHED"}
    mat = ctx.active_object.active_material
    mat.spp_size = "256"
    with workspace.override(ctx,workspace.viewport(ctx)):
        for align in ("LEFT","RIGHT","CENTER"):
            assert bpy.ops.spp.lettering(use="IMAGE",value="Pilot 86\\nWings",align=align,
                       color=(.9,.25,.125),side="512",place=False)=={"FINISHED"}
        name = mat.spp_stamp.name
        pixels = check(name)
        mask = pixels[:,:,3]>.99
        assert np.max(np.abs(pixels[mask,:3]-(.9,.25,.125)))<.008
        for text in ("","   ","a"*257,"\n".join("123456789")):
            try:
                letters.plain(text)
            except ValueError:
                pass
            else:
                raise AssertionError("Unexpected valid text")
        assert bpy.ops.spp.lettering(use="BRUSH",value="HELLO",side="256")=={"FINISHED"}
        settings = ctx.tool_settings.image_paint
        b = settings.brush
        assert "spp_preset_id" not in b and letters.values(b)["value"]=="HELLO"
        assert tuple(b.mask_texture.image.size)==(256,256)
        brush_name = b.name
        assert bpy.ops.spp.lettering(use="STENCIL",value="A",side="256")=={"FINISHED"}
        assert tip_stack.screen(settings.brush)
        assert settings.brush.mask_texture_slot.mask_map_mode=="STENCIL"
        assert letters.values(mat.spp_stamp)["value"]=="A"
        assert any(card[2][1]=="IMAGE_FILE" for card in palette.entries(ctx,{},"IMAGE"))
        assert bpy.ops.spp.edit(action="EXIT")=={"FINISHED"}
    path = str(Path(td)/"letters.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    bpy.ops.wm.open_mainfile(filepath=path)
    assert letters.values(bpy.data.brushes[brush_name])["value"]=="HELLO"
    assert np.allclose(check(name),pixels,atol=.004)
addon.unregister()
print("PASS lettering, alpha, color, brushes, stencils, assets and .blend reload")
