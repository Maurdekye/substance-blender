"""Exercise a fixed vector crop and a masked fill on every project, then reimport."""
from hashlib import sha256
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root),str(root/"tests")]
import io_scene_spp as addon
from io_scene_spp import graph, mask_tools, project, projection, vector_assets as art
from vector_fixture import BADGE


def digest(path):
    h = sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(2**20),b""):
            h.update(block)
    return h.digest()


def read(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert bpy.ops.import_scene.painter_spp(filepath=str(path),size="256")=={"FINISHED"}
    return bpy.context.active_object


def changes(ctx,mat):
    op = bpy.ops.spp.vector_art
    first = graph.selected(mat).fill_image
    settings = dict(area="CUSTOM",start=(0.,-20.),end=(180.,160.),
                    items=[dict(name="Peak",index=2,enabled=False)])
    assert op(use="FILL",edit=True,**settings)=={"FINISHED"}
    active = graph.selected(mat)
    active.name = "Vector patch"
    active.opacity_color = .72
    mask = np.ones((256,256,4),dtype=np.float32)
    mask[25:121,48:154,:3] = .35
    active.mask = graph.packed("Mask",mask)
    expected = (projection.rgba(active.paint),mask_tools.coverage(active))
    assert active.fill_image!=first and mat.spp_layers[1].fill_image==first
    assert not mat.spp_layers[1].visible and art.packed(active.fill_image)[1]["exclude"]==[2]
    return expected


def check_file(path,folder,source):
    obj = read(path)
    copy = folder/"Unchanged.spp"
    assert bpy.ops.export_scene.painter_spp(filepath=str(copy),size="256",all_sets=True)=={"FINISHED"}
    assert digest(copy)==source
    svg = folder/"Artwork.svg"
    svg.write_bytes(BADGE)
    expected = {}
    inputs = 0
    for j,mat in enumerate(obj.data.materials):
        obj.active_material_index = j
        mat.spp_size = "256"
        for row in mat.spp_source:
            for ref in row.inputs:
                if art.vector(ref.image):
                    a,values = art.packed(ref.image)
                    doc = art.document(a[0],a[1],a[3])
                    assert np.allclose(art.render(a,values,256),projection.rgba(ref.image),atol=.0041)
                    assert art.board_for(a,values) in doc.boards
                    inputs += 1
        assert bpy.ops.spp.vector_art(filepath=str(svg),use="FILL")=={"FINISHED"}
        expected[mat.spp_uid] = changes(bpy.context,mat)
    assert len(expected)==len(obj.data.materials)
    out = folder/"Edited.spp"
    assert bpy.ops.export_scene.painter_spp(filepath=str(out),size="256",all_sets=True)=={"FINISHED"}
    with project.open_project(path) as a,project.open_project(out) as b:
        old,new = project.load(a),project.load(b)
        assert old.model_hash==new.model_hash
        for m in old.materials:
            uid = m.uid
            before = old.sets[uid]["stacks"][0]["stack"]["items"]
            after = new.sets[uid]["stacks"][0]["stack"]["items"]
            assert after[:-2]==before
            assert after[-1]["label"]=="Vector patch" and not after[-2]["enabled"]
    obj = read(out)
    worst = 0.
    count = len(expected)
    for j,mat in enumerate(obj.data.materials):
        obj.active_material_index = j
        px,mask = expected.pop(mat.spp_uid)
        mat.spp_rebuild_size = "256"
        assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
        layer = mat.spp_layers[1]
        assert layer.name=="Vector patch" and layer.use_mask and layer.mask and layer.paint
        assert abs(layer.opacity_color-.72)<.0001
        delta = float(np.abs(mask-projection.rgba(layer.mask)[:,:,0]).max())
        colors = projection.rgba(layer.paint)
        a,b = px[:,:,3:],colors[:,:,3:]
        delta = max(delta,float(np.abs(a-b).max()),float(np.abs(px[:,:,:3]*a-colors[:,:,:3]*b).max()))
        assert delta<.0081,(j,delta)
        worst = max(worst,delta)
    assert not expected
    return count,worst,inputs


addon.register()
args = sys.argv[sys.argv.index("--")+1:]
folders = [root/arg for arg in args] or [root/"samples"]
seen = set()
checked = worst = inputs = 0
for folder in folders:
    for path in sorted(folder.glob("*.spp")):
        old = digest(path)
        if old in seen:
            continue
        print("Checking project",len(seen)+1,flush=True)
        seen.add(old)
        with TemporaryDirectory(dir=root/"work") as temp:
            count,error,found = check_file(path,Path(temp),old)
        checked += count
        inputs += found
        worst = max(worst,error)
        print("SETS",count,"maximum loss",error,flush=True)
        assert digest(path)==old
assert checked
addon.unregister()
print("PASS cropped vector fills and masks on",checked,"sets in",len(seen),
      "distinct projects. Maximum absolute error",worst,"embedded vector inputs",inputs)
