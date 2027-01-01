"""Bake known layer values in an isolated scene. Check PNGs via Blender's OpenImageIO."""
from pathlib import Path
import sys
import tempfile
import bpy
import numpy as np
import OpenImageIO as oiio

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph,projection
addon.register()
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version=0
bpy.ops.mesh.primitive_plane_add()
ctx=bpy.context
ob=ctx.object
base=bpy.data.materials.new("Existing")
base.diffuse_color=(.2,.2,.2,1)
ob.data.materials.append(base)
assert bpy.ops.spp.new_material()=={"FINISHED"}
mat=ob.active_material
assert mat!=base and ob.data.materials[0]==base
mat.spp_size="256"
layer=graph.add_layer(mat,"Test Fill")
layer.color=(1.,0.,0.)
layer.use_rough=True
layer.rough=.25
layer.use_metal=True
layer.metal=.8
layer.use_ao=True
layer.ao=.4
layer.use_height=True
layer.height=.125
layer.use_normal=True
layer.normal=(.5,.75,1.)
layer.use_alpha=True
layer.alpha=.6
layer.use_glow=True
layer.glow=(0,0,1)
layer.opacity_color=.5
for key,*_ in graph.CHANNEL_INFO:
    assert bpy.ops.spp.channel(channel=key)=={"FINISHED"}
    canvas=ctx.tool_settings.image_paint.canvas
    assert canvas==(layer.paint if key=="color" else getattr(layer,"map_"+key))
    assert canvas.packed_file
    bpy.ops.spp.edit(action="EXIT")
layer.map_rough.pixels[:4]=(1,1,1,1)
layer.map_rough.update()
assert bpy.ops.spp.make_mask(kind="WHITE")=={"FINISHED"}
assert bpy.ops.spp.make_mask(kind="GRADIENT",scale=1,scale_y=1,blend="MULTIPLY")=={"FINISHED"}
layer.masks[0].visible=False
assert bpy.ops.spp.edit(action="DUPLICATE")=={"FINISHED"}
a,b=mat.spp_layers
assert a.name=="Test Fill copy" and b.name=="Test Fill"
assert a.paint!=b.paint and a.mask!=b.mask and a.masks[0].image!=b.masks[0].image
assert a.map_rough!=b.map_rough and a.map_rough.pixels[0]>.95
a.map_rough.pixels[:4]=(0,0,0,1)
a.map_rough.update()
assert b.map_rough.pixels[0]>.95
b.visible=False
mat.spp_set="../NUL:*? evil"
mat.spp_preview=True
mat.spp_display_ao=True
assert mat.node_tree.nodes["SPP Output"].inputs[0].links[0].from_node.type=="EMISSION"


def read(name):
    f=oiio.ImageInput.open(str(dest/(name+".png")))
    assert f is not None,name
    try:
        return f.read_image(format=oiio.FLOAT)
    finally:
        f.close()


def inventory():
    return (ctx.scene,ctx.object,ctx.object.active_material,ctx.scene.render.engine,
            tuple(ctx.selected_objects),len(bpy.data.materials),len(bpy.data.scenes),
            len(bpy.data.meshes),len(bpy.data.images),len(bpy.data.objects))


before=inventory()
with tempfile.TemporaryDirectory(dir=root/"work") as folder:
    old=set()
    for mode in ("PBR","COLOR","MASK","ORM","UNITY","RGBA","AVATAR"):
        if mode=="MASK":
            a.masks[0].visible=True
        assert bpy.ops.spp.export_maps(directory=folder,size="256",mode=mode,dx=True,margin=8 if mode=="AVATAR" else 0)=={"FINISHED"}
        dirs=set(Path(folder).iterdir())
        assert len(dirs-old)==1
        dest=(dirs-old).pop()
        old=dirs
        assert dest.parent==Path(folder) and dest.is_dir()
        assert inventory()==before and mat.spp_preview and mat.spp_display_ao
        if mode=="MASK":
            px=read("Mask")
            assert px[128,1]<.03 and px[128,254]>.97
            a.masks[0].visible=False
        elif mode in {"RGBA","AVATAR"}:
            px=read("BaseColorOpacity")[128,128]
            assert abs(float(px[3])-.6)<.01
            assert np.allclose(px[:3]/px[3],[.798,.349,.349],atol=.015) or np.allclose(
                px[:3],[.798,.349,.349],atol=.015),px
            if mode=="AVATAR":
                assert len(list(dest.glob("*.png")))==5
                assert np.allclose(read("Normal")[128,128],[.5,.25,1],atol=.012)
                assert np.allclose(read("Emission")[128,128],[0,0,1],atol=.012)
                assert np.allclose(read("AmbientOcclusion")[128,128],.4,atol=.012)
                assert abs(float(read("MetallicSmoothness")[128,128,3])-.75)<.01
        elif mode=="ORM":
            assert np.allclose(read("OcclusionRoughnessMetallic")[128,128],[.4,.25,.8],atol=.012)
        elif mode=="UNITY":
            # OIIO can return premultiplied RGB for an RGBA file.
            assert abs(float(read("MetallicSmoothness")[128,128,3])-.75)<.01
        else:
            color=read("BaseColor")[128,128]
            assert np.allclose(color,[.798,.349,.349],atol=.01),color
            if mode=="PBR":
                assert len(list(dest.glob("*.png")))==8
                for name,expected in (("Metallic",.8),("AmbientOcclusion",.4),("Roughness",.25),
                                      ("Height",.5625),("Opacity",.6),("Emission",[0,0,1]),
                                      ("Normal",[.5,.25,1])):
                    v=read(name)[128,128]
                    assert np.allclose(v,expected,atol=.012),(name,v,expected)
file=str(root/"work"/"export.blend")
bpy.ops.wm.save_as_mainfile(filepath=file,check_existing=False)
bpy.ops.wm.open_mainfile(filepath=file)
a,b=bpy.context.object.active_material.spp_layers
assert a.map_rough.pixels[0]<.01 and b.map_rough.pixels[0]>.95
addon.unregister()
print("PASS eight channel canvases, independent copies, PNG outputs and scene isolation")
