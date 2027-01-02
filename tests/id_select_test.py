"""Color IDs from attributes and geometry, mask editing and packed save/reopen."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import (graph, id_maps, id_select, mask_stack, mask_tools,
                          mesh_maps, projection, studio, targets)


def check_mesh(ctx):
    obj = ctx.active_object
    assert bpy.ops.spp.new_material()=={"FINISHED"}
    mat = obj.active_material
    mat.spp_size = "256"
    size = 128
    def bake(kind,palette="HUE"):
        return id_maps.bake(obj,obj.active_material_index,size,kind,palette)
    for count in (1,2,31,255,602,1530,2000):
        for mode in ("RANDOM","HUE"):
            rgb = id_maps.colors(count,mode)
            assert len(np.unique(np.rint(rgb*255).astype(np.uint8),axis=0))==count
    assert np.allclose(id_maps.colors(3,"GRAY")[:,0],[0,.5,1])
    px,source = bake("AUTO")
    assert source=="UV islands" and 0<px[:,:,3].mean()<1
    for mode in ("PART","MESH","MATERIAL","ISLAND"):
        p,kind = bake(mode)
        assert p.shape==px.shape and np.array_equal(px[:,:,3],p[:,:,3])
    for domain,name in (("POINT","Crease"),("CORNER","Tint")):
        attr = obj.data.color_attributes.new(name,"BYTE_COLOR",domain)
        obj.data.color_attributes.active_color = attr
        for i,c in enumerate(attr.data):
            c.color_srgb = (1,0,0,1) if i%3 else (0,1,0,1)
        p,source = bake("AUTO")
        assert source=="Vertex color" and p[:,:,2].max()==0 and p[:,:,0].max()>.9 and p[:,:,1].max()>.9
        assert np.allclose(p[:,:,:2].sum(axis=2),p[:,:,3],atol=.001)
    assert bpy.ops.spp.bake_mesh(size="256",color_id=True,curvature=False,position=False,normal=False,
                                 id_source="ISLAND",id_palette="RANDOM")=={"FINISHED"}
    assert id_maps.find(mat)==0 and mat.spp_mesh_maps[0].origin=="UV islands"
    return mat


def selection(mat):
    px = np.zeros((256,256,4),np.float32)
    px[:,:64] = (1.,0.,0.,1.)
    px[:,64:128] = (.8,0.,0.,1.)
    px[:,128:192] = (0.,1.,0.,1.)
    px[:,192:] = (0.,0.,1.,1.)
    px[0] = 0
    im = mesh_maps.add(mat,0,px,"Swatches")
    assert id_select.sample(px,(.1,.5))==(255,0,0)
    assert id_select.sample(px,(1.,1.))==(0,0,255)
    for uv in ((.3,.001),(-1.,0.)):
        try:
            id_select.sample(px,uv)
        except ValueError:
            pass
        else:
            raise AssertionError("Expected an invalid pick")
    layer = studio.insert(mat,"Selection","FILL")
    assert bpy.ops.spp.pick_id(codes="FF0000 00ff00 FF0000")=={"FINISHED"}
    item = mask_stack.active(layer)
    assert item.id_colors=="FF0000 00FF00" and item.id_image==im and item.use_alpha
    assert mask_stack.kind(item)=="Color ID" and not targets.current(mat)[0]
    def row():
        return mask_tools.coverage(layer)[128,::64]
    assert np.allclose(row(),[1,0,1,0])
    item.id_tolerance = .2
    item.id_hardness = .1
    assert 0<row()[1]<1
    item.id_hardness = 1
    assert np.allclose(row(),[1,1,1,0])
    assert not mask_tools.coverage(layer)[0].any()
    item.id_tolerance = 0
    item.id_value = .4
    item.id_background = "GRAY"
    assert np.allclose(row(),[.4,.5,.4,.5],atol=.003)
    item.id_background = "WHITE"
    assert np.allclose(row(),[.4,1,.4,1],atol=.003)
    assert bpy.ops.spp.id_edit(index=1)=={"FINISHED"}
    assert np.allclose(row(),[.4,1,1,1],atol=.003)
    item.id_background = "TRANSPARENT"
    layer.mask = graph.packed("Gray",np.full((256,256,4),.8,np.float32))
    assert np.allclose(row(),[.4,.8,.8,.8],atol=.003)
    assert bpy.ops.spp.pick_id(edit=True,codes="FF0000 0000FF")=={"FINISHED"}
    assert np.allclose(row(),[.4,.8,.8,.4],atol=.003)
    return row().copy()


def reopen(ctx,expected):
    mat = ctx.active_object.active_material
    layer = graph.selected(mat)
    item = mask_stack.active(layer)
    assert item.id_image.packed_file and item.image.packed_file
    assert item.id_colors=="FF0000 0000FF" and item.id_background=="TRANSPARENT"
    assert np.allclose(mask_tools.coverage(layer)[128,::64],expected,atol=.003)
    assert mask_stack.apply(ctx,layer,"DUPLICATE")==1
    item,copy = layer.masks
    assert item.image!=copy.image and item.id_colors==copy.id_colors
    copy.id_colors = "00FF00"
    assert not np.array_equal(projection.rgba(item.image),projection.rgba(copy.image))
    mask_stack.freeze(layer,1)
    assert not layer.masks[1].id_image and targets.current(mat)[0]==layer.masks[1].image
    mask_stack.apply(ctx,layer,"COPY",index=0)
    mat.spp_size = "512"
    layer = studio.insert(mat,"Paste","FILL")
    layer.mask = graph.make_image("Mask",512,0)
    assert mask_stack.apply(ctx,layer,"PASTE")==0
    item = mask_stack.active(layer)
    assert item.id_image and item.image.size[0]==512 and item.id_image.size[0]==256
    item.id_value = .7
    assert np.isclose(projection.rgba(item.image)[256,32,0],.7,atol=.004)


addon.register()
ctx = bpy.context
expected = selection(check_mesh(ctx))
with TemporaryDirectory() as folder:
    path = str(Path(folder)/"Color selection.blend")
    assert bpy.ops.wm.save_as_mainfile(filepath=path,relative_remap=False)=={"FINISHED"}
    assert bpy.ops.wm.open_mainfile(filepath=path)=={"FINISHED"}
    reopen(ctx,expected)
addon.unregister()
print("PASS vertex colors, mesh IDs, editable multi-color selection, copy, freeze and .blend reopen")
