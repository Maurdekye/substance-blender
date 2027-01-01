import sys,time
from pathlib import Path
import bpy
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph
addon.register()
args=sys.argv[sys.argv.index("--")+1:]
files=sorted((root/'samples').glob('*.spp'))
assert files,"Add local projects to samples/"
for path in files:
    if args and path.stem not in args:
        continue
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.import_scene.painter_spp(filepath=str(path),size="256")
    obj=bpy.context.active_object
    print("START",path.name,flush=True)
    for i,m in enumerate(obj.data.materials):
        t=time.perf_counter()
        obj.active_material_index=i
        m.spp_rebuild_size="256"
        assert bpy.ops.spp.rebuild_stack()=={'FINISHED'}
        assert not bpy.ops.spp.rebuild_stack.poll()
        layers=m.spp_layers
        assert len(layers)==1+len(m.spp_source) and layers[0].folder
        assert all(layer.depth==row.depth+1 and layer.folder==row.folder
                   for layer,row in zip(layers[1:],m.spp_source))
        assert all(layer.mask for layer,row in zip(layers[1:],m.spp_source) if row.masked)
        assert all(not layer.depth or (layers[k-1].depth>=layer.depth or
                   (layers[k-1].folder and layers[k-1].depth==layer.depth-1))
                   for k,layer in enumerate(layers) if k>0)
        layers[0].visible=False
        assert m.node_tree.nodes["SPP 0 opacity"].inputs[1].default_value==0
        layers[0].visible=True
        assert m.node_tree.nodes["SPP 0 opacity"].inputs[1].default_value==1
        print("STACK",m.spp_set,len(layers)-1,sum(l.folder for l in layers)-1,
              sum(bool(l.paint) for l in layers),sum(bool(l.mask) for l in layers),
              sum("Initial mask" in l.note for l in layers),sum("No supported" in l.note for l in layers),
              round(time.perf_counter()-t,2),flush=True)
    fp=str(root/'work'/'stack.blend')
    bpy.ops.wm.save_as_mainfile(filepath=fp,check_existing=False)
    bpy.ops.wm.open_mainfile(filepath=fp)
    for m in bpy.context.active_object.data.materials:
        assert len(m.spp_layers)==len(m.spp_source)+1
        assert all(not im or im.packed_file for l in m.spp_layers for im in (l.mask,l.paint))
        m.spp_layers[0].opacity=.25
        assert m.node_tree.nodes['SPP 0 opacity'].inputs[1].default_value==.25
    print("PASS",path.name,flush=True)
addon.unregister()
