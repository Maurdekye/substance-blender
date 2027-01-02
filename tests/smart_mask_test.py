"""Original presets, saved mask independence, exact reapplication and portable files."""
from pathlib import Path
import sys
import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import (anchors, graph, mask_file, mask_presets, mask_tools, palette,
                          projection, smart_masks, targets, workspace)

addon.register()
ctx = bpy.context
ctx.preferences.filepaths.save_version = 0
obj = ctx.active_object
obj.data.materials.clear()
for i in range(2):
    mat = bpy.data.materials.new("Set "+str(i))
    obj.data.materials.append(mat)
    mat.spp_set = mat.name
    mat.spp_size = "256" if not i else "512"
    graph.initialize(mat,{},(.11,.15,.17))
a,b = obj.data.materials
for p in obj.data.polygons:
    p.material_index = int(p.index==0)
obj.active_material_index = 0
ctx.view_layer.update()
work = root/"work"
portable = work/"wardrobe.sbmask"
blend = work/"wardrobe.blend"


def drop(key,replace=False,**kwargs):
    result = bpy.ops.spp.drop(tab="MASK",key=key,masked=replace,**kwargs)
    assert result=={"FINISHED"},(key,result)
    mat = ctx.active_object.active_material
    layer = graph.selected(mat)
    assert layer and layer.mask and layer.use_mask and layer["_spp_smart"]==key
    assert mat.spp_target==("EFFECT" if layer.masks else "MASK")
    return layer


def save(name,adapt=True):
    assert bpy.ops.spp.smart_save(name=name,adapt=adapt)=={"FINISHED"}
    p = ctx.scene.spp_smart_masks[0]
    cards = palette.entries(ctx,{},"MASK")
    assert cards[0][2]==("ASSET","MASK",p.key) and cards[0][3] and cards[0][1][0]=="smart"
    assert palette.preview(*cards[0][1]).shape==(112,112,4)
    return p.key,smart_masks.read(ctx.scene,p.key)


def coverage(layer):
    a = mask_tools.coverage(layer)
    return 1-a if layer.invert else a


with workspace.override(ctx,workspace.viewport(ctx)):
    layer = drop("STITCH")
    assert len(a.spp_layers)==1 and not layer.paint and not layer.invert
    base = layer.mask
    for key,data in mask_presets.STOCK.items():
        layer = drop(key,True)
        assert layer.mask!=base and len(layer.masks)==len(data["rows"])-1
        value = coverage(layer)
        assert np.isfinite(value).all() and value.min()>=0 and value.max()<=1 and value.max()>.08,key
        assert all(i.live or i.image.packed_file for i in layer.masks)
        assert a.node_tree.nodes["SPP 0 mask"].image==layer.mask
        base = layer.mask
    layer = drop("STITCH",True)
    first = layer.masks[0].image
    base = layer.mask
    layer = drop("STRIPE")
    assert len(layer.masks)==3 and layer.mask==base and layer.masks[0].image==first
    assert layer.masks[1].blend=="MULTIPLY"
    layer = drop("HEM",True)
    assert layer.masks[-1].live and not targets.current(a)[0]
    key,(data,planes) = save("Weathering")
    assert [r["type"] for r in data["rows"]]==["solid","pattern","pattern","levels"]
    assert not planes
    other = drop(key,slot=1)
    assert other.id_data==b and len(other.masks)==3 and other.mask.size[0]==512
    assert all(step.live or step.image.size[0]==512 for step in other.masks)
    assert other.masks[0].image!=layer.masks[0].image
    expected = mask_presets.generate(data["rows"][1]["recipe"],512,smart_masks.target(obj,1))
    assert np.allclose(projection.rgba(other.masks[0].image)[:,:,0],expected,atol=.0021)
    # A single changed byte must survive, even with adaptation requested.
    layer = drop("WEAR",True,slot=0)
    assert smart_masks.capture(obj,layer,"Wear")[0]["rows"][1]["type"]=="pattern"
    single = projection.rgba(layer.masks[0].image)
    single[30,50,:3] += 1/255 if single[30,50,0]<.5 else -1/255
    layer.masks[0].image.pixels.foreach_set(single.ravel())
    layer.masks[0].image.update()
    assert smart_masks.capture(obj,layer,"One pixel")[0]["rows"][1]["type"]=="paint"
    first = layer.masks[0].image
    pixels = projection.rgba(first)
    pixels[40:95,12:41,:3] = .8
    first.pixels.foreach_set(pixels.ravel())
    first.update()
    layer.masks[1].gamma = 1.32
    layer.masks[1].ceiling = .91
    assert bpy.ops.spp.effect(action="PAINT",paint=False)=={"FINISHED"}
    paint = layer.masks[-1]
    px = projection.rgba(paint.image)
    px[80:110,20:70,:3] = .95
    px[80:110,20:70,3] = .37
    paint.image.pixels.foreach_set(px.ravel())
    paint.image.update()
    paint.opacity = .6
    assert bpy.ops.spp.effect(action="FILL",paint=False)=={"FINISHED"}
    layer.masks[-1].value = .6
    layer.masks[-1].visible = False
    layer.invert = True
    before = coverage(layer)
    editable,(data,planes) = save("Weathering")
    assert data["name"]=="Weathering 2"
    assert [r["type"] for r in data["rows"]]==["solid","paint","levels","paint","solid"]
    assert data["invert"] and len(planes)==3*256*256
    assert bpy.ops.spp.smart_export(key=editable,filepath=str(portable))=={"FINISHED"}
    assert mask_file.read(portable)[1:]==(data,planes)
    assert bpy.ops.spp.smart_export(key=editable,filepath=str(work/"wrong.dat"))=={"CANCELLED"}
    assert bpy.ops.spp.smart_edit(key=editable,name="Worn metal")=={"FINISHED"}
    assert smart_masks.read(ctx.scene,editable)[0]["name"]=="Worn metal"
    layer.masks[0].invert = True
    assert not np.allclose(before,coverage(layer))
    copy = graph.add_layer(a,"Independent")
    copy = drop(editable)
    assert np.allclose(before,coverage(copy),atol=.002)
    assert copy.masks[0].image!=first and copy.masks[2].use_alpha
    assert not copy.masks[-1].visible
    assert copy.masks[1].live and np.isclose(copy.masks[1].gamma,1.32)
    assert bpy.ops.spp.smart_edit(key=editable,remove=True)=={"FINISHED"}
    assert not smart_masks.find(ctx.scene,editable)
    assert np.allclose(before,coverage(copy),atol=.002)
    assert bpy.ops.spp.smart_import(filepath=str(portable))=={"FINISHED"}
    key2 = ctx.scene.spp_smart_masks[0].key
    assert key2!=editable
    small = graph.add_layer(a,"Small",mask=graph.make_image("Small",85,0.))
    layer = drop(key2,True)
    assert len(layer.masks)==4 and tuple(layer.mask.size)==(85,85)
    assert all(tuple(s.image.size)==(85,85) for s in layer.masks if s.image)
    # Capture links as independent pixels and keep existing references pointing at this layer.
    layer = graph.add_layer(a,"Linked",mask=graph.make_image("Source",256,1.))
    assert bpy.ops.spp.effect(action="LINK",destination=2,paint=False)=={"FINISHED"}
    linked = coverage(layer)
    k,(linkdata,raw) = save("Reference")
    assert linkdata["rows"][-1]["type"]=="paint" and raw
    assert bpy.ops.spp.drop(tab="MASK",key="missing")=={"CANCELLED"}
    assert layer.masks[-1].anchor
    dest = drop("DOTS",True,row=2)
    assert not np.allclose(linked,coverage(layer))
    assert anchors.resolve(a,layer.masks[-1].anchor)[1]==dest
    copied = drop(k,True,row=0)
    assert not copied.masks[-1].anchor and np.allclose(linked,coverage(copied),atol=.003)
    # A corrupt file must not change the shelf or paint destination.
    invalid = work/"bad.sbmask"
    invalid.write_bytes(portable.read_bytes()[:-1])
    count = len(ctx.scene.spp_smart_masks)
    assert bpy.ops.spp.smart_import(filepath=str(invalid))=={"CANCELLED"}
    assert len(ctx.scene.spp_smart_masks)==count and graph.selected(a)==copied
    assert bpy.ops.wm.save_as_mainfile(filepath=str(blend),check_existing=False)=={"FINISHED"}

assert bpy.ops.wm.open_mainfile(filepath=str(blend))=={"FINISHED"}
assert len(ctx.scene.spp_smart_masks)==count
with workspace.override(ctx,workspace.viewport(ctx)):
    layer = drop(key2,True)
    assert np.allclose(coverage(layer),before,atol=.002)
    assert all(step.live or step.solid or step.image.packed_file for step in layer.masks)
    assert bpy.ops.spp.smart_use(key="STRIPE",replace=True)=={"FINISHED"}
    assert len(layer.masks)==2 and layer.masks[0].recipe
    assert bpy.ops.spp.add(kind="PAINT")=={"FINISHED"}
    m = ctx.active_object.active_material
    layer = drop("PIPING")
    assert m.spp_preview and m.node_tree.nodes.get("SPP mask preview")
    targets.select(ctx,m,m.spp_index,"CONTENT",paint=True)
    assert not m.spp_preview and ctx.tool_settings.image_paint.canvas==layer.paint
    assert bpy.ops.spp.edit(action="EXIT")=={"FINISHED"}
    assert bpy.ops.spp.mask_item(action="REMOVE")=={"FINISHED"}
    assert "_spp_smart" not in layer
addon.unregister()
print("PASS",len(mask_presets.STOCK),"smart masks, paint, Levels, links, copy, different resolutions, portable file and .blend reload")
