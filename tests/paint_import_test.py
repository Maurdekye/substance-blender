"""Rebuild the available paint in a private project copy as editable color runs."""
from pathlib import Path
import sys,bpy,numpy as np
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph,paint_history,folders,exporter,projection

addon.register()
args=sys.argv[sys.argv.index("--")+1:]
files=[p for p in sorted((root/"samples").glob("*.spp")) if not args or p.stem in args]
assert files,"Put your own project copies in samples/"
def bake(mat):
    with exporter.baker(bpy.context,mat,256) as read:
        return read("color").copy()

def summary(mat):
    return [(l.name,l.depth,l.visible,l.source,bool(l.coverage),bool(l.mask)) for l in mat.spp_layers]

for n,path in enumerate(files):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert bpy.ops.import_scene.painter_spp(filepath=str(path),size="256")=={"FINISHED"}
    obj=bpy.context.active_object
    stats=[]
    count=paints=erasers=skipped=0
    for j,mat in enumerate(obj.data.materials):
        if not any(row.paint_ops for row in mat.spp_source):
            continue
        obj.active_material_index=j
        mat.spp_rebuild_size="256"
        assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
        stack=mat.spp_layers
        todo=[i for i,l in enumerate(stack) if paint_history.source(l)]
        if not todo:
            continue
        old=bake(mat)
        for i in reversed(todo):
            mat.spp_index=i
            name=stack[i].name
            before=stack[i].paint
            assert paint_history.source(stack[i]).paint_breaks
            changed,dropped=paint_history.unpack(obj,stack[i])
            skipped+=dropped
            assert stack[i].folder and stack[i].source=="PAINT_HISTORY"
            end=folders.end(stack,i)
            assert end-i-1==changed and not stack[end].visible and stack[end].paint==before
            assert stack[end].name==name
            for child in stack[i+1:end]:
                if child.folder:
                    assert child.mask and child.invert and child.mask.packed_file
                    erasers+=1
                else:
                    assert child.coverage and child.coverage.packed_file
                    paints+=1
            count+=1
        new=bake(mat)
        diff=float(np.abs(new-old).mean()*255)
        print("SPLIT",j,len(todo),round(diff,5),flush=True)
        assert diff<5,"Check composition before accepting the split"
        stats.append((j,summary(mat),diff))
    if count:
        scene_path=str(root/"work"/f"paint-history-{n}.blend")
        bpy.ops.wm.save_as_mainfile(filepath=scene_path,check_existing=False)
        bpy.ops.wm.open_mainfile(filepath=scene_path)
        for j,rows,diff in stats:
            mat=bpy.context.active_object.data.materials[j]
            assert rows==summary(mat)
            for l in mat.spp_layers:
                if l.coverage:
                    assert l.coverage.packed_file and projection.rgba(l.coverage)[:,:,0].max()>0
    print("PASS",path.name,count,paints,erasers,skipped,flush=True)
addon.unregister()
