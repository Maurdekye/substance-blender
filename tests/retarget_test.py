"""Replay a recorded stack against an avatar shifted away from its saved pose."""
import sys
from pathlib import Path
import bpy
import numpy as np
from mathutils import Matrix

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph,projection

addon.register()
args=sys.argv[sys.argv.index("--")+1:]
files=[p for p in sorted((root/"samples").glob("*.spp")) if not args or p.stem in args]
assert files,"Add a project with paint or masks to samples/"
tested=0
for path in files:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version=0
    load=bpy.ops.import_scene.painter_spp
    assert load(filepath=str(path),size="256")=={"FINISHED"}
    obj=bpy.context.active_object
    options=[i for i,m in enumerate(obj.data.materials) if graph.get_image(m,1) and
             any(row.paint_ops or row.mask_ops for row in m.spp_source)]
    if not options:
        continue
    idx=options[0]
    obj.active_material_index=idx
    mat=obj.active_material
    mat.spp_rebuild_size="256"
    assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
    expected=[projection.rgba(im) for l in mat.spp_layers for im in (l.paint,l.mask) if im]
    mesh=obj.data
    mesh.transform(Matrix.Translation((10.,20.,30.)))
    mesh.update()
    original=mesh.vertices[0].co.copy()
    assert load(filepath=str(path),size="256",target="MATCH")=={"FINISHED"}
    obj.active_material_index=idx
    mat=obj.active_material
    assert mat.spp_recording and mat.spp_recording!=mesh and len(bpy.context.scene.objects)==1
    assert mesh.vertices[0].co==original and not mat.spp_recording.materials
    mat.spp_rebuild_size="256"
    file=str(root/"work"/"retarget.blend")
    bpy.ops.wm.save_as_mainfile(filepath=file,check_existing=False)
    bpy.ops.wm.open_mainfile(filepath=file)
    mat=bpy.context.object.active_material
    assert mat.spp_recording and bpy.ops.spp.rebuild_stack()=={"FINISHED"}
    actual=[projection.rgba(im) for l in mat.spp_layers for im in (l.paint,l.mask) if im]
    assert len(actual)==len(expected)
    for a,b in zip(actual,expected):
        assert np.array_equal(a,b)
    colors=0
    for i,row in enumerate(mat.spp_source):
        if row.swatches:
            mat.spp_source_index=i
            assert bpy.ops.spp.source_color(index=0)=={"FINISHED"}
            layer=graph.selected(mat)
            assert np.allclose(layer.color,row.swatches[0].color) and layer.mask
            assert projection.rgba(layer.mask)[:,:,:3].max()==0
            colors=len(row.swatches)
            break
    print("PASS",path.name,len(actual),"images",colors,"swatches",flush=True)
    tested+=1
assert tested,"Need a material with recorded paint strokes or masks and a saved base color"
addon.unregister()
