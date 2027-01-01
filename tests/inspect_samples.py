import sys
from pathlib import Path
from time import perf_counter
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from io_scene_spp.project import load, open_project, walk
from io_scene_spp.textures import CHANNELS,header
import numpy as np


def scan(path,all_pixels):
    start=perf_counter()
    with open_project(path) as archive:
        project=load(archive)
        layers=sum(len(list(walk(st["stack"]["items"]))) for m in project.materials
                   for st in project.sets[m.uid]["stacks"])
        images=0
        for mat in project.materials:
            for flag,addr in project.cache.get(mat.uid,{}).items():
                assert flag in CHANNELS
                data=archive.dataset(addr)
                meta,_=header(data)
                if all_pixels:
                    px=project.data(mat,flag)
                    assert px.shape[:2]==(meta["height"],meta["width"])
                    assert np.isfinite(px).all()
                images+=1
        print(path.stem, project.version,len(project.surfaces),
              sum(len(s.triangles) for s in project.surfaces),
              len(project.materials),layers,images,round(perf_counter()-start,2),flush=True)


if __name__=="__main__":
    print("Sample, version, parts, faces, materials, layers incl. groups, images, seconds")
    for f in sorted(Path("samples").glob("*.spp")):
        scan(f,"--full" in sys.argv)
