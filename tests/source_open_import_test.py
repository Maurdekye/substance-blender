"""Open an original mask or layer in each source stack and compare the saved maps."""
from hashlib import sha256
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import detail,exporter,graph,projection,rebuild,region_raster,source_view,project,spp_plan

def digest(path):
    h = sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(2**20),b""):
            h.update(block)
    return h.digest()


def outline(path):
    with project.open_project(path) as archive:
        data = project.load(archive)
        return {uid:[(depth,str(row["uid"]),row.get("enabled",True))
                     for stack in doc["stacks"] for depth,row in project.walk(stack["stack"]["items"])]
                for uid,doc in data.sets.items()}


def check_copy(path,obj,original):
    choice = None
    for slot,mat in enumerate(obj.data.materials):
        if not mat or mat.get("spp_tile_count",0)>1:
            continue
        rows = [(i,l) for i,l in enumerate(mat.spp_layers) if l.get("spp_origin")
                and l.visible==mat.spp_source[l.original_index].enabled]
        if not rows:
            continue
        index,layer = next(((i,l) for i,l in rows if l.visible),rows[0])
        group = next(l for l in mat.spp_layers if l.source=="REBUILD")
        rank = (bool(list(detail.candidates(mat,group))),layer.visible)
        if not choice or rank>choice[0]:
            choice = rank,slot,index
    assert choice,"Need an editable layer belonging to a single tile"
    rank,slot,index = choice
    obj.active_material_index = slot
    mat = obj.active_material
    group = next(l for l in mat.spp_layers if l.source=="REBUILD")
    if rank[0]:
        assert detail.preview_mode(group,True)=="AUTO"
        assert spp_plan.check([mat]).preview
        key = next(detail.candidates(mat,group))[0]
        setattr(group,detail.strength(key),.5)
        assert spp_plan.check([mat]).combined and detail.preview_mode(group)=="CUSTOM"
        setattr(group,detail.strength(key),1.)
        assert detail.preview_mode(group,True)=="AUTO"
    layer = mat.spp_layers[index]
    uid = int(mat.spp_uid)
    origin = layer["spp_origin"]
    with TemporaryDirectory() as folder:
        raw = Path(folder)/"untouched.spp"
        assert bpy.ops.export_scene.painter_spp(filepath=str(raw),size="256",all_sets=False)=={"FINISHED"}
        assert digest(raw)==original,"Opening the source should preserve a byte-identical copy"
        expected = outline(path)
        row = next(i for i,(_,key,_) in enumerate(expected[uid]) if key==origin)
        depth,key,on = expected[uid][row]
        assert layer.visible==on
        layer.visible = not on
        expected[uid][row] = depth,key,not on
        dest = Path(folder)/"visibility.spp"
        assert bpy.ops.export_scene.painter_spp(filepath=str(dest),size="256",all_sets=False)=={"FINISHED"}
        assert outline(dest)==expected,"Visibility edit, layer identities or nesting changed"
        assert digest(path)==original
        print("COPY identical, visibility edit preserved",uid,origin,flush=True)


addon.register()
folders = sys.argv[sys.argv.index("--")+1:] or ["samples"]
seen = set()
size = 256
axis = (np.arange(size)+.5)/size
coords = np.stack(np.meshgrid(axis,axis),axis=2).reshape(-1,2)
total = masks = compared = 0
worst = 0.
for folder in folders:
    for path in sorted((root/folder).glob("*.spp")):
        original = digest(path)
        if original in seen:
            continue
        seen.add(original)
        print("Checking project",len(seen),flush=True)
        bpy.ops.wm.read_factory_settings(use_empty=True)
        assert bpy.ops.import_scene.painter_spp(filepath=str(path),size=str(size))=={"FINISHED"}
        obj = bpy.context.active_object
        count = 0
        for slot,mat,existing in rebuild.sets_on_object(obj):
            assert not existing
            obj.active_material_index = slot
            mat.spp_rebuild_size = str(size)
            before = len(mat.spp_layers)
            visible = source_view.entries({},mat)
            assert visible[0]==-1 and len(visible)>1
            indices = [-entry-2 for entry in visible[1:]]
            index = next((i for i in indices if mat.spp_source[i].masked),indices[0])
            masked = mat.spp_source[index].masked
            assert bpy.ops.spp.open_original(index=index,part="MASK" if masked else "CONTENT",
                                             preview=masked)=={"FINISHED"}
            assert not source_view.entries({},mat)
            layer = graph.selected(mat)
            assert layer.original_index==index and layer.source=="RECOVERED"
            if masked:
                assert layer.mask and mat.spp_target=="MASK"
                masks += 1
            if bpy.context.mode=="PAINT_TEXTURE":
                addon.ui.end_paint(bpy.context)
            assert bpy.ops.spp.target(index=before,part="CONTENT",paint=False)=={"FINISHED"}
            group = mat.spp_layers[before]
            assert group.source=="REBUILD"
            maps = [(k,graph.get_image(mat,f)) for k,_,f,*_ in graph.CHANNEL_INFO
                    if graph.get_image(mat,f)]
            assert all(done for _,_,done in detail.candidates(mat,group))
            count += 1
            if not maps:
                continue
            occupied = region_raster.masks(projection.geometry(obj.data,slot)[1],size)>0
            if not occupied.any():
                continue
            with exporter.baker(bpy.context,mat,size) as read:
                for key,image in maps:
                    data = projection.rgba(image)
                    if data.shape[:2]!=(size,size):
                        data = projection.sample(data,coords).reshape(size,size,4)
                    saved = data[:,:,:3] if key in {"color","normal","glow"} else data[:,:,0]
                    actual = read(key)
                    if key!="height":
                        actual = actual.clip(0,1)
                    error = np.abs(actual[occupied]-saved[occupied])
                    assert np.isfinite(error).all() and error.mean()<.015,(slot,key,error.mean())
                    worst = max(worst,float(error.mean()))
                    compared += 1
        print("STACKS",count,"compared",compared,"worst",worst,flush=True)
        check_copy(path,obj,original)
        total += count

assert seen and total,"Add .spp copies in the supplied folders"
addon.unregister()
print("PASS open originals",total,"stacks",masks,"masks",compared,"channel comparisons",
      len(seen),"projects. Worst channel mean",worst)
