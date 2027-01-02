"""Import, bake and reuse mesh maps. All inputs are local to the project or object."""
import re
import struct

import bpy
from bpy.props import (BoolProperty, EnumProperty, FloatProperty, FloatVectorProperty,
                       IntProperty, PointerProperty, StringProperty)
from bpy_extras.io_utils import ImportHelper
import numpy as np

from . import graph, id_maps, images, mask_tools, mesh_bake, patterns, projection
from .project import load, open_project


NAMES={-1:"Tangent normal",0:"Color ID",1:"Ambient occlusion",2:"Curvature",
       3:"Object normals",4:"Position",5:"Thickness",6:"Height",7:"Bent normals",8:"Opacity"}
SIZES=[(str(1<<i),str(1<<i)+" px","") for i in range(8,12)]


class SPP_MeshMap(bpy.types.PropertyGroup):
    usage: IntProperty()
    image: PointerProperty(type=bpy.types.Image)
    origin: StringProperty()


def active(context):
    ob=context.active_object
    if ob and ob.type=="MESH" and ob.active_material and ob.active_material.spp_ready:
        return ob.active_material


def add(mat,k,rgba,origin):
    name=NAMES[k]
    im=graph.packed(mat.spp_set+" • "+name,rgba,alpha=True)
    entry=mat.spp_mesh_maps.add()
    entry.name=name
    entry.usage=k
    entry.image=im
    entry.origin=origin
    mat.spp_mesh_index=len(mat.spp_mesh_maps)-1
    return im


def unpack(archive,resources,data,mat,cap,directx,*,only_ids=False):
    records=list(data.get("additionalMaps") or [])
    if data.get("normalMapBitmap"):
        records.append(dict(data["normalMapBitmap"],usage=-1))
    count=0
    for record in records:
        k=record.get("usage")
        if only_ids and k!=0:
            continue
        if k not in NAMES or any(e.usage==k and e.origin=="Painter" and e.image for e in mat.spp_mesh_maps):
            continue
        key=re.search(r"[?&]version=([a-f0-9]{40}(?:\.image)?)(?:&|$)",record.get("urlToBitmapRes",""))
        if not key:
            continue
        try:
            data=images.read(archive,resources,key[1])
            px=images.decode(data,cap)
            if k==-1 and directx:
                px[:,:,1]=1-px[:,:,1]
            if k==-1:
                px[px[:,:,3]==0,:3]=(.5,.5,1.)
            add(mat,k,px,"Painter")
            count+=1
        except (ValueError,KeyError,struct.error,RuntimeError,IndexError,ImportError) as exc:
            if mat.spp_report:
                mat.spp_report.write(f"\nSkipped mesh map {NAMES[k]} on {mat.spp_set}. {str(exc)[:110]}")
    if count and mat.spp_report:
        mat.spp_report.write(f"\n{mat.spp_set} • packed {count} mesh maps.")
    return count


def resized(image,size):
    a=projection.rgba(image)
    if a.shape[:2]==(size,size):
        return a
    ys=((np.arange(size)+.5)*len(a)/size).astype(np.int32)
    xs=((np.arange(size)+.5)*a.shape[1]/size).astype(np.int32)
    return a[ys[:,None],xs]


def mask_from(px,mode,key,tolerance,softness):
    rgb=px[:,:,:3]
    if mode=="ID":
        d=np.linalg.norm(rgb-np.array(key,np.float32),axis=2)
        v=1-np.clip((d-tolerance)/max(softness,.0001),0,1)
    elif mode=="LUMA":
        v=rgb@np.array([.2126,.7152,.0722],np.float32)
    elif mode=="EDGES":
        v=np.clip((rgb[:,:,0]-.5)*4,0,1)
    elif mode=="CAVITY":
        v=np.clip((.5-rgb[:,:,0])*4,0,1)
    else:
        v=px[:,:,"RGBA".index(mode)]
    return v


class SPP_OT_mesh_load(bpy.types.Operator,ImportHelper):
    bl_idname="spp.load_mesh_maps"
    bl_label="Read Mesh Maps From .spp"
    bl_options={"UNDO"}
    filter_glob: StringProperty(default="*.spp",options={"HIDDEN"})
    filename_ext=".spp"
    size: EnumProperty(name="Map cap",items=SIZES,default="1024")

    @classmethod
    def poll(cls,context):
        m=active(context)
        return bool(m and m.spp_uid and context.mode=="OBJECT")

    def execute(self,context):
        mat=active(context)
        try:
            with open_project(self.filepath) as archive:
                project=load(archive)
                data=project.sets.get(int(mat.spp_uid))
                if not data or data["sceneMaterialName"]!=mat.get("spp_set_base",mat.spp_set):
                    raise ValueError("Use the project containing the selected texture set")
                if tuple(mat.get("spp_uv_tile",(0,0)))!=(0,0):
                    raise ValueError("This tile needs a local bake. Choose Bake Mesh Maps")
                resources=archive.group(archive.group(archive.root)["resources"])
                n=unpack(archive,resources,data,mat,int(self.size),mat.get("spp_dx",project.normal==0))
            self.report({"INFO"},f"Loaded {n} additional mesh maps for "+mat.spp_set)
            return {"FINISHED"}
        except Exception as exc:
            self.report({"ERROR"},str(exc)[:160])
            return {"CANCELLED"}


class SPP_OT_bake(bpy.types.Operator):
    bl_idname="spp.bake_mesh"
    bl_label="Bake Mesh Maps"
    bl_description="Bake on the active UV material of the evaluated mesh. Other slots on that object can cast occlusion"
    bl_options={"UNDO"}
    size: EnumProperty(name="Map size",items=SIZES,default="512")
    samples: IntProperty(name="AO rays per texel",min=1,max=64,default=8)
    reach: FloatProperty(name="Ray length / mesh size",min=.001,max=10,soft_max=1,default=.25)
    ao: BoolProperty(name="Ambient occlusion",default=False)
    thickness: BoolProperty(name="Thickness",default=False)
    curvature: BoolProperty(name="Curvature",default=True)
    normal: BoolProperty(name="Object normals",default=True)
    position: BoolProperty(name="Position",default=True)
    color_id: BoolProperty(name="Color ID",default=False)
    id_source: EnumProperty(name="Color source",items=id_maps.SOURCES,default="AUTO")
    id_palette: EnumProperty(name="Color generator",items=id_maps.PALETTES,default="HUE")

    @classmethod
    def poll(cls,context):
        return bool(active(context) and context.mode=="OBJECT")

    def invoke(self,context,event):
        return context.window_manager.invoke_props_dialog(self,width=330)

    def draw(self,context):
        for k in ("size","curvature","normal","position","ao","thickness"):
            self.layout.prop(self,k)
        self.layout.prop(self,"color_id")
        if self.color_id:
            self.layout.prop(self,"id_source")
            if self.id_source not in {"VERTEX","MATERIAL"}:
                self.layout.prop(self,"id_palette")
        if self.ao or self.thickness:
            self.layout.prop(self,"reach")
            self.layout.label(text="Ray maps up to 1024 px")
        if self.ao:
            self.layout.prop(self,"samples")

    def execute(self,context):
        ob=context.active_object
        mat=active(context)
        evaluated=ob.evaluated_get(context.evaluated_depsgraph_get())
        wanted={i for i,b in enumerate((self.ao,self.curvature,self.normal,self.position,self.thickness),1) if b}
        wm=context.window_manager
        wm.progress_begin(0,1)
        try:
            if not (wanted or self.color_id):
                raise ValueError("Choose at least one map to bake")
            maps=mesh_bake.bake(evaluated.data,ob.active_material_index,int(self.size),
                                wanted,self.samples,self.reach,wm.progress_update) if wanted else {}
            if self.color_id:
                maps[0],name = id_maps.bake(evaluated,ob.active_material_index,int(self.size),
                                             self.id_source,self.id_palette)
            for k,px in maps.items():
                add(mat,k,px,name if k==0 else "Blender")
            self.report({"INFO"},f"Baked {len(maps)} maps for "+mat.spp_set)
            return {"FINISHED"}
        except (RuntimeError,ValueError) as exc:
            self.report({"ERROR"},str(exc)[:180])
            return {"CANCELLED"}
        finally:
            wm.progress_end()


class SPP_OT_mesh_use(bpy.types.Operator):
    bl_idname="spp.use_mesh_map"
    bl_label="Use Mesh Map"
    bl_options={"UNDO"}
    mode: EnumProperty(items=[("MASK","Mask",""),("LAYER","New layer",""),("REMOVE","Remove entry","")])
    field: EnumProperty(name="Read",items=[(k,n,"") for k,n in (
        ("LUMA","Brightness"),("R","Red / right"),("G","Green / up"),("B","Blue / front"),
        ("A","Alpha"),("EDGES","Convex edges"),("CAVITY","Concave edges"),("ID","Match color ID"))])
    blend: EnumProperty(name="Combine",items=graph.MASK_MODES,default="MULTIPLY")
    key: FloatVectorProperty(name="Color ID",size=3,subtype="COLOR",min=0,max=1,default=(1,0,0))
    tolerance: FloatProperty(name="Tolerance",min=0,max=1.8,default=.05)
    softness: FloatProperty(name="Feather",min=0,max=1,default=.01)
    invert: BoolProperty(name="Invert")
    balance: FloatProperty(name="Balance",min=0,max=1,default=.5)
    contrast: FloatProperty(name="Contrast",min=-1,max=1,default=0)
    blur: FloatProperty(name="Blur (px)",min=0,max=128,soft_max=16,default=0)

    @classmethod
    def poll(cls,context):
        mat=active(context)
        return bool(mat and context.mode=="OBJECT" and mat.spp_mesh_index<len(mat.spp_mesh_maps))

    def draw(self,context):
        layout=self.layout
        layout.prop(self,"field")
        if self.field=="ID":
            layout.prop(self,"key")
            layout.prop(self,"tolerance")
            layout.prop(self,"softness")
        layout.prop(self,"balance")
        layout.prop(self,"contrast")
        layout.prop(self,"invert")
        layout.prop(self,"blur")
        layer=graph.selected(active(context))
        if layer and layer.mask:
            layout.prop(self,"blend")
        if not layer:
            layout.label(text="Creates a new masked fill")

    def invoke(self,context,event):
        if self.mode!="MASK":
            return self.execute(context)
        mat=active(context)
        k=mat.spp_mesh_maps[mat.spp_mesh_index].usage
        self.field={0:"ID",2:"EDGES",3:"G",4:"G"}.get(k,"LUMA")
        return context.window_manager.invoke_props_dialog(self,width=320)

    def execute(self,context):
        mat=active(context)
        entry=mat.spp_mesh_maps[mat.spp_mesh_index]
        if self.mode=="REMOVE":
            mat.spp_mesh_maps.remove(mat.spp_mesh_index)
            mat.spp_mesh_index=max(0,mat.spp_mesh_index-1)
            return {"FINISHED"}
        if not entry.image:
            return {"CANCELLED"}
        if self.mode=="LAYER":
            px=projection.rgba(entry.image)
            key={-1:"normal",1:"ao"}.get(entry.usage,"color")
            if key=="color":
                # Map values are data. Encode once for the color paint image.
                a=px[:,:,:3]
                a[:]=np.where(a<=.0031308,12.92*a,1.055*a**(1/2.4)-.055)
            copy=graph.packed(entry.name+" • Copy",px,color=key=="color",alpha=True)
            if key=="color":
                graph.add_layer(mat,entry.name,paint=copy)
            else:
                layer=graph.add_layer(mat,entry.name)
                mat.spp_ready=False
                try:
                    layer.use_color=False
                    setattr(layer,"use_"+key,True)
                    setattr(layer,"map_"+key,copy)
                finally:
                    mat.spp_ready=True
                graph.build(mat)
            return {"FINISHED"}
        layer=graph.selected(mat)
        size=layer.mask.size[0] if layer and layer.mask else int(mat.spp_size)
        px=resized(entry.image,size)
        value=mask_from(px,self.field,self.key,self.tolerance,self.softness)
        value=patterns.levels(value,self.balance,self.contrast)
        if self.invert:
            value=1-value
        value=patterns.blur(value*px[:,:,3],self.blur)
        im=graph.packed(entry.name+" • Mask",patterns.mask_pixels(value))
        if not layer:
            layer=graph.add_layer(mat,entry.name)
        mask_tools.add_mask(mat,layer,im,entry.name,self.blend)
        return {"FINISHED"}


class SPP_UL_mesh_maps(bpy.types.UIList):
    def draw_item(self,context,layout,data,item,icon,active_data,active_propname,index):
        layout.label(text=item.name,icon="IMAGE_DATA")
        layout.label(text=item.origin)


class SPP_PT_mesh_maps(bpy.types.Panel):
    bl_idname="SPP_PT_mesh_maps"
    bl_label="Mesh Maps"
    bl_parent_id="SPP_PT_layers"
    bl_space_type="VIEW_3D"
    bl_region_type="UI"
    bl_category="Painter"
    bl_options={"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls,context):
        return bool(active(context))

    def draw(self,context):
        layout=self.layout
        m=active(context)
        if m.spp_uid:
            layout.operator("spp.load_mesh_maps",icon="IMPORT")
        layout.operator("spp.bake_mesh",icon="RENDER_STILL")
        if not m.spp_mesh_maps:
            return
        layout.template_list("SPP_UL_mesh_maps","",m,"spp_mesh_maps",m,"spp_mesh_index",rows=4)
        if m.spp_mesh_index>=len(m.spp_mesh_maps):
            return
        im=m.spp_mesh_maps[m.spp_mesh_index].image
        if im:
            layout.label(text=f"{im.size[0]} px • "+im.name)
        row=layout.row(align=True)
        row.operator("spp.use_mesh_map",text="As mask").mode="MASK"
        row.operator("spp.use_mesh_map",text="New layer").mode="LAYER"
        row.operator("spp.use_mesh_map",text="",icon="X").mode="REMOVE"
