"""Browse stacks with no assigned mesh and try a copy without changing slots."""
from pathlib import Path
import sys
import bpy
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph
from io_scene_spp.project import load,open_project,walk

addon.register()
args=sys.argv[sys.argv.index("--")+1:]
files=[p for p in sorted((root/"samples").glob("*.spp")) if not args or p.stem in args]
assert files,"Add projects under samples/"
for path in files:
    with open_project(path) as f:
        project=load(f)
        live={m.uid for m in project.materials}
        counts={str(uid):sum(len(list(walk(s["stack"]["items"]))) for s in data["stacks"])
                for uid,data in project.sets.items() if uid not in live}
        del project
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version=0
    assert bpy.ops.import_scene.painter_spp(filepath=str(path),size="256")=={"FINISHED"}
    ob=bpy.context.object
    mat=ob.active_material
    report=mat.spp_report
    assert {r.uid:len(r.spp_source) for r in report.spp_unassigned}==counts
    mat.spp_rebuild_size="256"
    assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
    anchor_count=sum("Anchor snapshot" in l.note for l in mat.spp_layers)
    fp=str(root/"work"/"other.blend")
    bpy.ops.wm.save_as_mainfile(filepath=fp,check_existing=False)
    bpy.ops.wm.open_mainfile(filepath=fp)
    ob=bpy.context.object
    slots=list(ob.data.materials)
    mat=ob.active_material
    report=mat.spp_report
    assert {r.uid:len(r.spp_source) for r in report.spp_unassigned}==counts
    assert all(ref.image.packed_file for spare in report.spp_unassigned for row in spare.spp_source for ref in row.inputs)
    for i,spare in enumerate(report.spp_unassigned):
        if not spare.spp_source:
            continue
        report.spp_unassigned_index=i
        assert bpy.ops.spp.copy_unassigned()=={"FINISHED"}
        layer=graph.selected(mat)
        assert not layer.visible and layer.folder and layer.source=="OTHER"
        assert list(ob.data.materials)==slots
        assert mat.spp_layers[len(spare.spp_source)+1].source=="REBUILD"
        notes=sum("Levels approximation" in l.note for l in mat.spp_layers)
        print("COPIED",i,len(spare.spp_source),notes,flush=True)
        assert bpy.ops.spp.discard_folder()=={"FINISHED"}
        assert mat.spp_layers[0].source=="REBUILD" and list(ob.data.materials)==slots
    print("PASS",path.name,len(counts),sum(counts.values()),anchor_count,flush=True)
addon.unregister()
