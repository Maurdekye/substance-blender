"""Four independent UV tiles, a linked UV edit and an isolated save."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root),str(root/"tests")]
import io_scene_spp as addon
from io_scene_spp import graph, project, project_base, projection, spp_plan, studio, uv_tiles
from io_scene_spp import output_maps, output_template, output_ui
from tile_fixture import POINTS, make


def load(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert bpy.ops.import_scene.painter_spp(filepath=str(path),size="256",separate_tiles=True)=={"FINISHED"}
    return bpy.context.active_object


def preview(mat):
    return projection.rgba(graph.get_image(mat,1))[128,128,:3]


def check(folder):
    source = folder/"Tiles.spp"
    palette = make(source)
    obj = load(source)
    slots = obj.data.materials
    points = list(POINTS)
    assert [uv_tiles.cache_key(p) for p in points]==[
        "3864292196","14313749770897085689","13537199649261162080","9404205342584403957"]
    assert [uv_tiles.location(mat) for mat in slots]==points
    assert not spp_plan.check(list(slots)).duplicate
    assert spp_plan.check([slots[1],slots[1]]).duplicate
    for mat,rgb in zip(slots,palette,strict=True):
        assert np.allclose(preview(mat),project_base.encode(rgb),atol=.004)
    options = output_ui.options(bpy.context.scene.spp_output)
    out_spec = output_template.Output("$textureSet_BaseColor(.$udim)",output_template.rgb("color"))
    for mat,xy in zip(slots,points,strict=True):
        plan = output_maps.prepare(bpy.context,mat,[out_spec],options)
        assert plan.ready[0].name.name==f"Panels_BaseColor.{uv_tiles.number(xy)}.png",plan.jobs
    before = [preview(m).copy() for m in slots]
    uv = obj.data.uv_layers.active.uv
    assert all(.06<u<.94 for elem in uv for u in elem.vector[:])
    for poly in obj.data.polygons:
        if poly.material_index==2:
            for i in poly.loop_indices:
                uv[i].vector.y += .03125
    obj.active_material_index = 2
    mat = obj.active_material
    layer = studio.insert(mat,"Change","FILL")
    layer.name = "Sash"
    layer.color = (.13,.26,.92)
    blend = str(folder/"Tiles.blend")
    assert bpy.ops.wm.save_as_mainfile(filepath=blend,relative_remap=False)=={"FINISHED"}
    assert bpy.ops.wm.open_mainfile(filepath=blend)=={"FINISHED"}
    out = folder/"Edited.spp"
    assert bpy.ops.export_scene.painter_spp(filepath=str(out),size="256",
                                            all_sets=False,mesh_mode="SURFACE")=={"FINISHED"}
    with project.open_project(source) as a,project.open_project(out) as b:
        old,new = project.load(a),project.load(b)
        for i,(x,y) in enumerate(zip(old.surfaces,new.surfaces,strict=True)):
            delta = y.uv_sets[0]-x.uv_sets[0]
            assert np.allclose(delta,[0.,.03125 if i==2 else 0.])
        assert old.model_hash!=new.model_hash
        assert old.sets[13579]["uvTiles"]==new.sets[13579]["uvTiles"]
        def maps(archive):
            cache = archive.group(archive.group(archive.root)["texture-cache"])
            tiles = archive.group(cache["13579"])
            return {key:archive.dataset(archive.group(tiles[key])["0"]) for key in tiles}
        a1,b1 = maps(a),maps(b)
        assert [key for key in a1 if a1[key]!=b1[key]]==[uv_tiles.cache_key(points[2])]
    obj = load(out)
    for i,mat in enumerate(obj.data.materials):
        assert mat.spp_source[0].enabled==(i==2)
        if i==2:
            assert np.allclose(preview(mat),project_base.encode((.13,.26,.92)),atol=.006)
        else:
            assert np.array_equal(preview(mat),before[i])
    # Reconstruct all four versions of the original stack. Each Blender stack
    # must be compared against that same source, regardless of export order.
    obj = load(source)
    for j,mat in enumerate(obj.data.materials):
        obj.active_material_index = j
        mat.spp_size = mat.spp_rebuild_size = "256"
        assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
        visible = [l for l in mat.spp_layers if not l.folder and l.visible]
        assert len(visible)==1
        visible[0].name = f"Revised {j}"
        visible[0].color = (.11,.12,.13+j*.1)
        mat.spp_index = 0
        layer = graph.add_layer(mat,f"Stripes {j}")
        layer.color = (.53,.05,.13)
        layer.opacity_color = .17
    all_out = folder/"All tiles.spp"
    assert bpy.ops.export_scene.painter_spp(filepath=str(all_out),size="256",all_sets=True)=={"FINISHED"}
    with project.open_project(all_out) as f:
        rows = project.load(f).sets[13579]["stacks"][0]["stack"]["items"]
        assert len(rows)==8
        for i,point in enumerate(points):
            names = [r["label"] for r in rows if point not in [t["value"] for t in r["enabledUVTileList"]]]
            assert names==[f"Revised {i}",f"Stripes {i}"],names
    combined = folder/"Combined.spp"
    assert bpy.ops.export_scene.painter_spp(filepath=str(combined),size="256",mode="COMBINED",
                                            all_sets=True)=={"FINISHED"}
    with project.open_project(combined) as f:
        rows = project.load(f).sets[13579]["stacks"][0]["stack"]["items"]
        assert len(rows)==5
        assert len(rows[0]["subStack"]["items"])==len(rows[0]["enabledUVTileList"])==4
        for point in points:
            assert sum(point not in [t["value"] for t in r["enabledUVTileList"]] for r in rows)==1
    other = folder/"Other.spp"
    remote = [(3,0),(7,2),(0,3),(4,4),(6,7),(9,99)]
    make(other,remote)
    obj = load(other)
    assert [uv_tiles.location(mat) for mat in obj.data.materials]==remote
    assert all(.06<u<.94 for elem in obj.data.uv_layers.active.uv for u in elem.vector[:])
    out = folder/"Remote.spp"
    obj.active_material_index = 5
    layer = graph.add_layer(obj.active_material,"Far corner")
    layer.color = (.02,.62,.43)
    assert bpy.ops.export_scene.painter_spp(filepath=str(out),size="256",all_sets=False,
                                            mesh_mode="SURFACE")=={"FINISHED"}
    obj = load(out)
    assert [mat.spp_source[0].enabled for mat in obj.data.materials]==[False]*5+[True]
    assert np.allclose(preview(obj.data.materials[5]),project_base.encode((.02,.62,.43)),atol=.006)
    # Unknown and ambiguous layouts must never silently map to the origin.
    for data in ([(0,0),(10,1)],[(0,0),(0,0)],[(1,1),(0,1)]):
        try:
            uv_tiles.coordinates(dict(useUVTiles=True,uvTiles=[dict(indices=d) for d in data]),{})
        except ValueError:
            pass
        else:
            raise AssertionError("Expected a tile error")


addon.register()
with TemporaryDirectory() as folder:
    check(Path(folder))
addon.unregister()
print("PASS four observed and six generated tiles, correct cache targeting, .blend persistence and a linked UV edit")
