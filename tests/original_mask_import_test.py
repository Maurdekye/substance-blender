"""Fixed edit of one original layer per project, through both .blend and .spp."""
from hashlib import sha256
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph, mask_tools, projection, project, rebuild


def digest(path):
    h = sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(2**20),b""):
            h.update(block)
    return h.digest()


def import_file(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    assert bpy.ops.import_scene.painter_spp(filepath=str(path),size="256")=={"FINISHED"}
    return bpy.context.active_object


def source(obj,slot,index):
    obj.active_material_index = slot
    mat = obj.active_material
    mat.spp_rebuild_size = mat.spp_size = "256"
    masked = mat.spp_source[index].masked
    action = "MASK" if masked else "CONTENT"
    assert bpy.ops.spp.open_original(index=index,part=action)=={"FINISHED"}
    if bpy.context.mode=="PAINT_TEXTURE":
        addon.ui.end_paint(bpy.context)
    layer = graph.selected(mat)
    assert layer.original_index==index
    return mat,layer


def pick(obj):
    # Shared tile edits require a different export mode. Prefer a nonempty
    # original mask to a new one and a visible row to a disabled one.
    options = []
    for slot,mat,_ in rebuild.sets_on_object(obj):
        if mat.get("spp_tile_count",0)>1:
            continue
        for i,row in enumerate(mat.spp_source):
            rank = bool(row.masked),bool(row.mask_plan),bool(row.enabled),not row.folder
            options.append((rank,slot,i))
    assert options,"No single-tile source layer"
    _,slot,index = max(options,key=lambda option:option[0])
    return slot,index


def retained(path,uid,origin):
    with project.open_project(path) as archive:
        data = project.load(archive)
        outline = {}
        chosen = None
        for key,mat in data.sets.items():
            outline[key] = []
            for stack in mat["stacks"]:
                for depth,row in project.walk(stack["stack"]["items"]):
                    ident = str(row["uid"])
                    outline[key].append((depth,ident,row.get("enabled",True),row.get("label","")))
                    if (key,ident)==(uid,origin):
                        chosen = row
        assert chosen is not None
        return outline,chosen


def fixed_edit(mask):
    pixels = projection.rgba(mask)
    assert pixels.shape==(256,256,4)
    # A fully opaque square, inset border and off-center grayscale stripe.
    pixels[19:117,32:130,:3] = 1
    pixels[28:108,41:121,:3] = 0
    pixels[65:77,46:83,:3] = 97/255
    mask.pixels.foreach_set(pixels.ravel())
    mask.update()
    return pixels[:,:,0].copy()


def check(path,folder):
    obj = import_file(path)
    slot,index = pick(obj)
    mat,layer = source(obj,slot,index)
    uid,origin = int(mat.spp_uid),layer["spp_origin"]
    before,row = retained(path,uid,origin)
    old = row.get("maskActions")
    if not layer.mask:
        assert bpy.ops.spp.edit(action="MASK_WHITE")=={"FINISHED"}
        if bpy.context.mode=="PAINT_TEXTURE":
            addon.ui.end_paint(bpy.context)
    assert graph.selected(mat)==layer and layer.mask
    previous = projection.rgba(layer.mask)[:,:,0].copy()
    expected = fixed_edit(layer.mask)
    blend = folder/"Edited.blend"
    assert bpy.ops.wm.save_as_mainfile(filepath=str(blend),check_existing=False)=={"FINISHED"}
    assert bpy.ops.wm.open_mainfile(filepath=str(blend))=={"FINISHED"}
    layer = graph.selected(bpy.context.active_object.active_material)
    assert layer["spp_origin"]==origin and layer.mask
    assert np.max(np.abs(projection.rgba(layer.mask)[:,:,0]-expected))<.004
    dest = folder/"Edited.spp"
    assert bpy.ops.export_scene.painter_spp(filepath=str(dest),size="256",all_sets=False)=={"FINISHED"}
    after,edited = retained(dest,uid,origin)
    assert before==after and row.get("actions")==edited.get("actions")
    current = edited["maskActions"]
    assert current["items"][-1]["_class"]=="DataActionFill"
    if old:
        assert current["uid"]==old["uid"] and edited["maskInitial"]==row["maskInitial"]
        assert current["items"][:-1]==old["items"],"The original mask inputs changed"
    obj = import_file(dest)
    mat,layer = source(obj,slot,index)
    assert int(mat.spp_uid)==uid and layer["spp_origin"]==origin
    result = projection.rgba(layer.mask)[:,:,0]
    delta = np.abs(result-expected)
    assert np.isfinite(delta).all() and delta.max()<.004,(delta.mean(),delta.max())
    restore = 0.
    if old:
        assert current["items"][-1]["label"]=="Blender mask"
        assert bpy.ops.spp.unpack_mask()=={"FINISHED"}
        assert layer.masks[-2].visible and not layer.masks[-1].visible
        assert np.max(np.abs(mask_tools.coverage(layer)-expected))<.004
        layer.masks[-2].visible = False
        restore = float(np.abs(mask_tools.coverage(layer)-previous).mean())
        assert restore<.02,restore
    bpy.ops.wm.read_factory_settings(use_empty=True)
    return bool(old),len(current["items"])-1,float(delta.max()),restore


addon.register()
seen = set()
prior = preserved = 0
worst = worst_restore = 0.
for folder in sys.argv[sys.argv.index("--")+1:] or ["samples"]:
    for path in sorted((root/folder).glob("*.spp")):
        original = digest(path)
        if original in seen:
            continue
        seen.add(original)
        print("Checking project",len(seen),flush=True)
        with TemporaryDirectory() as tmp:
            had_mask,count,peak,restore = check(path,Path(tmp))
        assert digest(path)==original
        prior += int(had_mask)
        preserved += count
        worst = max(worst,peak)
        worst_restore = max(worst_restore,restore)
        print("ORIGINAL_MASK",had_mask,count,peak,restore,flush=True)
assert seen,"Supply a folder of trusted project copies"
addon.unregister()
print("PASS original mask edits",len(seen),"projects",prior,"existing masks",preserved,
      "previous actions retained, max pixel difference",worst,"restored worst mean",worst_restore)
