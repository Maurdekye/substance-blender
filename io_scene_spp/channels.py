"""Independent channel canvases, duplicate layers and a blank material entry point."""
import uuid
import bpy
import numpy as np
from bpy.props import EnumProperty
from . import folders, graph, projection


def channel_images(layer):
    for key,*_ in graph.CHANNEL_INFO:
        if key!="color":
            yield getattr(layer,"map_"+key)
            yield getattr(layer,"cover_"+key)


def duplicate_image(image):
    if image:
        return graph.packed(image.name+" copy",projection.rgba(image),
                            color=image.colorspace_settings.name=="sRGB",
                            floating=image.is_float,alpha=True)


def duplicate(mat,replace_projection=None,replace_images=None,refresh=True):
    """Clone a whole branch, including independent images and mask layers."""
    layers=mat.spp_layers
    i=mat.spp_index
    stop=folders.end(layers,i)
    start=len(layers)
    remap={l.anchor_id:uuid.uuid4().hex for l in layers[i:stop] if l.anchor_id}
    if any(layers[j].source=="REBUILD" for j in range(i,stop)):
        raise ValueError("Duplicate individual layers inside a rebuilt folder")
    mat.spp_ready=False
    created=set(bpy.data.images)
    try:
        for k in range(i,stop):
            dst=layers.add()
            src=layers[k]
            for prop in graph.SPP_Layer.bl_rna.properties:
                key=prop.identifier
                if prop.is_readonly or key=="masks":
                    continue
                value=getattr(src,key)
                if key=="anchor_id":
                    value=remap.get(value,"")
                elif key=="color_link":
                    value=remap.get(value,value)
                if key in {"projector","marked"}:
                    continue
                if replace_images and k==i and key in replace_images:
                    value=replace_images[key]
                elif replace_projection is not None and key==("paint" if src.source in {"DECAL","UV_DECAL"} else "mask"):
                    color=key=="paint"
                    value=graph.packed(src.name+" • Projected",replace_projection,color=color,alpha=color)
                elif prop.type=="POINTER" and key not in {"stamp","fill_image","finish_tile","finish_normal"}:
                    value=duplicate_image(value)
                setattr(dst,key,value)
            dst.name=src.name+(" copy" if k==i else "")
            if dst.source=="RECOVERED":
                # The duplicate is a fresh layer. Only the original owns its project record.
                dst.source=""
            for item in src.masks:
                new=dst.masks.add()
                for prop in graph.SPP_Mask.bl_rna.properties:
                    key=prop.identifier
                    if not prop.is_readonly and key not in {"anchor","image"}:
                        setattr(new,key,getattr(item,key))
                new.anchor=remap.get(item.anchor,item.anchor)
                new.image=duplicate_image(item.image)
        for j in range(stop-i):
            layers.move(start+j,i+j)
    except Exception:
        while len(layers)>start:
            layers.remove(len(layers)-1)
        for image in set(bpy.data.images)-created:
            bpy.data.images.remove(image)
        raise
    finally:
        mat.spp_ready=True
    if refresh:
        graph.build(mat)


class SPP_OT_channel(bpy.types.Operator):
    bl_idname="spp.channel"
    bl_label="Paint Channel"
    bl_options={"UNDO"}
    bl_description="Make a paintable copy of the channel value or paint its existing image"
    channel: EnumProperty(items=[(k,n,"") for k,n,*_ in graph.CHANNEL_INFO])
    action: EnumProperty(items=[("PAINT","Paint",""),("CLEAR","Use constant",""),
                                ("SPLIT","Separate strokes","Make a separate paintable footprint for this channel"),
                                ("COVER","Paint channel strokes","Edit only where this channel applies"),
                                ("SHARE","Use shared coverage","Drop the separate footprint and use layer coverage")],
                         options={"SKIP_SAVE"})

    @classmethod
    def description(cls,context,props):
        if props.action=="SPLIT":
            return "Create a separate channel mask from color alpha or white. Black hides this channel"
        if props.action=="COVER":
            return "Paint the channel's separate coverage. Black hides and white reveals"
        if props.action=="SHARE":
            return "Remove channel-specific coverage. This channel will use the layer's full footprint"
        if props.action=="CLEAR":
            return "Remove the painted image. Return to a generated tile or the current constant value"
        return cls.bl_description

    @classmethod
    def poll(cls,context):
        obj=context.active_object
        mat=obj.active_material if obj and obj.type=="MESH" else None
        return bool(mat and mat.spp_ready and graph.selected(mat) and
                    not graph.selected(mat).folder and context.mode in {"OBJECT","PAINT_TEXTURE"})

    def execute(self,context):
        from .ui import start_paint,end_paint
        mat=context.active_object.active_material
        layer=graph.selected(mat)
        key=self.channel
        prop="paint" if key=="color" else "map_"+key
        try:
            end_paint(context)
            if self.action=="SPLIT":
                from .patterns import mask_pixels
                if key=="color" or not getattr(layer,"use_"+key) or getattr(layer,"cover_"+key):
                    raise ValueError("Select an enabled material channel with shared coverage")
                name=layer.name+" • "+key+" strokes"
                if layer.paint:
                    alpha=projection.rgba(layer.paint)[:,:,3]
                    cover=graph.packed(name,mask_pixels(alpha))
                    cover["spp_white_mask"]=bool(alpha.mean()>=.5)
                else:
                    cover=graph.make_image(name,int(mat.spp_size),1.)
                try:
                    setattr(layer,"cover_"+key,cover)
                    start_paint(context,mat,False,channel="cover_"+key)
                except Exception:
                    setattr(layer,"cover_"+key,None)
                    if not cover.users:
                        bpy.data.images.remove(cover)
                    raise
                return {"FINISHED"}
            if self.action in {"COVER","SHARE"}:
                if key=="color" or not getattr(layer,"cover_"+key):
                    raise ValueError("This channel has no separate coverage")
                if self.action=="SHARE":
                    setattr(layer,"cover_"+key,None)
                    if mat.spp_target=="CHANNEL" and mat.spp_layer_channel==key:
                        mat.spp_target="CONTENT"
                else:
                    start_paint(context,mat,False,channel="cover_"+key)
                return {"FINISHED"}
            if self.action=="CLEAR":
                setattr(layer,prop,None)
                return {"FINISHED"}
            from . import surface
            if surface.generated(layer,key):
                setattr(layer,prop,surface.freeze(context,mat,key))
            if not getattr(layer,prop):
                v=np.array(graph.as_rgba(getattr(layer,key)),np.float32)
                if key in {"color","glow"}:
                    v[:3]=np.where(v[:3]<=.0031308,12.92*v[:3],1.055*v[:3]**(1/2.4)-.055)
                size=int(mat.spp_size)
                a=np.empty((size,size,4),np.float32)
                a[:]=v
                image=graph.packed(layer.name+" • "+key,a,color=key in {"color","glow"},
                                   alpha=key=="color",floating=key=="height")
                setattr(layer,prop,image)
            start_paint(context,mat,False,channel=key)
            return {"FINISHED"}
        except (ValueError,RuntimeError) as exc:
            self.report({"ERROR"},str(exc)[:200])
            return {"CANCELLED"}


class SPP_OT_setup(bpy.types.Operator):
    bl_idname="spp.new_material"
    bl_label="New Painter Material"
    bl_options={"UNDO"}
    bl_description="Assign a fresh paintable material to the active UV mesh slot and leave the old material data intact"

    @classmethod
    def poll(cls,context):
        o=context.active_object
        return bool(o and o.type=="MESH" and o.data.uv_layers.active and context.mode=="OBJECT"
                    and (o.material_slots or o.data.users==1))

    def execute(self,context):
        obj=context.active_object
        original=obj.active_material
        mat=bpy.data.materials.new((original.name if original else obj.name)+" • Layers")
        mat.spp_set=mat.name
        diff=tuple(original.diffuse_color[:3]) if original else (.8,.8,.8)
        graph.initialize(mat,{},diff)
        if obj.material_slots:
            slot=obj.material_slots[obj.active_material_index]
            slot.link="OBJECT"
            slot.material=mat
        else:
            obj.data.materials.append(mat)
        return {"FINISHED"}
