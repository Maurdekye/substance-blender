"""Opt-in comparison of GPU snapshots to Cycles on trusted project copies.

Use a new isolated window. The process closes when the comparison completes.
"""
from hashlib import sha256
from pathlib import Path
import sys
from time import perf_counter
import traceback

import bpy
import numpy as np

required = {"--factory-startup","--disable-autoexec","--enable-event-simulate","--quick_compare-test"}
if bpy.app.background or bpy.data.filepath or not required.issubset(sys.argv):
    raise RuntimeError("Use a clean standalone Blender window for this test")

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import detail, exporter, projection, quick_match, rebuild, region_raster, workspace

ctx = bpy.context
size = 256
addon.register()
ctx.preferences.view.show_splash = False
ctx.preferences.edit.use_global_undo = False


def copies():
    seen = set()
    directories = sys.argv[sys.argv.index("--quick_compare-test")+1:] or ["samples"]
    for directory in directories:
        for path in sorted((root/directory).glob("*.spp")):
            h = sha256()
            with path.open("rb") as f:
                for block in iter(lambda:f.read(2**20),b""):
                    h.update(block)
            if h.digest() not in seen:
                seen.add(h.digest())
                yield path


def check(path,num):
    objects = set(bpy.data.objects)
    assert bpy.ops.import_scene.painter_spp(filepath=str(path),size=str(size),open_workspace=False)=={"FINISHED"}
    obj = ctx.active_object
    count = 0
    totals = np.zeros(3)
    for slot,mat,existing in rebuild.sets_on_object(obj):
        assert not existing
        obj.active_material_index = slot
        mat.spp_rebuild_size = str(size)
        start = perf_counter()
        assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
        index = mat.spp_index
        keys = [k for k,_,ready in detail.candidates(mat,mat.spp_layers[index]) if not ready]
        if not keys:
            continue
        built = perf_counter()
        with quick_match.reader(mat,size) as read:
            images = {k:read(k,folder=index) for k in keys}
        snapshot = perf_counter()
        with exporter.baker(ctx,mat,size) as bake:
            cpu = {k:bake(k,folder=index) for k in keys}
        done = perf_counter()
        totals += (built-start,snapshot-built,done-snapshot)
        occupied = region_raster.masks(projection.geometry(obj.data,slot)[1],size)>0
        if not occupied.any():
            occupied[:] = True
        for key,reference in cpu.items():
            delta = np.abs(reference[:,:,:3]-images[key][:,:,:3])[occupied]
            assert np.isfinite(delta).all()
            print("Channel",num,slot,key,"mean",float(delta.mean()),"max",float(delta.max()),flush=True)
            count += 1
    for obj in set(bpy.data.objects)-objects:
        bpy.data.objects.remove(obj,do_unlink=True)
    bpy.data.orphans_purge(do_recursive=True)
    return count,totals


def run():
    try:
        total = 0
        times = np.zeros(3)
        for num,path in enumerate(copies(),1):
            print("Checking project",num,flush=True)
            area = next(a for a in ctx.screen.areas if a.type=="VIEW_3D")
            with workspace.override(ctx,area):
                count,elapsed = check(path,num)
            total += count
            times += elapsed
        assert total,"Supply project copies containing saved maps"
        print("Seconds for mapped sets, reconstruction / GPU snapshot / CPU snapshot",times,flush=True)
        print("PASS GUI measured",total,"channels",flush=True)
    except BaseException:
        traceback.print_exc()
    finally:
        bpy.ops.wm.quit_blender()


bpy.app.timers.register(run,first_interval=.7)
