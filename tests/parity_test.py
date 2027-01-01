"""Compare each reconstructed channel to a project's packed saved maps on occupied UVs.

Use trusted copies in samples/. Optional --dump writes private numeric image data
to a fresh folder inside work/ for local debugging. It must stay out of Git.
"""
from pathlib import Path
import sys
import bpy
import numpy as np

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph,projection,exporter

addon.register()
args=sys.argv[sys.argv.index("--")+1:]
correct="--correct" in args
if correct:
    args.remove("--correct")
dump=None
if "--dump" in args:
    args.remove("--dump")
    from tempfile import mkdtemp
    dump=Path(mkdtemp(prefix="measure-",dir=root/"work"))
    print("DUMP",dump.name,flush=True)
files=[p for p in sorted((root/"samples").glob("*.spp")) if not args or p.stem in args]
assert files,"Add your own .spp copies under samples/"
size=256
axis=(np.arange(size)+.5)/size
coords=np.stack(np.meshgrid(axis,axis),axis=2).reshape(-1,2)
for n,path in enumerate(files):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert bpy.ops.import_scene.painter_spp(filepath=str(path),size=str(size))=={"FINISHED"}
    obj=bpy.context.active_object
    evaluated=0
    for j,mat in enumerate(obj.data.materials):
        entries=[(key,graph.get_image(mat,flag)) for key,_,flag,*_ in graph.CHANNEL_INFO
                 if graph.get_image(mat,flag)]
        if not entries or not mat.spp_source:
            continue
        obj.active_material_index=j
        mat.spp_rebuild_size=str(size)
        assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
        areas=np.zeros((size,size),bool)
        for tri in projection.geometry(obj.data,j)[1]:
            for y,x,_ in projection.fragments(tri,size):
                areas[y,x]=True
        if not areas.any():
            continue
        data={"occupied":areas}
        for key,cache in entries:
            a=projection.rgba(cache)
            if a.shape[:2]!=(size,size):
                a=projection.sample(a,coords).reshape(size,size,4)
            data["saved_"+key]=a[:,:,:3] if key in ("color","glow","normal") else a[:,:,0]
        for mode in (("rebuilt","reference","matched") if correct else ("rebuilt","reference")):
            mat.spp_layers[0].visible=mode!="reference"
            if mode=="matched":
                assert bpy.ops.spp.match_channels()=={"FINISHED"}
            with exporter.baker(bpy.context,mat,size) as read:
                for key,cache in entries:
                    result=read(key)
                    if key!="height":
                        result=result.clip(0,1)
                    saved=data["saved_"+key]
                    change=np.abs(saved[areas]-result[areas])
                    assert np.isfinite(change).all(),key
                    print("ERROR_MEASURE",n,j,key,mode,len(change),
                          *[round(float(v),7) for v in (change.mean(),np.percentile(change,95),
                          saved[areas].mean(),result[areas].mean(),saved[areas].std(),
                          result[areas].std())],flush=True)
                    if mode in {"reference","matched"}:
                        assert change.mean()<.015,("Saved map changed",key,change.mean())
                    if mode=="rebuilt":
                        data[mode+"_"+key]=result.copy()
        if dump:
            np.savez(dump/f"set-{n}-{j}.npz",**data)
        evaluated+=len(entries)
    print("PASS",path.name,evaluated,flush=True)
addon.unregister()
