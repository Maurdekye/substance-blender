"""The original shelf works offline, including repeat brush and stamp selection."""
from pathlib import Path
import sys
import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
import io_scene_spp as addon
from io_scene_spp import palette, shapes, graph, workspace

addon.register()
ctx = bpy.context
area = workspace.viewport(ctx)
with workspace.override(ctx, area):
    assert bpy.ops.spp.new_material() == {"FINISHED"}
    mat = ctx.active_object.active_material
    mat.spp_size = "256"
    assert bpy.ops.spp.add(kind="PAINT") == {"FINISHED"}
    settings = ctx.tool_settings.image_paint
    canvas = settings.canvas
    unique = set()
    for tab, sources, kind in [("BRUSH",shapes.TIPS,"tip"), ("STENCIL",shapes.STAMPS,"shape"),
                               ("IMAGE",shapes.PATCHES,"patch")]:
        cards = palette.entries(ctx,{},tab)
        assert {a[2] for _,_,a,_,_ in cards} == set(sources)
        for key in sources:
            pixels = palette.preview(kind,key)
            assert pixels.shape == (112,112,4) and np.isfinite(pixels).all()
            assert pixels.min() >= -1.e-5 and pixels.max() <= 1.00001, (key,pixels.max())
            assert pixels[:,:,3].max() > .2 and (pixels[:,:,3] < .1).any(), key
            unique.add(pixels.tobytes())
            assert bpy.ops.spp.shelf_asset(tab=tab,key=key) == {"FINISHED"}
            assert settings.canvas == canvas
            if tab == "IMAGE":
                assert mat.spp_stamp == palette.patch(key) and mat.spp_stamp.packed_file
            else:
                brush = settings.brush
                assert brush.mask_texture.image.packed_file
                assert brush.mask_texture_slot.mask_map_mode == ("STENCIL" if tab == "STENCIL" else "VIEW_PLANE")
                assert bpy.ops.spp.shelf_asset(tab=tab,key=key) == {"FINISHED"}
                assert brush == settings.brush
    assert len(unique) == len(shapes.TIPS)+len(shapes.STAMPS)+len(shapes.PATCHES)
    custom = graph.make_image("Personal stamp",256,.75)
    custom["_spp_user_stamp"] = True
    mat.spp_stamp = custom
    assert list(palette.sources(mat)) == [custom]
    assert palette.user_image(mat,str(custom.session_uid)) == custom
    assert bpy.ops.spp.edit(action="EXIT") == {"FINISHED"}
addon.unregister()
print("PASS original shelf previews, local brush reuse and packed stencil and decal artwork",len(unique))
