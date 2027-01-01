"""Headless integration test. Keep your project copies under ignored samples/."""
import sys
from pathlib import Path

import bpy

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph

addon.register()
files=sorted((root/"samples").glob("*.spp"))
if not files:
    raise RuntimeError("Put at least one local .spp copy in samples/ first")
for path in files:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version=0
    assert bpy.ops.import_scene.painter_spp(filepath=str(path),size="256")=={"FINISHED"}
    obj=bpy.context.active_object
    assert len(obj.data.polygons)>0 and len(obj.data.uv_layers)>0
    for m in obj.data.materials:
        assert m.spp_report and m.spp_ready
        for flag in graph.CHANNELS:
            image=graph.get_image(m,flag)
            if image:
                assert image.packed_file and max(image.size)<=256
    mat=obj.active_material
    assert bpy.ops.spp.edit(action="FILL")=={"FINISHED"}
    layer=graph.selected(mat)
    layer.use_rough=True
    layer.rough=.25
    layer.blend="MULTIPLY"
    layer.opacity=.75
    assert bpy.ops.spp.edit(action="MASK_BLACK")=={"FINISHED"}
    layer.mask.pixels[:4]=[1,1,1,1]
    layer.mask.update()
    mat.spp_preview=True
    out=mat.node_tree.nodes["SPP Output"].inputs["Surface"]
    assert out.links[0].from_node.type=="EMISSION"
    mat.spp_preview=False
    assert out.links[0].from_node.type=="BSDF_PRINCIPLED"
    assert bpy.ops.spp.edit(action="PAINT")=={"FINISHED"}
    paint=graph.selected(mat).paint
    paint.pixels[4:8]=[1,0,0,1]
    paint.update()
    file=str(root/"work"/"sample-roundtrip.blend")
    bpy.ops.wm.save_as_mainfile(filepath=file,check_existing=False)
    bpy.ops.wm.open_mainfile(filepath=file)
    mat=bpy.context.active_object.active_material
    assert mat.spp_layers[1].mask.pixels[0]>.99
    assert mat.spp_layers[0].paint.pixels[4]>.99
    assert mat.spp_layers[0].paint.pixels[3]<.01
    assert mat.spp_layers[1].rough==.25
    print("PASS",path.name,flush=True)
addon.unregister()
