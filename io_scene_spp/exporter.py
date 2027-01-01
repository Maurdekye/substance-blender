"""Bake the Blender layer mixer on an isolated UV plane with Cycles."""
import re
import struct
import zlib
from contextlib import contextmanager
from pathlib import Path

import bpy
import numpy as np
from bpy.props import BoolProperty, EnumProperty, StringProperty, IntProperty
from . import graph, projection, padding


def write_png(path,data,bits=8,srgb=False):
    """Write RGB, RGBA or grayscale PNG pixels without applying a view transform."""
    h,w=data.shape[:2]
    fmt=0 if data.ndim==2 else {3:2,4:6}[data.shape[2]]
    with path.open("xb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")

        def chunk(tag,s):
            f.write(struct.pack(">I",len(s)))
            f.write(tag)
            f.write(s)
            f.write(struct.pack(">I",zlib.crc32(s,zlib.crc32(tag))))

        chunk(b"IHDR",struct.pack(">IIBBBBB",w,h,bits,fmt,0,0,0))
        if srgb:
            chunk(b"sRGB",b"\0")
        compressor=zlib.compressobj(4)
        for row in data[::-1]:
            q=np.rint(np.clip(row,0,1)*((1<<bits)-1)).astype(">u2" if bits==16 else "u1")
            buf=compressor.compress(b"\0"+q.tobytes())
            if buf:
                chunk(b"IDAT",buf)
        chunk(b"IDAT",compressor.flush())
        chunk(b"IEND",b"")


def fresh_folder(parent,stem):
    # Folder names are derived from imported labels. Use only simple characters
    # and a fixed prefix. Never open a pre-existing output for writing.
    safe=re.sub(r"[^\w -]","_",stem)[:80].strip() or "Material"
    for n in range(1,10000):
        dest=parent/("SPP "+safe+("" if n==1 else f" {n}"))
        try:
            dest.mkdir()
        except FileExistsError:
            continue
        return dest
    raise ValueError("Choose a different output directory")


@contextmanager
def baker(context,source,size):
    scene=bpy.data.scenes.new("SPP export")
    mesh=obj=mat=image=None
    filtered=[]
    try:
        scene.render.engine="CYCLES"
        scene.cycles.device="CPU"
        scene.cycles.samples=1
        mesh=bpy.data.meshes.new("SPP export")
        mesh.from_pydata([(-1,-1,0),(1,-1,0),(1,1,0),(-1,1,0)],[],[(0,1,2,3)])
        uv=mesh.uv_layers.new(name="UVMap")
        uv.uv.foreach_set("vector",np.array([0,0,1,0,1,1,0,1],np.float32))
        mesh.update()
        obj=bpy.data.objects.new("SPP export",mesh)
        scene.collection.objects.link(obj)
        mat=source.copy()
        mesh.materials.append(mat)
        from .surface import prefilter
        prefilter(mat,size,filtered)
        graph.build(mat)
        tree=mat.node_tree
        output=tree.nodes["SPP Output"]
        emission=tree.nodes.new("ShaderNodeEmission")
        tree.links.new(emission.outputs[0],output.inputs["Surface"])
        target=tree.nodes.new("ShaderNodeTexImage")
        image=bpy.data.images.new("SPP export",width=size,height=size,alpha=True,float_buffer=True)
        image.colorspace_settings.name="Non-Color"
        target.image=image
        tree.nodes.active=target
        target.select=True
        view=scene.view_layers[0]
        view.update()
        view.objects.active=obj
        obj.select_set(True,view_layer=view)

        def channel(key,folder=None,surface=None):
            if surface is not None:
                node=tree.nodes.get(f"SPP {surface} finish {key}")
                if not node:
                    raise ValueError("This material does not generate " + key)
                socket=node.outputs[0]
            elif folder is not None:
                node=tree.nodes.get(f"SPP {folder} {key}")
                if not node or not node.inputs[2].is_linked:
                    raise ValueError("This folder has no " + key + " input")
                socket=node.inputs[2].links[0].from_socket
            elif key=="mask":
                socket=tree.nodes[f"SPP {mat.spp_index} invert"].outputs[0]
            else:
                socket=tree.nodes["SPP result "+key].inputs[0].links[0].from_socket
            tree.links.new(socket,emission.inputs["Color"])
            with context.temp_override(scene=scene,view_layer=view,active_object=obj,
                                       object=obj,selected_objects=[obj],selected_editable_objects=[obj]):
                if bpy.ops.object.bake(type="EMIT",margin=0,save_mode="INTERNAL",use_clear=True)!={"FINISHED"}:
                    raise ValueError("Cycles could not bake "+key)
            rgba=projection.rgba(image)
            if not np.isfinite(rgba).all():
                raise ValueError("Non-finite "+key+" values")
            if folder is not None:
                return rgba
            if key in {"color","glow"}:
                a=rgba[:,:,:3]
                np.maximum(a,0,out=a)
                for y in range(0,size,128):
                    rgb=a[y:y+128]
                    rgb[:]=np.where(rgb<=.0031308,rgb*12.92,1.055*rgb**(1/2.4)-.055)
                return a
            if key=="normal":
                return rgba[:,:,:3]
            # Grayscale channels use the same luminance weighting as the shader.
            return rgba[:,:,:3]@np.array([.2126,.7152,.0722],np.float32)
        yield channel
    finally:
        if obj:
            bpy.data.objects.remove(obj,do_unlink=True)
        if mesh:
            bpy.data.meshes.remove(mesh)
        if mat:
            bpy.data.materials.remove(mat)
        if image:
            bpy.data.images.remove(image)
        for tile in filtered:
            bpy.data.images.remove(tile)
        bpy.data.scenes.remove(scene)


def export(context,mat,folder,size,mode="PBR",dx=False,margin=0):
    mapping=padding.border(padding.coverage(context.scene,mat,size),margin) if margin else ()
    dest=fresh_folder(folder,mat.spp_set or mat.name)
    with baker(context,mat,size) as bake:
        def read(key):
            return padding.apply(bake(key),mapping)

        if mode=="MASK":
            write_png(dest/"Mask.png",read("mask"))
            return dest
        if mode=="COLOR":
            write_png(dest/"BaseColor.png",read("color"),srgb=True)
            return dest
        if mode in {"RGBA","AVATAR"}:
            a=np.empty((size,size,4),np.float32)
            a[:,:,:3]=read("color")
            a[:,:,3]=read("alpha")
            write_png(dest/"BaseColorOpacity.png",a,srgb=True)
            del a
            if mode=="RGBA":
                return dest
            n=read("normal")
            if dx:
                n[:,:,1]=1-n[:,:,1]
            write_png(dest/"Normal.png",n)
            del n
            write_png(dest/"Emission.png",read("glow"),srgb=True)
            write_png(dest/"AmbientOcclusion.png",read("ao"))
        if mode in {"ORM","UNITY","AVATAR"}:
            a=np.empty((size,size,3 if mode=="ORM" else 4),np.float32)
            if mode=="ORM":
                a[:,:,0]=read("ao")
                a[:,:,1]=read("rough")
                a[:,:,2]=read("metal")
                write_png(dest/"OcclusionRoughnessMetallic.png",a)
            else:
                a[:,:,:3]=read("metal")[:,:,None]
                a[:,:,3]=1-read("rough")
                write_png(dest/"MetallicSmoothness.png",a)
            return dest
        for key,label,*_ in graph.CHANNEL_INFO:
            a=read(key)
            if key=="height":
                a=a*.5+.5
            if key=="normal" and dx:
                a[:,:,1]=1-a[:,:,1]
            write_png(dest/(label.replace(" ","")+".png"),a,16 if key=="height" else 8,
                      srgb=key in {"color","glow"})
            del a
    return dest


class SPP_OT_export(bpy.types.Operator):
    bl_idname="spp.export_maps"
    bl_label="Export Texture Maps"
    bl_description="Bake the layered material to new PNG files. Each set goes in a fresh subfolder"

    directory: StringProperty(name="Output folder",subtype="DIR_PATH")
    mode: EnumProperty(name="Maps",items=[("PBR","All eight channels",""),
         ("AVATAR","Avatar textures","Base color + opacity, normal, emission, AO and metallic + smoothness"),
         ("COLOR","Base color",""),("RGBA","Base color + opacity","Straight RGBA"),
         ("MASK","Selected mask",""),
         ("ORM","Occlusion / Roughness / Metallic","RGB channel packing"),
         ("UNITY","Metallic + Smoothness","Metallic RGB, smoothness alpha")])
    size: EnumProperty(name="Map size",items=[(str(2**n),str(2**n)+" px","") for n in range(8,13)],
                       default="2048")
    margin: IntProperty(name="UV padding (px)",min=0,max=64,default=0,
        description="Extend island edges into nearby unused pixels on all meshes in this scene sharing the material")
    dx: BoolProperty(name="DirectX normals",default=False)
    all_sets: BoolProperty(name="All Painter materials on object",default=False)

    @classmethod
    def poll(cls,context):
        obj=context.active_object
        return bool(obj and obj.type=="MESH" and obj.active_material and
                    obj.active_material.spp_ready and context.mode=="OBJECT")

    def invoke(self,context,event):
        self.size=context.active_object.active_material.spp_size
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def draw(self,context):
        self.layout.prop(self,"mode")
        self.layout.prop(self,"size")
        self.layout.prop(self,"margin")
        if self.mode in {"PBR","AVATAR"}:
            self.layout.prop(self,"dx")
        if self.mode!="MASK":
            self.layout.prop(self,"all_sets")

    def execute(self,context):
        ob=context.active_object
        folder=Path(bpy.path.abspath(self.directory))
        if not self.directory or not folder.is_dir():
            self.report({"ERROR"},"Choose an existing output folder")
            return {"CANCELLED"}
        materials=[ob.active_material]
        if self.mode=="MASK":
            layer=graph.selected(ob.active_material)
            if not (layer and layer.mask):
                self.report({"ERROR"},"Select a layer with a mask")
                return {"CANCELLED"}
        elif self.all_sets:
            materials=list(dict.fromkeys(s.material for s in ob.material_slots
                                         if s.material and s.material.spp_ready))
        wm=context.window_manager
        wm.progress_begin(0,len(materials))
        try:
            for i,m in enumerate(materials):
                wm.progress_update(i)
                dest=export(context,m,folder,int(self.size),self.mode,self.dx,self.margin)
        except Exception as exc:
            import traceback
            traceback.print_exc()
            self.report({"ERROR"},"Export incomplete. "+str(exc)[:180])
            return {"CANCELLED"}
        finally:
            wm.progress_end()
        self.report({"INFO"},f"Exported {len(materials)} set(s) under "+str(dest if len(materials)==1 else folder))
        return {"FINISHED"}
