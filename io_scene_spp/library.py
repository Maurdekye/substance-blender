"""Import bitmap inputs once and keep source images separate from paint targets."""
import struct
import bpy
import numpy as np
from bpy.props import FloatProperty, FloatVectorProperty, IntProperty, PointerProperty, StringProperty

from . import graph, images, projection, replay, vector_assets
from .project import walk


class SPP_Input(bpy.types.PropertyGroup):
    image: PointerProperty(type=bpy.types.Image)
    role: StringProperty()
    action_uid: StringProperty()
    projection: IntProperty()
    center: FloatVectorProperty(size=3)
    span: FloatVectorProperty(size=3,default=(1,1,1))
    euler: FloatVectorProperty(size=3)
    depth: FloatProperty(default=1)
    scale: FloatVectorProperty(size=2,default=(1,1))
    offset: FloatVectorProperty(size=2)
    angle: FloatProperty()
    wrap: IntProperty()
    opacity: FloatProperty(default=1,min=0,max=1)


class Library:
    def __init__(self, archive, cap, report, enabled=True):
        self.archive=archive
        self.cap=min(4096,cap)
        self.report=report
        self.loaded={}
        self.cost=0
        self.vector_bytes=0
        self.resources={}
        if enabled:
            try:
                root=archive.group(archive.root)
                if 'resources' in root:
                    self.resources=archive.group(root['resources'])
            except (ValueError,KeyError,struct.error):
                report.write("\nCannot inspect embedded images.")

    def bitmap(self,name,key,role):
        blob=images.read(self.archive,self.resources,key)
        meta,_=images.properties(blob)
        self.cost+=min(self.cap,meta["width"])*min(self.cap,meta["height"])
        if self.cost>160_000_000:
            raise ValueError("Bitmap import budget reached")
        rgba=images.decode(blob,self.cap)
        high = role=="Bitmap" and meta["format"] in {"LUM16","RGBA16","RGBA16F"}
        return graph.packed("Source • "+name,rgba,color=not high,
                            alpha=True,floating=high)

    def collect(self,row,source):
        if not self.resources:
            return
        seen=set()
        for stack in ("actions","maskActions"):
            for _,act in walk((source.get(stack) or {}).get("items",[])):
                if stack=="maskActions" and act.get("enabled",True):
                    from . import mask_fields
                    mask_fields.collect(self,row,act)
                for slot in ("sources","sourceColor","sourceStencil","sourceTransparent"):
                    for src in images.sources(act,slot):
                        vector=vector_assets.vector_key(src)
                        key=vector or images.resource(src)
                        if not key:
                            continue
                        if (slot=="sources" and stack=="actions" and
                                (not act.get("enabled",True) or
                                 not (src.get("channelTypes",0)&act.get("channelTypes",-1)))):
                            continue
                        if slot=="sourceTransparent":
                            role="Brush tip"
                        elif slot=="sourceStencil":
                            role="Stencil"
                        elif stack=="maskActions":
                            role="Mask"
                        elif src["channelTypes"]==1:
                            role="Color"
                        else:
                            role="Bitmap"
                        uid=str(act.get("uid")) if slot=="sources" else key if role=="Brush tip" else ""
                        channel = str(src.get("channelTypes",0))
                        if (role,key,uid,channel) in seen:
                            continue
                        seen.add((role,key,uid,channel))
                        cache=(key,role,repr(src)) if vector else key
                        if cache not in self.loaded:
                            name=row.name.split("  [")[0]
                            self.loaded[cache]=None
                            try:
                                if vector:
                                    self.loaded[cache]=vector_assets.load(self,src,key,name,role)
                                else:
                                    self.loaded[cache]=self.bitmap(name,key,role)
                            except (ValueError,KeyError,struct.error,RuntimeError,IndexError,ImportError,
                                    TypeError,OverflowError,ArithmeticError) as exc:
                                kind="vector" if vector else "bitmap"
                                self.report.write(f"\nSkipped {kind} for {name}: {str(exc)[:120]}")
                        if self.loaded[cache] is None:
                            continue
                        ref=row.inputs.add()
                        ref.role=role
                        ref.action_uid=uid
                        ref["channel"] = channel
                        # A texture emitted by our layer writer. This is only
                        # a rendering convention and confers no file access.
                        url = (src.get("bitmap") or {}).get("urlToBitmapRes","")
                        if url=="/Blender "+key[:12]+"?version="+key:
                            ref["written_input"] = True
                        ref.image=self.loaded[cache]
                        ref.projection=act.get("projection",-1)
                        ref.wrap=act.get("uvSamplingWrap",0)
                        ref.center=act.get("dddPosition",(0,0,0))
                        ref.span=act.get("dddSize",(1,1,1))
                        ref.euler=act.get("dddEulerAngles",(0,0,0))
                        ref.depth=(act.get("dddGrid") or {}).get("depth",1)
                        ref.opacity=src.get("opacity",1)
                        uv=act.get("uvTransformation") or act.get("uvTransformation0") or {}
                        ref.scale=uv.get("scaleFactors",uv.get("scale",(1,1)))
                        ref.offset=uv.get("translation",(0,0))
                        ref.angle=uv.get("rotation",0)

    def finish(self):
        self.report.write(f"\nPacked {sum(im is not None for im in self.loaded.values())} unique layer inputs.")


def map_pixels(ref,size,mask=False):
    """Apply a 2D fill about its center. Other projections can be reused as stamps."""
    source=projection.rgba(ref.image)
    if (source.shape[:2]==(size,size) and tuple(ref.scale)==(1.,1.) and
            tuple(ref.offset)==(0.,0.) and ref.angle==0):
        source[:,:,3]*=ref.opacity
        if mask:
            source[:,:,:3]=(source[:,:,:3]@np.array([.2126,.7152,.0722],np.float32))[:,:,None]*source[:,:,3:]
            source[:,:,3]=1
        return source
    out=np.empty((size,size,4),np.float32)
    c,s=np.cos(ref.angle),np.sin(ref.angle)
    sx,sy=ref.scale
    ox,oy=ref.offset
    x=(np.arange(size)+.5)/size-.5-ox
    for y0 in range(0,size,64):
        y=(np.arange(y0,min(size,y0+64))[:,None]+.5)/size-.5-oy
        uv=np.stack(((x*c+y*s)*sx+.5,(-x*s+y*c)*sy+.5),axis=2).reshape(-1,2)
        coords=uv.copy()
        for j in range(2):
            if ref.wrap & (1<<j):
                coords[:,j]%=1
        vals=projection.sample(source,coords)
        vals[np.any((coords<0)|(coords>1),axis=1)]=0
        vals[:,3]*=ref.opacity
        if mask:
            vals[:,:3]=(vals[:,:3]@np.array([.2126,.7152,.0722]))[:,None]*vals[:,3:]
            vals[:,3]=1
        out[y0:y0+len(y)] = vals.reshape(-1,size,4)
    return out


def project_pixels(ref,target,size,mask=False):
    """Project onto a planar approximation of the source's 3D placement."""
    from mathutils import Euler
    src=projection.rgba(ref.image)
    out=np.zeros((size,size,4),np.float32)
    axes=np.asarray(Euler(ref.euler,"XYZ").to_matrix())
    local=(target.co-np.asarray(ref.center))@axes
    local/=np.maximum(np.asarray(ref.span),1e-6)*2
    # The stored 3D grid spans -1 to 1. Preview its plane and depth bounds.
    depth=max(.001,ref.depth)/2 if ref.projection==7 else .5
    indices=np.flatnonzero((local.min(1)<[.5,.5,depth]).all(1)&
                           (local.max(1)>[-.5,-.5,-depth]).all(1))
    for k in indices:
        for y,x,w in projection.fragments(target.uv[k],size):
            pts=w@local[k]
            valid=(np.abs(pts)<=np.array([.5,.5,depth])).all(1)
            if not valid.any():
                continue
            pixels=projection.sample(src,pts[valid,:2]+.5)
            pixels[:,3]*=ref.opacity
            out[y[valid],x[valid]]=pixels
    if mask:
        out[:,:,:3]=out[:,:,:3].mean(2,keepdims=True)*out[:,:,3:]
        out[:,:,3]=1
    return out


def copy_pixels(ref,name,size):
    if ref.projection==0 and ref.role in {"Color","Mask"}:
        pixels=map_pixels(ref,size,ref.role=="Mask")
    else:
        pixels=projection.rgba(ref.image)
        if ref.role=="Mask":
            pixels[:,:,:3]=pixels[:,:,:3].mean(2,keepdims=True)*pixels[:,:,3:]
            pixels[:,:,3]=1
    return graph.packed(name,pixels,color=ref.role!="Mask",alpha=ref.role!="Mask")


class SPP_OT_bitmap(bpy.types.Operator):
    bl_idname="spp.bitmap"
    bl_label="Reuse Embedded Image"
    bl_options={"UNDO"}
    index: IntProperty(min=0)
    action: StringProperty()

    @classmethod
    def poll(cls,context):
        obj=context.active_object
        return bool(obj and obj.type=="MESH" and obj.active_material and obj.active_material.spp_ready
                    and context.mode=="OBJECT")

    def execute(self,context):
        mat=context.active_object.active_material
        row=mat.spp_source[mat.spp_source_index]
        ref=row.inputs[self.index]
        if not ref.image:
            return {"CANCELLED"}
        if self.action=="PROJECTED":
            from . import projectors
            try:
                if ref.projection not in (4,7) or ref.role not in {"Color","Mask"}:
                    raise ValueError("Choose a saved planar image or mask")
                layer=projectors.place_recorded(context,ref,row.name.split("  [")[0])
                if ref.role=="Mask" and row.fill:
                    replay.apply_values(mat,row,layer)
                self.report({"INFO"},"Approximate source placement. Use Edit placement to move it.")
            except (ValueError,RuntimeError) as exc:
                self.report({"WARNING"},str(exc)[:170])
                return {"CANCELLED"}
        elif self.action=="STAMP":
            mat.spp_stamp=ref.image
            self.report({"INFO"},"Image selected in Decals & Stencils")
        else:
            name=row.name.split("  [")[0]
            image=copy_pixels(ref,name+" • "+ref.role,int(mat.spp_size))
            if ref.role=="Mask":
                layer=graph.add_layer(mat,name,mask=image)
                if row.fill:
                    replay.apply_values(mat,row,layer)
            else:
                layer=graph.add_layer(mat,name,paint=image)
            if ref.projection==0 and ref.role in {"Color","Mask"}:
                from . import fills
                fills.original(layer,ref)
            if ref.projection!=0:
                self.report({"INFO"},"Copied original pixels without the source projection.")
        return {"FINISHED"}
