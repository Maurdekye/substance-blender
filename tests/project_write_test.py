"""Self-contained tests of serialization, new bitmaps and safe file publication."""
from io import BytesIO
from pathlib import Path
from struct import pack, unpack
import sys
from tempfile import TemporaryDirectory

import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from io_scene_spp.archive import open_project
from io_scene_spp.archive_write import Builder, New, contents, save_copy
from io_scene_spp.document import Document
from io_scene_spp.document_write import EditableDocument
from io_scene_spp.spp_checksum import checksum
from io_scene_spp.spp_layers import Layers, identifiers
from io_scene_spp.spp_assets import add_image_urls, cache, compress, image
from io_scene_spp import images, textures


def refuse(operation):
    try:
        operation()
    except (ValueError,OSError):
        return
    raise AssertionError("Invalid operation accepted")


def document(major,revision):
    data = pack("<III",0x1b7c2fdd,major,revision)
    data += pack("<II",18,0) if major else bytes([18])
    r = EditableDocument(data)
    r.version = int(bool(major))
    r.declare("DataDocument",[("layers",19),("uid",12)])
    doc = dict(_class="DataDocument",layers=[],uid=41)
    maker = Layers(r,doc)
    src = maker.bitmap(1,"/stamp?version="+"a"*40+".image")
    uid = maker.layer("Dye • 縫",sources=[src,maker.uniform(128,.5)],
                      mask=maker.mask("/mask"),blends=[maker.blending(1,.7)])
    folder = maker.layer("Folder",children=[uid],enabled=False)
    doc["layers"].extend([folder,maker.layer("Paint",sources=[maker.uniform(1,(.1,.2,.9))])])
    one = r.write(doc)
    reader = EditableDocument(one)
    decoded = reader.read()
    assert reader.write(decoded)==one and decoded["layers"][0]["label"]=="Folder"
    assert not decoded["layers"][0]["enabled"]
    assert decoded["layers"][0]["subStack"]["items"][0]["label"]=="Dye • 縫"
    values = list(identifiers(decoded))
    assert len(values)==len(set(values))
    decoded["layers"][0]["label"] = "Longer UTF-8 text " + "π"*23
    updated = reader.write(decoded)
    assert EditableDocument(updated).read()==decoded
    if major==0xffffffff:
        for offset,value in ((8,82),(12,23),(16,0),(16,1),(20,12)):
            changed = bytearray(updated)
            changed[offset:offset+4] = pack("<I",value)
            refuse(Document(changed).parse)
    return one


def file_checks():
    with TemporaryDirectory(dir=root/"work") as work:
        source = Path(work)/"source.spp"
        dest = Path(work)/"new.spp"
        data = {str(i):New(pack("<I",i)) for i in range(400)}
        data["empty"] = {}
        data["more"] = {"payload":New(b"abcd"*1060000,True),"word":New(b"hello")}
        def writer(stream):
            Builder(stream,None).write_tree(data)
        def verify(archive):
            table = contents(archive)
            assert set(table)==set(data)
            assert archive.dataset(table["more"]["word"].addr)==b"hello"
            assert archive.dataset(table["more"]["payload"].addr)==data["more"]["payload"].data
            assert unpack(">QQ",table["201"].digest)==checksum(data["201"].data)
        with source.open("xb") as f:
            writer(f)
        before = source.read_bytes()
        with open_project(source) as a:
            verify(a)
        def broken(a):
            raise ValueError("simulated failure")
        refuse(lambda:save_copy(source,source,writer,verify))
        refuse(lambda:save_copy(source,dest,writer,broken))
        refuse(lambda:save_copy(source,dest,broken,verify))
        assert list(Path(work).iterdir())==[source]
        save_copy(source,dest,writer,verify)
        with open_project(dest) as a:
            verify(a)
        refuse(lambda:save_copy(source,dest,writer,verify))
        assert source.read_bytes()==before
        race = Path(work)/"competing.spp"
        def conflict(a):
            verify(a)
            with race.open("xb") as f:
                f.write(b"preserve me")
        refuse(lambda:save_copy(source,race,writer,conflict))
        assert race.read_bytes()==b"preserve me" and not list(Path(work).glob("*.tmp"))
    for name in ("..","",".","a/b","nul\0"):
        refuse(lambda:Builder(BytesIO(),None).write_tree({name:New(b"abc")}))


assert __debug__
for pair in ((0,68),(1,78),(1,80),(0xffffffff,81),(1,82),(1,91)):
    document(*pair)
file_checks()
rng = np.random.default_rng(2378)
for shape in ((13,19),(47,56),(1024,1026),(3,4)):
    for dtype in ("u1","<u2","<u4","<u8"):
        values = rng.integers(0,245,shape,dtype=dtype)
        values[1:shape[0]//2] = 13
        values[-1] = 6
        compressed = compress(values)
        assert bytes(textures.lz4(compressed,values.nbytes))==values.tobytes()
for channels in (1,3,4):
    val = rng.random((32,29,channels),dtype=np.float32)
    if channels==1:
        val = val[:,:,0]
    for high in (False,True):
        decoded = images.decode(image(val,high),128)
        actual = decoded[:,:,:channels] if channels!=1 else decoded[:,:,0]
        assert np.max(np.abs(actual-val))<=(.5001/(65535 if high else 255))
    if channels==4:
        val = val[:,:,:3]
    for fmt in ((33327,33324,33323) if channels==1 else (35907,34842,32859)):
        decoded = textures.pixels(cache(val,fmt))
        actual = decoded[:,:,:3] if channels!=1 else decoded[:,:,0]
        if actual.dtype.kind=="u":
            actual = actual.astype(np.float32)/np.iinfo(actual.dtype).max
        assert np.max(np.abs(actual-val))<=.0021
refuse(lambda:image(np.array([[np.nan]])))
refuse(lambda:add_image_urls(pack(">I",0)+b"extra",["bad"]))
print("PASS six document revisions, transaction safety, HDF5 trees, cache and bitmap round trip")
