"""Compare each reconstructed channel to a project's packed saved maps on occupied UVs.

Use trusted copies in samples/. Optional --dump writes private numeric image data
to a fresh folder inside work/ for local debugging. It must stay out of Git.
"""
from pathlib import Path
import sys
from hashlib import sha256

import bpy
import numpy as np

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import exporter, graph, projection, region_raster

addon.register()
args=sys.argv[sys.argv.index("--")+1:]
use_saved="--saved-inputs" in args
if use_saved:
    args.remove("--saved-inputs")
correct="--correct" in args
if correct:
    args.remove("--correct")
dump=None
if "--dump" in args:
    args.remove("--dump")
    from tempfile import mkdtemp
    dump=Path(mkdtemp(prefix="measure-",dir=root/"work"))
    print("DUMP",dump.name,flush=True)
if not args:
    args = ["samples"]


def digest(path):
    h = sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(2**20),b""):h.update(block)
    return h.digest()
files = []
seen = set()
for folder in args:
    for f in sorted((root/folder).glob("*.spp")):
        k = digest(f)
        if k not in seen:
            seen.add(k)
            files.append(f)
assert files,"Add your own .spp copies under samples/"
size=256
axis=(np.arange(size)+.5)/size
coords=np.stack(np.meshgrid(axis,axis),axis=2).reshape(-1,2)
errors = {}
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
        if not use_saved:
            # Measure actual reconstruction without counting a recovered
            # stored input as evidence that a generator was reproduced.
            for row in mat.spp_source:
                if "saved_flags" in row:
                    del row["saved_flags"]
        assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
        if use_saved:
            for layer in mat.spp_layers:
                for key,_ in entries:
                    image = layer.paint if key=="color" else getattr(layer,"map_"+key)
                    if image and image.get("spp_saved_source"):
                        print("RESTORED_INPUT",n,j,key,image["spp_saved_source"],flush=True)
        areas = region_raster.masks(projection.geometry(obj.data,j)[1],size)>0
        if not areas.any():
            continue
        data={"occupied":areas}
        for key,cache in entries:
            a=projection.rgba(cache)
            if a.shape[:2]!=(size,size):
                a=projection.sample(a,coords).reshape(size,size,4)
            data["saved_"+key]=a[:,:,:3] if key in ("color","glow","normal") else a[:,:,0]
        for mode in (("rebuilt","reference","matched") if correct else ("rebuilt",)):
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
                        errors.setdefault(key,[]).append(float(change.mean()))
                        if dump:
                            data[mode+"_"+key]=result.copy()
        if dump:
            np.savez(dump/f"set-{n}-{j}.npz",**data)
        evaluated+=len(entries)
    print("PASS",n,evaluated,flush=True)
addon.unregister()
for key in sorted(errors):
    print("MAE",key,"maps",len(errors[key]),"mean",round(float(np.mean(errors[key])),6),
          "max",round(max(errors[key]),6))
print("PASS measured",sum(map(len,errors.values())),"saved maps across",len(files),"projects")
