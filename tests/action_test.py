"""Source records without an action stack must not abort an otherwise usable import."""
from contextlib import contextmanager
from pathlib import Path
import sys
import bpy

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import archive, graph, importer, library, project

addon.register()
mat = bpy.data.materials.new("Layer variations")
report = bpy.data.texts.new("Source records")
bitmaps = library.Library(None,256,report,False)
layers = [
    {"_class":"DataLayerColor","uid":12,"label":"Empty","actions":{"items":[]}},
    {"_class":"DataLayerGroup","uid":14,"label":"Collection","subStack":{"items":[
        {"_class":"DataLayerReference","uid":13,"label":"Linked","enabled":False}
    ]}},
    {"_class":"DataLayerColor","uid":15,"label":"No stack","actions":None},
]
data = {"stacks":[{"stack":{"items":layers},"channels":[]}],"sceneMaterialName":"Milk"}
p = project.Project(None,[],[type("Item",(),{"uid":9})()],{9:data},{},0,1)
assert "no local actions" in p.report()
importer.source_rows(mat,data,bitmaps)
a,b,c,d = mat.spp_source
assert not a.blank and a.enabled and a["source_uid"]=="15"
assert b.folder and not b.blank and b["source_uid"]=="14"
assert not c.enabled and not c.blank and c.depth==1 and "no local actions" in c.name
assert d.blank and d.enabled and d["source_uid"]=="12"
print("PASS groups, missing actions, null table, empty action list and source IDs")

# Optional real import through an in-memory variation, without editing any input.
@contextmanager
def without_actions(path):
    with archive.open_project(path) as reader:
        paint = reader.group(reader.group(reader.root)["paint"])
        original = reader.dataset
        def read(addr,*args):
            raw = original(addr,*args)
            if addr==paint["document.bin"]:
                before = bytes(raw)
                raw = before.replace(b"\x07\x00\x00\x00actions",b"\x07\x00\x00\x00omitted")
                assert raw!=before
            return raw
        reader.dataset = read
        yield reader


if "--missing" in sys.argv:
    importer.open_project = without_actions
    try:
        for path in sys.argv[sys.argv.index("--missing")+1:]:
            bpy.ops.wm.read_factory_settings(use_empty=True)
            assert bpy.ops.import_scene.painter_spp(filepath=str(Path(path).resolve()),size="256")=={"FINISHED"}
            obj = bpy.context.active_object
            assert obj and obj.data.polygons
            slots = list(obj.data.materials)
            assert any(graph.get_image(m,1) for m in slots)
            assert any("no local actions" in r.name for m in slots for r in m.spp_source)
            print("PASS missing action field in .spp, assigned materials",len(slots))
    finally:
        importer.open_project = archive.open_project

addon.unregister()
