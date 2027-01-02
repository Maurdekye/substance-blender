"""UV and object-space image fills. Keep the source and each previous paint canvas."""
import json
import math

import bpy
import numpy as np
from bpy.props import BoolProperty, EnumProperty, FloatProperty

from . import channels, graph, patterns, projection


KEYS=("channel","component","mapping","repeat_u","repeat_v","scale_u","scale_v","u","v",
      "rotation","sharpness","gain","invert","flip_green")


def original(layer,ref):
    """Preserve a 2D image fill's mapping for later changes."""
    su,sv=ref.scale
    if su<=0 or sv<=0:
        return
    layer.fill_image=ref.image
    layer.fill_settings=json.dumps(dict(channel="mask" if ref.role=="Mask" else "color",component="LUMA",mapping="UV",
        repeat_u=bool(ref.wrap&1),repeat_v=bool(ref.wrap&2),scale_u=su,scale_v=sv,
        u=ref.offset[0],v=ref.offset[1],rotation=ref.angle,sharpness=4.,gain=ref.opacity,
        invert=False,flip_green=False))


def sample(source,coords,op):
    xy=coords-np.asarray([.5+op.u,.5+op.v])
    c,s=math.cos(op.rotation),math.sin(op.rotation)
    xy=xy@np.array([[c,-s],[s,c]])*[op.scale_u,op.scale_v]+.5
    if op.repeat_u:
        xy[:,0]%=1
    if op.repeat_v:
        xy[:,1]%=1
    px=projection.sample(source,xy)
    px[((xy<0)|(xy>1)).any(1)]=0
    return px


def triplanar(obj,source,out,op):
    size=len(out)
    positions,uv=projection.geometry(obj.data,obj.active_material_index)
    if not len(uv):
        raise ValueError("No faces for this material")
    lo=positions.min((0,1))
    hi=positions.max((0,1))
    xyz=(positions-(lo+hi)*.5)/max(float((hi-lo).max()),1e-8)+.5
    normals=np.cross(xyz[:,1]-xyz[:,0],xyz[:,2]-xyz[:,0])
    weights=np.abs(normals.astype(float))
    weights/=np.maximum(weights.max(1,keepdims=True),1e-30)
    weights=weights**op.sharpness
    weights/=np.maximum(weights.sum(1,keepdims=True),1e-30)

    def flush(batch):
        y,x,p,f=map(np.concatenate,zip(*batch))
        values=np.zeros((len(p),4),np.float32)
        for k,axes in enumerate(((1,2),(0,2),(0,1))):
            scale=weights[f,k]
            if not np.any(scale>0):
                continue
            pixels=sample(source,p[:,axes],op)
            pixels[:,:3]*=pixels[:,3:4]
            values+=pixels*scale[:,None]
        a=values[:,3:4]
        np.divide(values[:,:3],a,out=values[:,:3],where=a>0)
        out[y,x]=values

    batch=[]
    length=0
    total=0
    for i,tri in enumerate(uv):
        for y,x,w in projection.fragments(tri,size):
            batch.append((y,x,w@xyz[i],np.full(len(y),i,np.int32)))
            total+=len(y)
            length+=len(y)
            if length>=65536:
                flush(batch)
                batch=[]
                length=0
    if batch:
        flush(batch)
    if not total:
        raise ValueError("No covered pixels on this tile")


def evaluate(obj,image,op,size):
    source=projection.rgba(image)
    if not np.isfinite(source).all():
        raise ValueError("Invalid image values")
    out=np.zeros((size,size,4),np.float32)
    if op.mapping=="TRI":
        if op.channel=="normal":
            raise ValueError("Use a UV fill for tangent-space normal maps")
        triplanar(obj,source,out,op)
    else:
        u=(np.arange(size)+.5)/size
        for start in range(0,size,64):
            xy=np.stack(np.meshgrid(u,u[start:start+64]),axis=-1)
            out[start:start+64]=sample(source,xy.reshape(-1,2),op).reshape(-1,size,4)
    if op.channel=="normal":
        if op.flip_green:
            out[:,:,1]=1-out[:,:,1]
        if op.rotation:
            c,s=math.cos(op.rotation),math.sin(op.rotation)
            out[:,:,:2]=(out[:,:,:2]-.5)@np.array([[c,s],[-s,c]])+.5
    if op.channel not in {"color","glow","normal"}:
        if op.component=="LUMA":
            mono=out[:,:,:3]@np.array([.2126,.7152,.0722],np.float32)
        else:
            mono=out[:,:,"RGBA".index(op.component)].copy()
        if op.invert:
            mono=1-mono
        if op.channel=="mask" and op.component!="A":
            mono*=out[:,:,3]
        if op.channel=="height":
            mono=2*mono-1
        out[:,:,:3]=mono[:,:,None]
    return out


def canvases(name,pixels,op):
    key=op.channel
    if key=="color":
        return {"paint":graph.packed(name,pixels,color=True,alpha=True)}
    if key=="mask":
        pixels[:,:,3]=1
        return {"mask":graph.packed(name,pixels)}
    # Keep source coverage separate so a hand-painted mask remains editable.
    result={}
    if key!="alpha" and (op.component!="A" or key in {"normal","glow"}) and np.min(pixels[:,:,3])<.999:
        coverage=np.ones_like(pixels)
        coverage[:,:,3]=pixels[:,:,3]
        result["paint"]=graph.packed(name+" • Coverage",coverage,color=True,alpha=True)
    elif key!="alpha":
        result["paint"]=None
    pixels[:,:,3]=1
    result["map_"+key]=graph.packed(name,pixels,color=key=="glow",floating=key=="height")
    return result


class SPP_OT_fill_image(bpy.types.Operator):
    bl_idname="spp.image_fill"
    bl_label="Image Fill"
    bl_description="Map an image to a new editable layer. Revised fills keep the previous layer hidden"
    bl_options={"UNDO"}

    edit: BoolProperty(default=False,options={"HIDDEN"})
    use_stamp: BoolProperty(default=False,options={"HIDDEN","SKIP_SAVE"})
    channel: EnumProperty(name="Destination",items=[(k,n,"") for k,n,*_ in graph.CHANNEL_INFO]+
                          [("mask","Mask on a new fill","")])
    component: EnumProperty(name="Read",items=[("LUMA","Brightness",""),("R","Red",""),("G","Green",""),
                                               ("B","Blue",""),("A","Alpha","")])
    mapping: EnumProperty(name="Projection",items=[("UV","UV","Use the active UV map"),
                          ("TRI","Triplanar","Blend three object-space planes into the UV texture")])
    repeat_u: BoolProperty(name="Repeat U",default=True)
    repeat_v: BoolProperty(name="Repeat V",default=True)
    scale_u: FloatProperty(name="Tiles U",min=.001,max=8192,soft_max=32,default=1)
    scale_v: FloatProperty(name="Tiles V",min=.001,max=8192,soft_max=32,default=1)
    u: FloatProperty(name="Offset U",soft_min=-1.,soft_max=1.)
    v: FloatProperty(name="Offset V",soft_min=-1.,soft_max=1.)
    rotation: FloatProperty(name="Angle",subtype="ANGLE")
    sharpness: FloatProperty(name="Blend sharpness",min=1,max=32,default=4)
    gain: FloatProperty(name="Strength",min=0,max=1,default=1)
    invert: BoolProperty(name="Invert")
    flip_green: BoolProperty(name="DirectX normal input")

    @classmethod
    def poll(cls,context):
        obj=context.active_object
        return bool(obj and obj.type=="MESH" and obj.active_material and obj.active_material.spp_ready
                    and context.mode=="OBJECT")

    def invoke(self,context,event):
        if self.edit:
            layer=graph.selected(context.active_object.active_material)
            if not layer or not layer.fill_image or not layer.fill_settings:
                return {"CANCELLED"}
            data=json.loads(layer.fill_settings)
            for name in KEYS:
                setattr(self,name,data[name])
        return context.window_manager.invoke_props_dialog(self,width=340)

    def draw(self,context):
        layout=self.layout
        if self.edit:
            layout.label(text="Reproject as a copy. Earlier paint stays hidden.")
        else:
            layout.prop(self,"channel")
        if self.channel=="normal":
            layout.prop(self,"flip_green")
        elif self.channel not in {"color","glow"}:
            layout.prop(self,"component")
            layout.prop(self,"invert")
        layout.prop(self,"mapping")
        if self.mapping=="TRI":
            layout.prop(self,"sharpness")
        for axis in ("u","v"):
            row=layout.row(align=True)
            row.prop(self,"scale_"+axis)
            row.prop(self,"repeat_"+axis)
        layout.prop(self,"rotation")
        layout.prop(self,"u")
        layout.prop(self,"v")
        layout.prop(self,"gain")

    def execute(self,context):
        obj=context.active_object
        mat=obj.active_material
        current=graph.selected(mat)
        if self.edit and (not current or not current.fill_settings or
                          json.loads(current.fill_settings)["channel"]!=self.channel):
            self.report({"WARNING"},"Select an image fill with this channel")
            return {"CANCELLED"}
        source=current.fill_image if self.edit and not self.use_stamp else mat.spp_stamp
        try:
            if not source:
                raise ValueError("Choose a source image in Decals & Stencils")
            if self.channel=="normal" and self.mapping=="TRI":
                raise ValueError("Use UV projection for tangent normals")
            name="Fill • "+source.name
            pixels=evaluate(obj,source,self,int(mat.spp_size))
            if not source.packed_file:
                source=graph.packed(name+" • Input",projection.rgba(source),color=True,alpha=True)
            if self.channel=="color":
                pixels[:,:,3]*=self.gain
            elif self.channel=="mask":
                pixels[:,:,:3]*=self.gain
            images=canvases(name,pixels,self)
            if self.edit:
                index=mat.spp_index
                channels.duplicate(mat,replace_images=images)
                layer=mat.spp_layers[index]
                mat.spp_layers[index+1].visible=False
                layer.visible=True
            else:
                layer=graph.add_layer(mat,name)
                mat.spp_ready=False
                try:
                    for key,image in images.items():
                        setattr(layer,key,image)
                    layer.use_color=self.channel in {"color","mask"}
                    if self.channel!="mask":
                        setattr(layer,"use_"+self.channel,True)
                finally:
                    mat.spp_ready=True
                graph.build(mat)
            if self.channel not in {"color","mask"}:
                setattr(layer,"opacity_"+self.channel,self.gain)
            layer.fill_image=source
            layer.fill_settings=json.dumps({k:getattr(self,k) for k in KEYS})
            return {"FINISHED"}
        except (ValueError,RuntimeError,KeyError) as exc:
            self.report({"WARNING"},str(exc)[:180])
            return {"CANCELLED"}
