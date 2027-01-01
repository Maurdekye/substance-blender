"""Optional HDF5 cross-check of private cases from project_copy_test.py.

Run in regular Python with h5py and NumPy. Neither h5py nor Painter is used
by the add-on itself. Only inspect trusted, locally generated test files.
"""
from collections import Counter
import json
from pathlib import Path
import sys

import h5py
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from io_scene_spp.spp_checksum import checksum
from io_scene_spp.document import Document
from reference_data import fingerprint


def check(case):
    info = json.loads((case/"case.json").read_text(encoding="utf8"))
    for name in ("blender.spp","source.spp","mask.png","stamp.png","expected.png"):
        assert fingerprint(case/name)==info["sha256"][name],name
    counts = Counter()
    with h5py.File(case/"source.spp","r") as original,h5py.File(case/"blender.spp","r") as result:
        old,new = set(),set()
        original.visit(old.add)
        result.visit(new.add)
        assert old<=new,"A source object disappeared"
        parsed = []
        for f in (original,result):
            reader = Document(bytes(f["paint/document.bin"][:]))
            doc = reader.parse()
            parsed.append(doc)
        members = [m for m in parsed[1]["materials"] if str(m["sceneMaterialUID"])==info["uid"]]
        assert len(members)==1
        top = members[0]["stacks"][0]["stack"]["items"].pop()
        assert top["label"]==info["layer"] and top["enabled"] and top["maskEnabled"]
        assert parsed[0]==parsed[1],"An existing layer, material or setting changed"
        channel = "0" if reader.indexed_channels() else "1"
        prefix = "texture-cache/"+info["uid"]+"/"
        allowed = {"paint/document.bin","resources.toc","texture-cache/header"}
        for path in sorted(new):
            child = result[path]
            if isinstance(child,h5py.Group):
                continue
            assert child.ndim==1 and child.dtype==np.uint8
            sig = child.attrs["m3_x64_128"]
            if path in old and np.array_equal(sig,original[path].attrs["m3_x64_128"]):
                assert child.shape==original[path].shape and child.dtype==original[path].dtype
                for i in range(0,len(child),4*1024*1024):
                    section = slice(i,i+4*1024*1024)
                    assert np.array_equal(child[section],original[path][section]),path
                counts["retained"] += 1
                continue
            assert tuple(sig)==checksum(bytes(child[:])),path
            if path.startswith(prefix):
                assert path.rsplit("/",1)[1] in {"list",channel},path
            elif path not in allowed:
                assert path not in old and path.startswith("resources/") and path.endswith(".image"),path
            counts["edited" if path in old else "added"] += 1
        for stack in (top["actions"],top["maskActions"]):
            fill, = stack["items"]
            ref, = fill["sources"]
            url = ref["bitmap"]["urlToBitmapRes"]
            key = url.split("?version=")[1]
            assert url.encode("utf-16-be") in bytes(result["resources.toc"][:])
            assert "resources/"+key in new and "resources/.alg_meta/"+key in new
    return counts


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("This test needs assertions enabled")
    parent = Path(sys.argv[1])
    projects = [parent] if (parent/"case.json").exists() else sorted(p.parent for p in parent.glob("*/case.json"))
    assert projects
    total = Counter()
    for case in projects:
        detail = check(case)
        print("VERIFIED",case.name[:12],dict(detail),flush=True)
        total.update(detail)
    print("PASS independent HDF5",len(projects),dict(total))
