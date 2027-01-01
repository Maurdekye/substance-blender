"""Exercise template import, edited packing, filenames, and decoded output after reload."""
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import zlib

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import (graph, mesh_maps, output_maps as maps, output_template as spec,
                          output_ui as ui)


def pixels(path):
    data = path.read_bytes()
    assert data.startswith(b"\x89PNG\r\n\x1a\n")
    pos = 8
    blocks = []
    srgb = False
    while pos<len(data):
        size,kind = struct.unpack_from(">I4s",data,pos)
        body = data[pos+8:pos+8+size]
        crc, = struct.unpack_from(">I",data,pos+8+size)
        assert zlib.crc32(body,zlib.crc32(kind))==crc
        if kind==b"IHDR":
            w,h,bits,mode,_,_,interlace = struct.unpack(">IIBBBBB",body)
            assert not interlace and w==h==256
        if kind==b"sRGB":
            srgb = True
        if kind==b"IDAT":
            blocks.append(body)
        pos += size+12
    assert kind==b"IEND" and pos==len(data)
    rows = np.frombuffer(zlib.decompress(b"".join(blocks)),np.uint8).reshape(h,-1)
    assert not rows[:,0].any()
    n = {0:1,2:3,6:4}[mode]
    array = np.frombuffer(rows[:,1:].tobytes(),">u2" if bits==16 else "u1")
    return array.reshape(h,w,n)[::-1].astype(np.float32)/((1<<bits)-1),bits,srgb


def check(data,expected,limit=.0041):
    error = abs(np.asarray(expected)-data)
    assert error.max()<=limit,(float(error.max()),data.reshape(-1)[:4],expected)


def expect_error(func,*args,**kw):
    try:
        func(*args,**kw)
    except (ValueError,RuntimeError):
        return
    raise AssertionError("Should have been rejected")


def fixture():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.mesh.primitive_plane_add()
    ob = bpy.context.object
    ob.name = "Jacket"
    assert bpy.ops.spp.new_material()=={"FINISHED"}
    mat = ob.active_material
    mat.spp_set = "Lining"
    mat.spp_size = "256"
    layer = graph.add_layer(mat,"Uniform")
    layer.color = (.18,.4,.8)
    for key,value in {"rough":.3,"metal":.8,"alpha":.6,"height":.25,"ao":.4,
                     "normal":(.5,.8,.9),"glow":(.4,.16,.025)}.items():
        setattr(layer,"use_"+key,True)
        setattr(layer,key,value)
    graph.build(mat)
    return mat


def examples():
    return (spec.Output("$mesh_$textureSet_OC(.$udim)",spec.gray("mixed_ao")+
                        spec.gray("rough")+spec.gray("metal")+spec.gray("gloss"),16),
            spec.Output("RGB/$project_$textureSet(_$colorSpace)",spec.rgb("color")+spec.gray("alpha")),
            spec.Output("Normal",spec.rgb("dx"),16),
            spec.Output("Detail",spec.gray("height"),16),
            spec.Output("Rough",spec.gray("rough"),8,True),
            spec.Output("Specular",spec.rgb("specular")),
            spec.Output("Gloss",spec.gray("gloss2")),
            spec.Output("Swizzle",(spec.Channel("color",2),spec.Channel("color",0),spec.Channel("color",1))))


def exercise(folder):
    mat = fixture()
    src = folder/"Local.spexp"
    spec.save(src,examples())
    immutable = src.read_bytes()
    expect_error(spec.save,src,examples())
    assert src.read_bytes()==immutable
    assert spec.encode(spec.read(immutable))==immutable
    for broken in (b"",b"\x00"*50,immutable[:41],immutable[:-1],immutable+b"!"):
        expect_error(spec.read,broken)
    expect_error(spec.encode,(spec.Output("Mask",spec.gray("mask")),))
    drive = "X:"
    for name in ("..","../path","./path",drive+"\\escape","/tmp/escape","dir//name","$unknown"):
        expect_error(spec.encode,(spec.Output(name,spec.gray("color")),))
    malicious = spec.Output("$mesh_$textureSet(.$udim)",spec.gray("rough"))
    path = spec.filename(malicious,project=".",mesh="../bad",texture_set=drive+"/bad",tiled=True)
    assert len(path.parts)==1 and ".." not in path.name and path.name.endswith(".1001.png")
    assert spec.clean("NUL")=="_NUL"
    ctx = bpy.context
    assert bpy.ops.spp.load_output(filepath=str(src))=={"FINISHED"}
    assert bpy.ops.spp.load_output(filepath=str(src))=={"FINISHED"}
    settings = ctx.scene.spp_output
    assert len(settings.templates)==1
    preset = ui.current(settings)
    assert len(preset.maps)==8
    assert [m.kind for m in preset.maps]==["PACK4","RGBA","RGB","GRAY","GRAY","RGB","GRAY","PACK3"]
    assert spec.encode(ui.outputs(settings))==immutable
    assert bpy.ops.spp.output_edit(action="COPY")=={"FINISHED"}
    new = ui.current(settings)
    assert len(settings.templates)==2 and new!=preset
    assert bpy.ops.spp.template_name(title="Repacked")=={"FINISHED"}
    assert ui.current(settings)==new and settings.selected=="Repacked"
    assert bpy.ops.spp.output_edit(action="NEW")=={"FINISHED"}
    assert bpy.ops.spp.template_remove()=={"FINISHED"}
    assert ui.current(settings)==new and len(settings.templates)==2
    # Put smoothness in green and metallic in red.
    new.maps[0].slots[0].source = "metal"
    new.maps[0].slots[1].source = "gloss"
    new.maps[0].slots[2].source = "rough"
    new.maps[0].slots[3].source = "mixed_ao"
    new.maps[0].name = "$mesh_$textureSet_Custom(.$udim)"
    assert bpy.ops.spp.output_edit(action="ADD")=={"FINISHED"}
    ui.active(new).name = "Normal"
    expect_error(maps.prepare,ctx,mat,ui.outputs(settings),ui.options(settings))
    assert bpy.ops.spp.output_edit(action="REMOVE")=={"FINISHED"}
    missing = ui.add_map(new,spec.Output("ID",spec.rgb("id")))
    out = folder/"out"
    out.mkdir()
    settings.directory = str(out)
    settings.margin = 0
    settings.color_space = True
    expect_error(bpy.ops.spp.output)
    assert not list(out.iterdir())
    settings.skip = True
    assert bpy.ops.spp.output()=={"FINISHED"}
    assert len(list(out.rglob("*.png")))==8
    missing.enabled = False
    settings.skip = False
    shape = np.ones((128,128,4),np.float32)
    shape[:,:,:3] = .5
    mesh_maps.add(mat,1,shape,"Test")
    shape[:,:,:3] = (.5,.5,1.)
    mesh_maps.add(mat,-1,shape,"Test")
    scene = str(folder/"Avatar.blend")
    assert bpy.ops.wm.save_as_mainfile(filepath=scene)=={"FINISHED"}
    assert bpy.ops.wm.open_mainfile(filepath=scene,load_ui=False)=={"FINISHED"}
    settings = ctx.scene.spp_output
    mat = ctx.object.active_material
    assert settings.color_space and not settings.skip and len(settings.templates)==2
    assert len(mat.spp_mesh_maps)==2 and len(ui.outputs(settings))==8
    before = len(bpy.data.scenes),len(bpy.data.materials),len(bpy.data.images)
    assert bpy.ops.spp.output()=={"FINISHED"}
    assert before==(len(bpy.data.scenes),len(bpy.data.materials),len(bpy.data.images))
    folder2 = out/"SPP Lining 2"
    plan = maps.prepare(ctx,mat,ui.outputs(settings),ui.options(settings))
    assert {p.relative_to(folder2) for p in folder2.rglob("*.png")}=={j.name for j in plan.ready}
    assert len(plan.ready)==8
    rgb = maps.linear_to_srgb(np.array((.18,.4,.8)))
    rgba,bits,srgb = pixels(folder2/"RGB/Avatar_Lining_sRGB.png")
    assert srgb and bits==8
    check(rgba,(*rgb,.6))
    packed,bits,srgb = pixels(folder2/"Jacket_Lining_Custom.png")
    assert not srgb and bits==16
    check(packed,(.8,.7,.3,.2),.0011)
    check(pixels(folder2/"Normal.png")[0],(.5,.2,.9),.003)
    check(pixels(folder2/"Detail.png")[0],.625,.0001)
    check(pixels(folder2/"Gloss.png")[0],.49)
    check(pixels(folder2/"Swizzle.png")[0],rgb[[2,0,1]])
    check(pixels(folder2/"Specular.png")[0],maps.linear_to_srgb(np.array((.18,.4,.8))*.8+.04*.2))
    rough = pixels(folder2/"Rough.png")[0]
    assert len(np.unique(rough))==2 and abs(rough.mean()-.3)<.0001
    aux = folder2/"Detail.png"
    assert bpy.ops.spp.output_image(filepath=str(aux),key="angle")=={"FINISHED"}
    assert mat.spp_output_images["angle"].image.packed_file
    extra = spec.Output("$textureSet_Angle",spec.gray("angle"))
    plan = maps.prepare(ctx,mat,[extra],ui.options(settings))
    assert len(plan.ready)==1
    dest = maps.write_set(ctx,plan,out,ui.options(settings))
    check(pixels(dest/plan.jobs[0].name)[0],.625)
    new_path = folder/"Changed.spexp"
    assert bpy.ops.spp.save_output(filepath=str(new_path))=={"FINISHED"}
    new_bytes = new_path.read_bytes()
    assert immutable!=new_bytes and immutable==src.read_bytes()
    assert spec.read(new_bytes)[0].channels[0].source=="metal"
    assert len(spec.read(new_bytes))==8
    assert spec.encode(spec.read(new_bytes))==new_bytes
    expect_error(bpy.ops.spp.save_output,filepath=str(new_path))
    assert new_bytes==new_path.read_bytes()


addon.register()
with TemporaryDirectory(dir=root/"work") as name:
    exercise(Path(name))
addon.unregister()
print("PASS output templates, PNG pixels and names, packed slots, mesh maps, reload and overwrite refusal")
