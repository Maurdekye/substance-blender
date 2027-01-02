"""Build a small original four-tile document for disposable Blender tests."""
import numpy as np

from io_scene_spp import project_base, project_create, scene, scene_write, uv_tiles


POINTS = ((0,0),(1,0),(0,1),(1,1))


def make(path,coords=POINTS):
    labels = ("Scarlet","Citrus","Mint","Ocean")
    palette = ((.75,.06,.06),(.83,.51,.12),(.09,.77,.19),(.07,.19,.81))
    points = sorted(coords,key=uv_tiles.number)
    uv = np.float32([[.0625,.0625],[.9375,.0625],[.9375,.9375],[.0625,.9375]])
    parts = []
    labels = [labels[i%4]+" "+str(i) for i in range(len(points))]
    palette = [palette[i%4] for i in range(len(points))]
    for label,(u,v) in zip(labels,points):
        co = np.float32([[u,0,v],[u+.95,0,v],[u+.95,0,v+.95],[u,0,v+.95]])
        parts.append(scene_write.Part(label,0,co,np.tile([0,-1,0],(4,1)),[uv+np.float32((u,v))],
                                      np.int32([[0,1,2],[0,2,3]])))
    uid = 13579
    copy = project_create.NewProject(parts,[scene.Material("Panels",uid,(.4,.4,.4))],[256])
    copy.reader.declare("DataUVTile",(("active",10),("description",16),("indices",6),("label",16),
                                      ("resolutionLog2",6),("resolutionOverridden",10)))
    copy.doc["projectWorkflow"] = 2
    mat = copy.sets[uid]
    mat["useUVTiles"] = True
    copy.views.root[str(uid)] = {uv_tiles.cache_key(p):{} for p in points}
    for label,color,xy in zip(labels,palette,points):
        mat["uvTiles"].append(dict(_class="DataUVTile",active=True,description=label,indices=xy,
                                   label="",resolutionLog2=(0,0),resolutionOverridden=False))
        layer = copy.layers.layer(label,[copy.layers.uniform(1,color)])
        copy.layers.restrict_tiles(layer,[p for p in points if p!=xy])
        copy.stack(uid)["stack"]["items"].append(layer)
        rgb = np.broadcast_to(project_base.encode(color),(256,256,3))
        copy.views.update(uid,1,rgb,xy)
    copy.save(None,path)
    return palette
