"""Run in background Blender with a folder of user-provided .spp copies."""
from hashlib import sha256
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import archive, exporter, graph, project, projection, spp_export
from io_scene_spp.archive_write import contents
sys.path.insert(0,str(root/"tests"))
from reference_data import save_case

addon.register()
args = sys.argv[sys.argv.index("--")+1:]
folders = [root/arg for arg in args if not arg.startswith("--")] or [root/"samples"]
paths = [p for f in folders for p in (sorted(f.glob("*.spp")) if f.is_dir() else [f])]
cases = next((root/arg.split("=",1)[1] for arg in args if arg.startswith("--cases=")),None)
assert bpy.app.background and paths,"Supply a folder of test copies"


def digest(path):
    h = sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(2**20),b""):
            h.update(block)
    return h.digest()


def open_file(path,uid=None):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert bpy.ops.import_scene.painter_spp(filepath=str(path),size="256")=={"FINISHED"}
    obj = bpy.context.active_object
    if uid:
        obj.active_material_index = next(i for i,m in enumerate(obj.data.materials) if m.spp_uid==uid)
    mat = obj.active_material
    mat.spp_size = mat.spp_rebuild_size = "256"
    assert spp_export.available(mat)
    return mat


def save_file(path,**kwargs):
    assert bpy.ops.export_scene.painter_spp(filepath=str(path),size="256",**kwargs)=={"FINISHED"}
    assert path.is_file()


def fail(path,error,**kwargs):
    try:
        save_file(path,**kwargs)
    except RuntimeError as exc:
        assert error.lower() in str(exc).lower(),exc
    else:
        raise AssertionError("expected refusal")


def edit_pixels(image,values):
    image.pixels.foreach_set(values.ravel())
    image.update()


def add_stamp(mat):
    assert bpy.ops.spp.edit(action="PAINT")=={"FINISHED"}
    layer = graph.selected(mat)
    layer.name = "Round trip • Paint"
    pixels = projection.rgba(layer.paint)
    pixels[20:171,32:207] = (.2,.4,.6,1.)
    edit_pixels(layer.paint,pixels)
    assert bpy.ops.spp.edit(action="MASK_WHITE")=={"FINISHED"}
    mask = projection.rgba(layer.mask)
    mask[50:110,70:240,:3] = 0.
    edit_pixels(layer.mask,mask)
    with exporter.baker(bpy.context,mat,256) as read:
        expected = read("color")
    return pixels,mask,expected


def check_image(actual,expected,tol=.005):
    assert actual.shape==expected.shape,(actual.shape,expected.shape)
    error = np.abs(actual-expected)
    assert error.max()<=tol,(float(error.mean()),float(error.max()),actual[35,60],expected[35,60])


def untouched_tiles(path,uid):
    with archive.open_project(path) as a:
        tree = contents(a)
        cached = tree.get("texture-cache",{}).get(str(uid),{})
        return {(tile,key):sha256(a.dataset(record.addr)).digest()
                for tile,entries in cached.items() if tile!="3864292196" and len(cached)>1
                for key,record in entries.items()}


def exercise(path,tmp,complete):
    original = digest(path)
    mat = open_file(path)
    if cases and mat.get("spp_tile_count",0)>1:
        obj = bpy.context.active_object
        # A single-image comparison from the host API needs a single tile.
        obj.active_material_index = next(i for i,m in enumerate(obj.data.materials)
                                         if m.get("spp_tile_count",0)<=1)
        mat = obj.active_material
        mat.spp_size = mat.spp_rebuild_size = "256"
    uid = mat.spp_uid
    tiles = untouched_tiles(path,uid) if mat.get("spp_tile_count",0)>1 else {}
    count = len(mat.spp_source)
    raw = tmp/"raw.spp"
    save_file(raw)
    assert digest(raw)==original
    if complete:
        fail(raw,"Existing projects")
        fail(path,"Existing projects")
        fail(tmp/"missing.spp","Locate the source",source=str(tmp/"absent.spp"))
        assert not (tmp/"missing.spp").exists()
    raw.unlink()
    painted = tmp/"painted.spp"
    pixels,mask,expected = add_stamp(mat)
    if complete:
        scene = tmp/"edited.blend"
        assert bpy.ops.wm.save_as_mainfile(filepath=str(scene))=={"FINISHED"}
        assert bpy.ops.wm.open_mainfile(filepath=str(scene),load_ui=False)=={"FINISHED"}
        mat = bpy.context.active_object.active_material
        assert mat.spp_uid==uid
    save_file(painted)
    if tiles:
        assert tiles==untouched_tiles(painted,uid)
    if cases:
        save_case(cases,path,painted,mat.spp_set,uid,pixels,mask,expected)
    if complete:
        fail(tmp/"wrong.spp","differs from the imported",source=str(painted))
        assert not (tmp/"wrong.spp").exists()
        combined = tmp/"combined.spp"
        save_file(combined,mode="COMBINED",all_sets=False)
        if tiles:
            assert tiles==untouched_tiles(combined,uid)
        mat = open_file(combined,uid)
        check_image(projection.rgba(graph.get_image(mat,1))[:,:,:3],expected)
        assert mat.spp_source[0].name.startswith("Blender appearance")
        assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
        if count:
            assert not mat.spp_layers[2].visible
        check_image(projection.rgba(mat.spp_layers[1].paint)[:,:,:3],expected)
    mat = open_file(painted,uid)
    assert len(mat.spp_source)==count+1
    assert mat.spp_source[0].name.startswith("Round trip • Paint"),mat.spp_source[0].name
    check_image(projection.rgba(graph.get_image(mat,1))[:,:,:3],expected)
    assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
    stamp = mat.spp_layers[1]
    assert stamp.paint and stamp.mask and stamp.use_mask,(stamp.name,stamp.note)
    check_image(projection.rgba(stamp.paint),pixels)
    check_image(projection.rgba(stamp.mask)[:,:,0],mask[:,:,0])
    save_file(raw)
    assert digest(raw)==digest(painted)
    if complete:
        stamp.name = "Reopened • Stamp"
        stamp.opacity = .75
        stamp.visible = False
        changed = tmp/"changed.spp"
        save_file(changed)
        if tiles:
            assert tiles==untouched_tiles(changed,uid)
        mat = open_file(changed,uid)
        assert mat.spp_source[0].name.startswith("Reopened • Stamp")
        assert not mat.spp_source[0].enabled
        assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
        stamp = mat.spp_layers[1]
        assert abs(stamp.opacity*stamp.opacity_color-.75)<1e-5
        check_image(projection.rgba(stamp.paint),pixels)
        check_image(projection.rgba(stamp.mask)[:,:,0],mask[:,:,0])
    assert digest(path)==original


seen = set()
count = duplicates = 0
for i,path in enumerate(paths):
    key = digest(path)
    if key in seen:
        duplicates += 1
        continue
    seen.add(key)
    print("Checking project",i,key.hex()[:12],flush=True)
    with TemporaryDirectory(dir=root/"work") as tmp:
        exercise(path,Path(tmp),"--quick" not in args or count==0)
    count += 1
    print("VERIFIED",key.hex()[:12],flush=True)

assert count
addon.unregister()
print("PASS project copy",count,"identical files",duplicates,flush=True)
