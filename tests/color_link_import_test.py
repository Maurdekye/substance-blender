"""Change an original shared color where present. Add two linked fills to every project."""
from hashlib import sha256
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import color_links, exporter, graph, project, projection, spp_export, spp_plan


def digest(path):
    h = sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(2**20),b""):
            h.update(block)
    return h.digest()


def load(path,uid=None):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert bpy.ops.import_scene.painter_spp(filepath=str(path),size="256")=={"FINISHED"}
    obj = bpy.context.active_object
    if uid is not None:
        obj.active_material_index = next(i for i,m in enumerate(obj.data.materials) if m.spp_uid==uid)
    mat = obj.active_material
    mat.spp_size = mat.spp_rebuild_size = "256"
    assert spp_export.available(mat)
    return mat


def save(path,mode='LAYERS'):
    assert bpy.ops.export_scene.painter_spp(filepath=str(path),mode=mode,size="256")=={"FINISHED"}
    assert path.is_file()


def near(key,actual,target,limit=.0041):
    loss = abs(np.asarray(actual)-np.asarray(target))
    assert loss.max()<=limit,(key,float(loss.mean()),float(loss.max()))


def check_file(path,folder):
    mat = load(path)
    obj = bpy.context.active_object
    found = sum("color_reference" in row and "color" in row for m in obj.data.materials for row in m.spp_source)
    if found:
        obj.active_material_index = next(i for i,m in enumerate(obj.data.materials)
            if any("color_reference" in row and "color" in row for row in m.spp_source))
        mat = obj.active_material
        mat.spp_size = mat.spp_rebuild_size = "256"
    uid = mat.spp_uid
    changed = 0
    original = {}
    if found:
        assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
        consumers = [l for l in mat.spp_layers if l.color_link]
        assert consumers
        for consumer in consumers:
            source = color_links.source(consumer)
            assert source!=consumer
            original[consumer["spp_origin"]] = source["spp_origin"]
        colors = sorted(set(original.values()))
        for i,key in enumerate(colors):
            source = next(l for l in mat.spp_layers if l.get("spp_origin")==key)
            source.color = (.08+i*.07,.54,.22)
            if source.adjust and source.get("spp_color_filter"):
                source.hue,source.saturation,source.value = .58,.86,1.04
            expected = color_links.color(source)
            for layer in consumers:
                if layer.color_link==source.anchor_id:
                    near("linked source",layer.color,expected,1e-6)
                    changed+=1
        assert not spp_plan.check([mat]).edited
    # Solid colors are linked by identity, even when two layers share a label.
    graph.add_layer(mat,"Lower swatch").color = (.06,.2,.8)
    graph.add_layer(mat,"Linked color").color = (.9,.3,.1)
    assert bpy.ops.spp.color_link(index=1)=={"FINISHED"}
    assert bpy.ops.spp.edit(action="MASK_WHITE")=={"FINISHED"}
    layer = mat.spp_layers[0]
    layer.opacity = .44
    mask = projection.rgba(layer.mask)
    mask[55:104,:,:3] = 0
    layer.mask.pixels.foreach_set(mask.ravel())
    layer.mask.update()
    mat.spp_layers[1].color = (.31,.76,.13)
    near("propagation",layer.color,[.31,.76,.13],1e-6)
    blend = str(folder/"linked.blend")
    assert bpy.ops.wm.save_as_mainfile(filepath=blend)=={"FINISHED"}
    assert bpy.ops.wm.open_mainfile(filepath=blend)=={"FINISHED"}
    mat = bpy.context.active_object.active_material
    assert color_links.source(mat.spp_layers[0])==mat.spp_layers[1]
    with exporter.baker(bpy.context,mat,256) as read:
        expected_map = np.clip(read("color"),0,1)
    out = folder/"linked.spp"
    save(out)
    with project.open_project(out) as archive:
        doc = project.load(archive)
        stack = doc.sets[int(uid)]["stacks"][0]["stack"]["items"]
        src,dst = stack[-2:]
        anchor = project.direct_actions(src)[-1]
        value = project.direct_actions(dst)[0]["sources"][0]
        assert anchor["_class"]=="DataActionAnchor"
        assert value["_class"]=="DataSourceReference"
        assert value["reference"]["source"]==(anchor["uid"],0)
        assert dst["maskActions"]
    mat = load(out,uid)
    near("linked saved map",projection.rgba(graph.get_image(mat,1))[:,:,:3],expected_map)
    assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
    unchanged = folder/"unchanged.spp"
    save(unchanged)
    assert digest(unchanged)==digest(out),"Merely reading the links rewrote the project"
    unchanged.unlink()
    consumer,source = mat.spp_layers[1:3]
    assert consumer.name=="Linked color" and color_links.source(consumer)==source
    near("imported RGB",consumer.color,[.31,.76,.13],1.e-6)
    near("separate mask",projection.rgba(consumer.mask)[:,:,0],mask[:,:,0],.005)
    disabled = set()
    for key,target in original.items():
        layer = next(l for l in mat.spp_layers if l.get("spp_origin")==key)
        source_row = color_links.source(layer)
        assert source_row.get("spp_origin")==target
        near("imported source",layer.color,color_links.color(source_row),1.e-6)
        if source_row.adjust:
            near("HSL controls",[source_row.hue,source_row.saturation,source_row.value],[.58,.86,1.04],1.e-6)
            if source_row.get("spp_color_filter"):
                source_row.adjust = False
                disabled.add(target)
    mat.spp_index = 1
    assert bpy.ops.spp.color_link(action="FREEZE")=={"FINISHED"}
    assert not consumer.color_link
    source.color = (.76,.1,.88)
    near("detached RGB",consumer.color,[.31,.76,.13],1.e-6)
    # A duplicated source becomes a new fill. A hidden duplicate must not
    # steal the original ID or become the source of another layer's links.
    from io_scene_spp import channels
    mat.spp_index = 2
    channels.duplicate(mat)
    mat.spp_layers[2].name = "Independent copy"
    mat.spp_layers[2].visible = False
    mat.spp_layers[2].color = (.3,.22,.61)
    with exporter.baker(bpy.context,mat,256) as read:
        expected_map = np.clip(read("color"),0,1)
    frozen = folder/"frozen.spp"
    save(frozen)
    mat = load(frozen,uid)
    near("independent saved map",projection.rgba(graph.get_image(mat,1))[:,:,:3],expected_map)
    assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
    assert not mat.spp_layers[1].color_link
    near("frozen copy",mat.spp_layers[1].color,[.31,.76,.13],1.e-6)
    assert mat.spp_layers[2].name=="Independent copy" and not mat.spp_layers[2].visible
    near("duplicate",mat.spp_layers[2].color,[.3,.22,.61],1.e-6)
    near("source re-edit",mat.spp_layers[3].color,[.76,.1,.88],1.e-6)
    for target in disabled:
        item = next(l for l in mat.spp_layers if l.get("spp_origin")==target)
        assert item.color_perceptive and not item.adjust
        near("disabled HSL",[item.hue,item.saturation,item.value],[.58,.86,1.04],1.e-6)
        item.adjust = True
        for dependent in mat.spp_layers:
            if dependent.color_link and dependent.color_link==item.anchor_id:
                near("re-enabled HSL",dependent.color,color_links.color(item),1.e-6)
    return changed


addon.register()
args = sys.argv[sys.argv.index("--")+1:]
folders = [root/arg for arg in args] or [root/"samples"]
seen = set()
changed = 0
for folder in folders:
    for path in sorted(folder.glob("*.spp")):
        old = digest(path)
        if old in seen:
            continue
        seen.add(old)
        print("Checking project",len(seen),flush=True)
        with TemporaryDirectory(dir=root/"work") as temp:
            changed += check_file(path,Path(temp))
        assert digest(path)==old
assert seen
addon.unregister()
print("PASS linked and detached colors through Blender and project files",len(seen),
      "distinct projects and",changed,"existing references exercised")
