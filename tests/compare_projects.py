"""Compare the same private fixed edit in Blender and a trusted copy of Painter."""
from pathlib import Path
import json
import sys

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root),str(root/"tests")]
from io_scene_spp import archive, graph, images, project, projection
from reference_data import fingerprint


def pixels(path):
    image = bpy.data.images.load(str(path),check_existing=False)
    try:
        image.colorspace_settings.name = "Non-Color"
        return projection.rgba(image)
    finally:
        bpy.data.images.remove(image)


def unpack(path,name):
    with archive.open_project(path) as src:
        parsed = project.load(src)
        mat, = [m for m in parsed.materials if parsed.sets[m.uid]["sceneMaterialName"]==name]
        stack, = parsed.sets[mat.uid]["stacks"]
        rows = stack["stack"]["items"]
        outline = [(depth,row["_class"],row.get("label",""),row.get("enabled",True),
                    bool(row.get("maskActions")),row.get("maskEnabled",True))
                   for depth,row in project.walk(rows)]
        top = rows[-1]
        resources = src.group(src.group(src.root)["resources"])
        result = []
        for field in ("actions","maskActions"):
            fill, = [a for a in top[field]["items"] if a["enabled"]]
            assert fill["_class"]=="DataActionFill"
            ref, = [s for s in fill["sources"] if images.resource(s) and
                    (field=="maskActions" or s["channelTypes"]&1)]
            result.append(images.decode(images.read(src,resources,images.resource(ref)),256))
        return outline,result[0],result[1][:,:,0]


def difference(key,a,b,limit):
    assert a.shape==b.shape,(key,a.shape,b.shape)
    err = np.abs(a-b)
    assert np.isfinite(err).all()
    print(key,"mean %.7f p95 %.7f max %.7f"%(err.mean(),np.percentile(err,95),err.max()))
    assert err.max()<=limit,(key,float(err.max()),limit)


def compare(case,local):
    info = json.loads((case/"case.json").read_text(encoding="utf8"))
    for filename in ("source.spp","blender.spp","stamp.png","mask.png","expected.png"):
        assert fingerprint(case/filename)==info["sha256"][filename]
    label = info["set"]
    out = case/"blender.spp"
    outline,paint,mask = unpack(out,label)
    assert outline[0][2]==info["layer"] and outline[0][3:]==(True,True,True)
    difference("stamp",paint,pixels(case/"stamp.png"),1/255)
    difference("mask",mask,pixels(case/"mask.png")[:,:,0],1/255)
    # Compare the embedded preview to the independent PNG made before export.
    with archive.open_project(out) as source:
        doc = project.load(source)
        mat, = [m for m in doc.materials if str(m.uid)==info["uid"]]
        data = doc.data(mat,1)
        image = graph.convert("Comparison",1,data,256,doc.normal==0)
        try:
            cached = projection.rgba(image)[:,:,:3]
        finally:
            bpy.data.images.remove(image)
        difference("saved preview",cached,pixels(case/"expected.png")[:,:,:3],1.01/255)
    if local:
        return
    for variant in ("painter","reopened"):
        other,p,m = unpack(case/variant/"result.spp",label)
        assert outline==other,variant+" layer hierarchy or visibility changed"
        difference(variant+" paint",paint,p,1.01/255)
        difference(variant+" mask",mask,m,1.01/255)
    native = pixels(case/"painter"/"appearance.png")[:,:,:3]
    imported = pixels(case/"reopened"/"appearance.png")[:,:,:3]
    difference("both rendered in Painter",native,imported,1.01/255)
    difference("Blender vs Painter",cached,native,1.01/255)


if __name__=="__main__":
    assert bpy.app.background and __debug__
    args = sys.argv[sys.argv.index("--")+1:]
    parent = root/args[0]
    cases = [parent] if (parent/"case.json").exists() else sorted(p.parent for p in parent.glob("*/case.json"))
    assert cases
    local = "--local-only" in args
    for directory in cases:
        print("Comparison",directory.name[:12],flush=True)
        compare(directory,local)
    print("PASS","local file checks only" if local else "Painter reference comparison",len(cases))
