"""Read-only project checks for Blender triangle, face, polygon, island and loop picks."""
from pathlib import Path
import sys

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph, projection, region_mesh, region_raster, region_paint, topology
from collections import Counter
import time

addon.register()
args = sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
files = [p for p in sorted((root/"samples").glob("*.spp")) if not args or p.stem in args]
assert files, "Place project copies under samples/"
total = Counter()
for file in files:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert bpy.ops.import_scene.painter_spp(filepath=str(file), size="256",inputs=False,
                                             polygons=True,unassigned=False)=={"FINISHED"}
    obj = bpy.context.active_object
    mesh = obj.data
    for slot,_ in enumerate(obj.material_slots):
        ids = topology.face_ids(mesh,slot)
        if not len(ids):
            continue
        start = time.monotonic()
        model = region_mesh.Mesh(mesh,slot)
        assert np.array_equal(ids,model.faces)
        total["sets"] += 1
        total["triangles"] += len(ids)
        area = np.linalg.norm(np.cross(model.co[:,1]-model.co[:,0],model.co[:,2]-model.co[:,0]),axis=1)
        a,b = model.uv[:,1]-model.uv[:,0],model.uv[:,2]-model.uv[:,0]
        candidates = np.flatnonzero((area>1.e-10)&(np.abs(a[:,0]*b[:,1]-a[:,1]*b[:,0])>1.e-9))
        if not len(candidates):
            total["no_area"] += 1
            continue
        chosen = candidates[np.linspace(0,len(candidates)-1,min(9,len(candidates))).astype(int)]
        quads = model.quads()
        total["quads"] += len(quads.faces)
        total["islands"] += len(np.unique(model.group("ISLAND")))
        total["meshes"] += len(np.unique(model.group("MESH")))
        for t in chosen:
            actual = model.point3d(ids[t],model.co[t].astype(float).mean(0))
            assert actual is not None and ids[actual]==ids[t],(slot,t,actual)
            assert model.point2d(model.uv[t].astype(float).mean(0)) is not None,(slot,t)
            polygon = model.expand([t],"POLYGON")
            assert np.array_equal(polygon,np.flatnonzero(model.polygons==model.polygons[t]))
            assert t in model.expand([t],"PART")
            assert t in model.expand([t],"ISLAND") and t in model.expand([t],"MESH")
            total["points"] += 1
            if quads.lookup[t]>=0:
                loop = quads.region(t,0)
                assert t in loop and len(loop)%2==0
                total["loop_picks"] += 1
        pixels = region_raster.masks(model.uv,256)
        assert np.isfinite(pixels).all()
        total["nonempty"] += int(pixels.any())
        if pixels.any():
            obj.active_material_index = slot
            mat = obj.active_material
            mat.spp_size = "256"
            cached = graph.get_image(mat,1)
            layer = graph.add_layer(mat,"Test fill")
            opts = bpy.context.window_manager.spp_region
            opts.antialias = False
            mask = region_paint.apply(bpy.context,mat,model.uv,opts)
            assert mask==layer.mask and mask.packed_file and graph.get_image(mat,1)==cached
            assert np.array_equal(projection.rgba(mask)[:,:,0],pixels)
            total["painted"] += 1
        print("TIMING",slot,len(ids),round(time.monotonic()-start,4),flush=True)
    print("PROJECT",total,flush=True)
addon.unregister()
print("PASS project regions",total)
