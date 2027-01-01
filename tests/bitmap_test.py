from pathlib import Path
import sys
import bpy
import numpy as np
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import projection,graph
addon.register()
files=sorted((root/'samples').glob('*.spp'))
assert files,"Add local projects to samples/"
for path in files:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.import_scene.painter_spp(filepath=str(path),size="256")
    ob=bpy.context.active_object
    inputs=[(idx,j,k,ref.role,ref.image) for idx,m in enumerate(ob.data.materials)
            for j,row in enumerate(m.spp_source) for k,ref in enumerate(row.inputs)]
    print(path.name,len(inputs),len(set(d[-1] for d in inputs)),ob.active_material.spp_report.as_string().splitlines()[-2:],flush=True)
    if not inputs:continue
    tested=set()
    for idx,j,k,role,im in inputs:
        assert im.packed_file
        if im in tested:continue
        tested.add(im)
        assert max(im.size)<=256
        ob.active_material_index=idx
        mat=ob.active_material
        mat.spp_source_index=j
        assert bpy.ops.spp.bitmap(action="STAMP",index=k)=={"FINISHED"}
        assert mat.spp_stamp==im
        before=projection.rgba(im).copy()
        assert bpy.ops.spp.bitmap(action="LAYER",index=k)=={"FINISHED"}
        layer=graph.selected(mat)
        copy=layer.mask or layer.paint
        assert copy and copy!=im and copy.packed_file
        copy.pixels[:4]=[1,0,0,1]
        copy.update()
        assert np.array_equal(projection.rgba(im),before)
    fp=str(root/'work'/'resources.blend')
    bpy.ops.wm.save_as_mainfile(filepath=fp,check_existing=False)
    bpy.ops.wm.open_mainfile(filepath=fp)
    mat=bpy.context.active_object.active_material
    assert mat.spp_source[j].inputs[k].image.packed_file
    assert np.array_equal(projection.rgba(mat.spp_source[j].inputs[k].image),before)
    print("PASS",path.name,flush=True)
addon.unregister()
