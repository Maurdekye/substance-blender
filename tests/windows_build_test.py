"""Exercise a trusted Windows x64 release ZIP and compare both import paths.

Use a clean Blender background process. Inputs are the *portable* add-on ZIP
and, optionally, folders of your own .spp copies. Build both ZIPs first.
"""
from hashlib import sha256
from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory
from time import perf_counter,thread_time
from zipfile import ZipFile

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/"native"))
from package_windows import verify

if not bpy.app.background or bpy.data.filepath or "io_scene_spp" in sys.modules:
    raise RuntimeError("Use a new factory-startup Blender background process")
args = sys.argv[sys.argv.index("--")+1:]
portable = Path(args[0]).resolve(strict=True)
windows = portable.with_name(portable.stem+"-windows-x64.zip")
verify(portable,windows)


def signature():
    geometry = sorted((len(o.data.vertices),len(o.data.polygons),len(o.material_slots))
                      for o in bpy.data.objects if o.type=="MESH")
    images = []
    for canvas in bpy.data.images:
        if not canvas.has_data or canvas.type!="IMAGE":
            continue
        a = np.empty(len(canvas.pixels),np.float32)
        canvas.pixels.foreach_get(a)
        images.append((tuple(canvas.size),sha256(a).digest()))
    return geometry,len(bpy.data.materials),sorted(images)


def projects(folders):
    seen = set()
    for folder in folders:
        for item in sorted(Path(folder).glob("*.spp")):
            h = sha256()
            with item.open("rb") as handle:
                while block:=handle.read(1024*1024):
                    h.update(block)
            if h.digest() not in seen:
                seen.add(h.digest())
                yield item.resolve()


def paired_strokes(fast,stats):
    """Compare the raw RGBA arrays before matching to any saved texture."""
    from io_scene_spp import rebuild, replay, ui
    from unittest.mock import patch
    obj = bpy.context.active_object
    digest = fast.DIGEST
    assert digest
    original = replay.replay
    targets = {}

    def paired(target,*args,**kwargs):
        idx = stats["calls"]
        stats["calls"] += 1
        if target not in targets:
            # Matching geometry and an independent UV, projection and raster cache.
            targets[target] = replay.Target(obj,recorded=True)
        results = [None,None]
        for accelerated in ((0,1) if idx%2 else (1,0)):
            other = target if accelerated else targets[target]
            with patch.object(fast,"DIGEST",digest if accelerated else ""):
                start = thread_time()
                results[accelerated] = original(other,*args,**kwargs)
                stats["cpu"][accelerated] += thread_time()-start
        a,b = results
        if a is None or b is None:
            assert a is b,("Different hit counts",idx)
        else:
            assert a.shape==b.shape and np.isfinite(a).all() and np.array_equal(a,b),idx
            stats["images"] += 1
            stats["values"] += a.size
        return b

    for slot,mat,existing in rebuild.sets_on_object(obj):
        assert not existing
        obj.active_material_index = slot
        mat.spp_rebuild_size = "512"
        row = next((i for i,r in enumerate(mat.spp_source) if r.masked),0)
        masked = mat.spp_source[row].masked
        targets.clear()
        with patch.object(replay,"replay",paired):
            assert bpy.ops.spp.open_original(index=row,part="MASK" if masked else "CONTENT",
                                             preview=masked)=={"FINISHED"}
        if bpy.context.mode=="PAINT_TEXTURE":
            ui.end_paint(bpy.context)
        stats["stacks"] += 1
    print("Strokes",stats,flush=True)


def compare(folders,addon,fast):
    stats = dict(calls=0,images=0,values=0,stacks=0,cpu=[0.,0.])
    cpu,wall = [0.,0.],[0.,0.]
    count = total = 0
    digest = fast.DIGEST
    addon.register()
    try:
        for count,path in enumerate(projects(folders),1):
            baseline = None
            print("Checking project",count,flush=True)
            for accelerated in ((1,0) if count%2 else (0,1)):
                fast.DIGEST = digest if accelerated else ""
                bpy.ops.wm.read_factory_settings(use_empty=True)
                started = perf_counter()
                timing = thread_time()
                assert bpy.ops.import_scene.painter_spp(filepath=str(path),size="512")=={"FINISHED"}
                cpu[accelerated] += thread_time()-timing
                wall[accelerated] += perf_counter()-started
                assert not fast._FAILED
                state = signature()
                if baseline is None:
                    baseline = state
                    total += len(state[2])
                else:
                    assert state==baseline, ("Different pixel data or mesh counts",count)
            fast.DIGEST = digest
            paired_strokes(fast,stats)
    finally:
        fast.DIGEST = digest
        addon.unregister()
    if folders and not count:
        raise ValueError("No .spp copies in the supplied folders")
    print("PASS paired strokes",stats)
    print("PASS paired imports",count,"projects",total,"images")
    print("Seconds, portable then Windows. Main thread",cpu,"elapsed",wall)


with TemporaryDirectory(dir=root/"work",prefix="windows-check-") as folder:
    with ZipFile(windows) as archive:
        for name in archive.namelist():
            if not name.startswith("io_scene_spp/") or ".." in name or "\\" in name or ":" in name:
                raise ValueError("Invalid archive member")
        archive.extractall(folder)
    sys.path.insert(0,folder)
    import io_scene_spp as addon
    from io_scene_spp import fast_cache as fast
    assert Path(addon.__file__).is_relative_to(folder)
    assert fast.DIGEST and fast.read(b"\x40ABCD",4)==b"ABCD"
    runpy.run_path(str(root/"tests"/"fast_cache_test.py"),run_name="__main__")
    runpy.run_path(str(root/"tests"/"fast_strokes_test.py"),run_name="__main__")
    if args[1:]:
        compare(args[1:],addon,fast)
    assert not fast._FAILED
print("PASS Windows package and library unload")
