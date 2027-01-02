"""Independently open fresh_test.py outputs using h5py. Run on trusted test data only."""
from pathlib import Path
from struct import unpack_from
import sys


def check(folder):
    import h5py
    import numpy as np
    sys.path.append(str(Path(__file__).resolve().parents[1]))
    from io_scene_spp.spp_checksum import checksum
    from io_scene_spp.document import Document
    from io_scene_spp.scene import scene
    from io_scene_spp.spp_layers import identifiers

    files = list(folder.glob("*.spp"))
    assert files
    count = 0
    for path in files:
        with h5py.File(path,"r") as h:
            def verify(name,obj):
                nonlocal count
                if isinstance(obj,h5py.Dataset):
                    assert obj.ndim==1 and obj.dtype==np.uint8
                    assert tuple(obj.attrs["m3_x64_128"])==checksum(bytes(obj[:])),name
                    count += 1
            h.visititems(verify)
            raw = bytes(h["paint/scene.assbin"][:])
            assert unpack_from("<QI",raw,512)==(len(raw)-512,8)
            assert b"file:///" not in raw[:512]
            parts,sets = scene(raw)
            assert parts and {p.material for p in parts}==set(range(len(sets)))
            doc = Document(bytes(h["paint/document.bin"][:])).parse()
            assert [m["sceneMaterialUID"] for m in doc["materials"]]==[s.uid for s in sets]
            assert [m["sceneMaterialName"] for m in doc["materials"]]==[s.name for s in sets]
            ids = list(identifiers(doc))
            assert len(ids)==len(set(ids))
            for item in sets:
                assert f"texture-cache/{item.uid}/3864292196/0" in h
            toc = bytes(h["resources.toc"][:])
            def references(obj):
                if isinstance(obj,dict):
                    url = obj.get("urlToBitmapRes","") or obj.get("urlToVectorialRes","")
                    if url:
                        assert url.encode("utf-16-be") in toc
                        key = url.split("?version=")[-1]
                        assert "resources/"+key in h and "resources/.alg_meta/"+key in h
                    for v in obj.values():
                        references(v)
                elif isinstance(obj,list):
                    for item in obj:
                        references(item)
            references(doc)
    print("PASS h5py verified",count,"datasets in",len(files),"new-model projects")


if __name__=="__main__":
    check(Path(sys.argv[1]))
