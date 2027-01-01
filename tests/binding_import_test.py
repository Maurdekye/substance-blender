"""Use saved colors and object-level slots on copies of the supplied mesh."""
from pathlib import Path
import sys,bpy
import numpy as np
from mathutils import Matrix

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph,projection,slot_tools,color_pick,mask_tools,replay

addon.register()
args=sys.argv[sys.argv.index("--")+1:]
files=[p for p in sorted((root/"samples").glob("*.spp")) if not args or p.stem in args]
assert files,"Put your own project copies in samples/"
for n,path in enumerate(files):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version=0
    assert bpy.ops.import_scene.painter_spp(filepath=str(path),size="256",maps="256")=={"FINISHED"}
    ctx=bpy.context
    src=ctx.active_object
    obj=src.copy()
    obj.data=src.data.copy()
    obj.data.transform(Matrix.Translation((3.,4.,5.)))
    ctx.collection.objects.link(obj)
    ctx.view_layer.objects.active=obj
    obj.shape_key_add(name="Basis")
    obj.shape_key_add(name="Pose")
    assigned=[]
    id_count=0
    for i,entry in enumerate(src.material_slots):
        mat=entry.material
        if not graph.get_image(mat,1):
            continue
        src.active_material_index=obj.active_material_index=i
        prior=bpy.data.materials.new(f"Different name {i}")
        obj.material_slots[i].material=prior
        mapped=slot_tools.assign(obj,src,i,shared=False)
        assert mapped!=mat and mapped==obj.active_material
        assert not mapped.spp_layers
        assigned.append((i,prior.name))
        if mapped.spp_recording:
            assert np.allclose(replay.Target(obj,True).co,replay.Target(src).co)
        co,uv=projection.geometry(obj.data,i)
        e,f=uv[:,1]-uv[:,0],uv[:,2]-uv[:,0]
        index=np.argmax(abs(e[:,0]*f[:,1]-e[:,1]*f[:,0]))
        mesh=obj.data
        polys=np.empty(len(mesh.loop_triangles),np.int32)
        mesh.loop_triangles.foreach_get("polygon_index",polys)
        slots=np.empty(len(mesh.polygons),np.int32)
        mesh.polygons.foreach_get("material_index",slots)
        face=int(polys[slots[polys]==i][index])
        pt=co[index].mean(0)
        hit=color_pick.lookup(mesh,face,pt)
        assert np.allclose(hit,uv[index].mean(0),atol=.001)
        for origin in ("SAVED","ID"):
            mapped.spp_pick_source=origin
            image=color_pick.source(mapped)
            if not image:
                continue
            data=projection.rgba(image)
            x,y=np.minimum((hit*np.array(image.size)).astype(int),np.array(image.size)-1)
            if origin=="ID" and data[y,x,3]<.001:
                continue
            layer=color_pick.fill(obj,mapped,face,pt,"NEW")
            assert mask_tools.coverage(layer)[y,x]>.01
            assert layer.mask.packed_file and not mat.spp_layers
            id_count+=origin=="ID"
        assert bpy.ops.spp.compare_slot()=={"FINISHED"} and obj.active_material==prior
        assert bpy.ops.spp.compare_slot()=={"FINISHED"} and obj.active_material==mapped
    if assigned:
        out=str(root/"work"/f"binding-{n}.blend")
        bpy.ops.wm.save_as_mainfile(filepath=out,check_existing=False)
        bpy.ops.wm.open_mainfile(filepath=out)
        obj=ctx.active_object
        assert len(obj.data.shape_keys.key_blocks)==2
        for i,name in assigned:
            obj.active_material_index=i
            assert obj.active_material.spp_ready and graph.selected(obj.active_material).mask.packed_file
            assert bpy.ops.spp.compare_slot()=={"FINISHED"} and obj.active_material.name==name
    print("PASS",path.name,len(assigned),id_count,flush=True)
addon.unregister()
