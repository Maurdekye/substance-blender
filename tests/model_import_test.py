"""Patch geometry in each distinct source project. Compare every retained dataset."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import sys

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import project
from io_scene_spp.archive_write import contents

ctx = bpy.context


def digest(path):
    h = sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(2**20),b""):
            h.update(chunk)
    return h.digest()


def read(path,parts=False):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert bpy.ops.import_scene.painter_spp(filepath=str(path),size="256",inputs=False,
            target="PARTS" if parts else "NEW",polygons=parts,restore=True)=={"FINISHED"}
    return ctx.active_object


def write(path):
    assert bpy.ops.export_scene.painter_spp(filepath=str(path),mesh_mode="SURFACE",
                                            size="256")=={"FINISHED"}


def retained(a,b):
    def compare(x,y,prefix=""):
        assert x.keys()==y.keys()
        n = 0
        for k,record in x.items():
            if isinstance(record,dict):
                n += compare(record,y[k],prefix+k+"/")
            elif prefix+k=="paint/scene.assbin":
                assert record.digest!=y[k].digest
            else:
                assert record.digest==y[k].digest
                n += 1
        return n
    return compare(contents(a),contents(b))


def check_file(path,folder,old):
    obj = read(path)
    same = folder/"No changes.spp"
    write(same)
    assert digest(same)==old
    mesh = obj.data
    obj.scale.x *= .96875
    mesh.vertices[0].co.z += .015625
    uv = mesh.uv_layers[0].uv
    pixels = np.empty((len(uv),2),np.float32)
    uv.foreach_get("vector",pixels.ravel())
    pixels[:,0] = .03125+pixels[:,0]*.9375
    uv.foreach_set("vector",pixels.ravel())
    for channel in mesh.color_attributes:
        colors = np.empty((len(channel.data),4),np.float32)
        channel.data.foreach_get("color",colors.ravel())
        colors[:,:3] = colors[:,:3]*.75+.125
        channel.data.foreach_set("color",colors.ravel())
    mesh.update()
    changed = folder/"Updated model.spp"
    write(changed)
    with project.open_project(path) as before,project.open_project(changed) as after:
        keep = retained(before,after)
        a,b = project.load(before),project.load(after)
        assert a.model_hash!=b.model_hash and a.fingerprint==b.fingerprint
        assert a.placement==b.placement and a.materials==b.materials
        total = channel_count = 0
        for i,(src,dst) in enumerate(zip(a.surfaces,b.surfaces,strict=True)):
            assert src.name==dst.name and src.material==dst.material
            assert np.array_equal(src.triangles,dst.triangles)
            assert np.array_equal(src.polygon_starts,dst.polygon_starts)
            coords = src.vertices.copy()
            coords[:,0] *= obj.scale.x/a.placement[1]
            if i==0:
                coords[0,1] += .015625
            assert np.allclose(coords,dst.vertices,atol=2.e-6)
            for n,(x,y) in enumerate(zip(src.uv_sets,dst.uv_sets,strict=True)):
                want = x.copy()
                if n==0:
                    want[:,0] = .03125+x[:,0]*.9375
                assert np.array_equal(want,y)
            assert dst.color_sets.keys()==src.color_sets.keys()
            for j,rgb in src.color_sets.items():
                assert np.allclose(rgb[:,:3]*.75+.125,dst.color_sets[j][:,:3],atol=1.e-6)
                assert np.array_equal(rgb[:,3],dst.color_sets[j][:,3])
                channel_count += 1
            assert all(np.isfinite(array).all() for array in dst.basis)
            total += len(src.vertices)
        nsets = len(a.materials)
        nparts = len(a.surfaces)
    read(changed,True)
    final = folder/"Checked parts.spp"
    write(final)
    assert digest(changed)==digest(final)
    return nparts,nsets,total,channel_count,keep


addon.register()
args = sys.argv[sys.argv.index("--")+1:]
folders = [root/arg for arg in args] or [root/"samples"]
seen = set()
counts = np.zeros(5,np.int64)
for folder in folders:
    for path in sorted(folder.glob("*.spp")):
        old = digest(path)
        if old in seen:
            continue
        seen.add(old)
        print("Checking project",len(seen),flush=True)
        with TemporaryDirectory(dir=root/"work") as temp:
            n = check_file(path,Path(temp),old)
            counts += n
        print("PARTS, sets, positions, color arrays, retained datasets",n,flush=True)
        assert digest(path)==old
assert seen
addon.unregister()
print("PASS positions, UVs, colors and retained data on",len(seen),"projects",counts.tolist())
