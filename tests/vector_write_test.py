"""Round-trip generated vector layers. Compare untouched, cropped and repainted versions."""
from hashlib import sha256
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root),str(root/"tests")]
import io_scene_spp as addon
from io_scene_spp import (graph, project, projection, vector_assets as art,
                          vector_write)
from vector_fixture import BADGE, illustrator


def sources(path):
    with project.open_project(path) as archive:
        doc = project.load(archive)
        contents = archive.group(archive.root)
        resources = archive.group(contents["resources"])
        result = {}
        for record in doc.sets.values():
            for _,row in project.walk(record["stacks"][0]["stack"]["items"]):
                for action in project.direct_actions(row):
                    for item in action.get("sources",[]):
                        if item.get("channelTypes")==1:
                            result[row["label"]] = item
        for key in resources:
            if key.endswith(".svg"):
                data = bytes(archive.dataset(resources[key]))
                assert b"<svg" in data and b"<path " in data
                for tag in (b"script",b"href",b"metadata",b"private",b"Peak",b"Midnight"):
                    assert tag not in data
                assert art.document(data,"svg",())
        toc = bytes(archive.dataset(contents["resources.toc"]))
        for item in result.values():
            if item["_class"]=="DataSourceVectorial":
                key = art.vector_key(item)
                assert key and key in resources and key.endswith(".svg")
                assert item["urlToVectorialRes"].encode("utf-16-be") in toc
                assert "Alg::ResourceVectorial".encode("utf-16-be") in toc
        return result


def check(folder):
    from io_scene_spp.spp_layers import schemas
    assert "DataSourceVectorial" not in schemas(68)
    assert schemas(82)["DataSourceVectorial"]["channelTypes"]==12
    assert schemas(91)["DataSourceVectorial"]["channelTypes"]==22
    ctx = bpy.context
    assert bpy.ops.spp.new_material()=={"FINISHED"}
    mat = ctx.active_object.active_material
    mat.spp_size = "256"
    svg = folder/"Midnight.svg"
    svg.write_bytes(BADGE.replace(b"<defs>",b"<metadata>private</metadata><defs>"))
    ai = folder/"Two.ai"
    ai.write_bytes(illustrator())
    op = bpy.ops.spp.vector_art
    masks = {}
    expected = {}
    for i,(label,file) in enumerate([("Logo",svg),("Blue",ai),("Crop",svg),
                                      ("Handpainted",svg),("Alternate",ai)]):
        options = {}
        if label=="Crop":
            options = dict(area="CUSTOM",start=(15.,-15.),end=(165.,135.),
                           items=[dict(name="Peak",index=2,enabled=False)])
        if label=="Alternate":
            options = dict(board=2)
        assert op(filepath=str(file),use="FILL",**options)=={"FINISHED"}
        layer = graph.selected(mat)
        layer.name = label
        if label=="Crop":
            layer.mask = graph.make_image("Mask",256,.55)
            masks[label] = projection.rgba(layer.mask)
        if label=="Handpainted":
            pixels = projection.rgba(layer.paint)
            pixels[94:153,70:135] = (.7,.04,.3,1.)
            layer.paint.pixels.foreach_set(pixels.ravel())
            layer.paint.update()
            layer.paint.pack()
        else:
            assert vector_write._eligible(layer)
            artwork,values = art.packed(layer.fill_image)
            clean = vector_write.svg(artwork,values)
            assert b"private" not in clean
            a = art.render(artwork,values,256)
            b = art.render((clean,"svg","",()),dict(art.DEFAULTS,square=False),256)
            assert vector_write._matches(a,b,.0041)
        expected[label] = projection.rgba(layer.paint)
    # Reopen before export to ensure a painted input cannot be mistaken for
    # the original artwork once Blender clears image dirty flags.
    blend = str(folder/"Source.blend")
    assert bpy.ops.wm.save_as_mainfile(filepath=blend,relative_remap=False)=={"FINISHED"}
    assert bpy.ops.wm.open_mainfile(filepath=blend)=={"FINISHED"}
    standard = folder/"Bitmap.spp"
    write = bpy.ops.export_scene.painter_model
    assert write(filepath=str(standard),selected=False,size="256")=={"FINISHED"}
    assert all(item["_class"]!="DataSourceVectorial" for item in sources(standard).values())
    output = folder/"Vector.spp"
    assert write(filepath=str(output),selected=False,size="256",keep_vectors=True)=={"FINISHED"}
    saved = sources(output)
    print("OUTPUT",{key:item["_class"] for key,item in saved.items()},flush=True)
    for key in expected:
        kind = "DataSourceBitmap" if key=="Handpainted" else "DataSourceVectorial"
        assert saved[key]["_class"]==kind,(key,saved[key]["_class"])
    original = sha256(output.read_bytes()).digest()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert bpy.ops.import_scene.painter_spp(filepath=str(output),size="256")=={"FINISHED"}
    mat = ctx.active_object.active_material
    mat.spp_rebuild_size = "256"
    assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
    for key,image in expected.items():
        layer = next(x for x in mat.spp_layers if x.name==key)
        assert art.vector(layer.fill_image)==(key!="Handpainted")
        assert vector_write._matches(projection.rgba(layer.paint),image,.0081)
        if key in masks:
            assert np.allclose(projection.rgba(layer.mask),masks[key],atol=.0041)
    index = next(i for i,x in enumerate(mat.spp_layers) if x.name=="Logo")
    mat.spp_index = index
    assert op(use="FILL",edit=True,items=[dict(name="Fabric",index=0,enabled=False)])=={"FINISHED"}
    graph.selected(mat).name = "Logo revised"
    edited = folder/"Revised.spp"
    assert bpy.ops.export_scene.painter_spp(filepath=str(edited),size="256",keep_vectors=True)=={"FINISHED"}
    next_sources = sources(edited)
    assert next_sources["Logo revised"]["_class"]=="DataSourceVectorial"
    assert next_sources["Logo"]==saved["Logo"]
    assert sha256(output.read_bytes()).digest()==original


addon.register()
args = sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
keep = next((root/a.split("=",1)[1] for a in args if a.startswith("--cases=")),None)
if keep:
    keep.mkdir(parents=True)
    check(keep)
else:
    with TemporaryDirectory() as temp:
        check(Path(temp))
addon.unregister()
print("PASS standalone SVG and AI path sources, removed metadata, repaint fallback, second edit")
