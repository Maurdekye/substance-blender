"""Additional editable paint targets and generated masks for a layer or folder."""
import bpy
import numpy as np
from bpy.props import EnumProperty, FloatProperty, IntProperty
from . import graph, projection, patterns, replay, anchors


GENERATORS=(("WHITE","White"),("BLACK","Black"),("BORDER","UV borders"),
            ("WEAR","Edge wear"),("STITCH","Stitches"),("X","Position • left to right"),("Y","Position • bottom to top"),
            ("Z","Position • back to front"),("GRADIENT","Gradient"),
            ("RADIAL","Radial"),("DOTS","Dots"),("STRIPES","Stripes"),
            ("TILES","Tiles"),("CHECKER","Checker"),("STAR","Stars"),
            ("NOISE","Noise"),("FOLDS","Folds"),("WEAVE","Weave"))
FILTERS=(("BLUR","Blur"),("LEVELS","Levels"),("GROW","Grow"),
         ("SHRINK","Shrink"),("OUTLINE","Outline"),("HIGHPASS","High pass"),
         ("INVERT","Invert"))
LABELS=dict(GENERATORS+FILTERS)
MESH={"X","Y","Z","BORDER","WEAR","STITCH"}


def coverage(layer,parents=None):
    """Combined mask before whole-mask invert and enable switches."""
    if parents is None:
        parents=set()
    if layer.as_pointer() in parents or len(parents)>32:
        raise ValueError("Invalid mask link chain")
    parents=parents|{layer.as_pointer()}
    luma=np.array([.2126,.7152,.0722],np.float32)
    result=projection.rgba(layer.mask)[:,:,:3]@luma
    for item in layer.masks:
        if not ((item.image or item.anchor) and item.visible and item.opacity):
            continue
        b=(anchors.value(layer,item,parents) if item.anchor else
           projection.rgba(item.image)[:,:,:3]@luma)
        if item.invert:
            b=1-b
        if b.shape!=result.shape:
            raise ValueError("Mask images have different sizes")
        a=result
        mode=item.blend
        if mode=="ADD":
            value=a+b
        elif mode=="SUBTRACT":
            value=a-b
        elif mode=="MULTIPLY":
            value=a*b
        elif mode=="SCREEN":
            value=a+b-a*b
        elif mode=="DARKEN":
            value=np.minimum(a,b)
        elif mode=="LIGHTEN":
            value=np.maximum(a,b)
        elif mode=="DIFFERENCE":
            value=abs(a-b)
        else:
            value=b
        result=np.clip(a+item.opacity*(value-a),0,1)
    return result


def add_mask(mat,layer,image,name,mode):
    if not layer.mask:
        layer.mask=image
        return
    mat.spp_ready=False
    try:
        extra=layer.masks.add()
        extra.name=name
        extra.blend=mode
        extra.image=image
        layer.mask_index=len(layer.masks)-1
    finally:
        mat.spp_ready=True
    graph.build(mat)


def current(context):
    obj=context.active_object
    if obj and obj.type=="MESH" and obj.active_material and obj.active_material.spp_ready:
        return graph.selected(obj.active_material)


class SPP_OT_mask_make(bpy.types.Operator):
    bl_idname="spp.make_mask"
    bl_label="Add Mask"
    bl_description="Create a new paintable mask image. Filters use a snapshot of the current combined mask"
    bl_options={"REGISTER","UNDO"}

    kind: EnumProperty(name="Pattern or filter",items=[(k,n,"") for k,n in LABELS.items()],default="BORDER")
    scale: FloatProperty(name="Repeat X",min=.01,max=2048,soft_max=64,default=8)
    scale_y: FloatProperty(name="Repeat Y",min=.01,max=2048,soft_max=64,default=8)
    angle: FloatProperty(name="Rotation",subtype="ANGLE")
    radius: FloatProperty(name="Radius (px)",min=.1,max=256,soft_max=32,default=3)
    width: FloatProperty(name="Width",min=.01,max=1,default=.6)
    seed: IntProperty(name="Seed",min=0,default=0)
    balance: FloatProperty(name="Balance",min=0,max=1,default=.5)
    contrast: FloatProperty(name="Contrast",min=-1,max=1,default=0)
    blend: EnumProperty(name="Combine",items=graph.MASK_MODES,default="MULTIPLY")

    @classmethod
    def poll(cls,context):
        return context.mode=="OBJECT" and current(context) is not None

    def draw(self,context):
        layout=self.layout
        layout.prop(self,"kind")
        if self.kind in dict(FILTERS):
            layout.label(text="Uses a copy of the combined mask")
            if self.kind not in {"INVERT","LEVELS"}:
                layout.prop(self,"radius")
        elif self.kind in {"BORDER","WEAR","STITCH"}:
            layout.prop(self,"radius")
            if self.kind=="STITCH":
                layout.prop(self,"scale",text="Dashes per UV")
        elif self.kind not in MESH and self.kind not in {"BLACK","WHITE"}:
            layout.prop(self,"scale")
            layout.prop(self,"scale_y")
            layout.prop(self,"angle")
            if self.kind in {"DOTS","TILES","STRIPES","STAR"}:
                layout.prop(self,"width")
            if self.kind in {"NOISE","FOLDS"}:
                layout.prop(self,"seed")
        if self.kind=="LEVELS" or self.kind not in dict(FILTERS):
            layout.prop(self,"balance")
            layout.prop(self,"contrast")
        if current(context).mask and self.kind not in dict(FILTERS):
            layout.prop(self,"blend")

    def invoke(self,context,event):
        return context.window_manager.invoke_props_dialog(self,width=320)

    def execute(self,context):
        layer=current(context)
        mat=layer.id_data
        size=layer.mask.size[0] if layer.mask else int(mat.spp_size)
        if layer.mask and (size!=layer.mask.size[1] or size>4096):
            self.report({"ERROR"},"Choose a square mask up to 4096 px")
            return {"CANCELLED"}
        try:
            mode=self.blend
            if self.kind in dict(FILTERS):
                if not layer.mask:
                    raise ValueError("Add a mask before filtering")
                a=patterns.filtered(coverage(layer),self.kind,self.radius,self.balance,self.contrast)
                mode="MIX"
            else:
                if self.kind in {"WHITE","BLACK"}:
                    a=np.full((size,size),float(self.kind=="WHITE"),np.float32)
                else:
                    target=replay.Target(context.object) if self.kind in MESH else None
                    a=patterns.pattern(self.kind,size,target,scale=(self.scale,self.scale_y),
                        angle=self.angle,seed=self.seed,width=self.radius/size if self.kind in {"BORDER","WEAR","STITCH"} else self.width)
                a=patterns.levels(a,self.balance,self.contrast)
            name=LABELS[self.kind]
            im=graph.packed(layer.name+" • "+name,patterns.mask_pixels(a))
            add_mask(mat,layer,im,name,mode)
            return {"FINISHED"}
        except (ValueError,RuntimeError) as exc:
            self.report({"ERROR"},str(exc)[:200])
            return {"CANCELLED"}


class SPP_OT_mask_edit(bpy.types.Operator):
    bl_idname="spp.mask_item"
    bl_label="Edit Mask Layer"
    bl_options={"UNDO"}
    action: EnumProperty(items=[(k,n,"") for k,n in (("DELETE","Remove selected mask"),
                         ("UP","Apply earlier"),("DOWN","Apply later"),("PAINT","Paint selected mask"),
                         ("MERGE","Combine all into base"),("REMOVE","Remove all masks"))])

    @classmethod
    def poll(cls,context):
        layer=current(context)
        return bool(layer and layer.mask and context.mode=="OBJECT")

    def execute(self,context):
        layer=current(context)
        mat=layer.id_data
        items=layer.masks
        i=layer.mask_index
        if self.action=="REMOVE":
            anchors.release(layer)
            items.clear()
            layer.mask_index=0
            layer.mask=None
            return {"FINISHED"}
        if i>=len(items):
            return {"CANCELLED"}
        if self.action=="PAINT":
            if items[i].anchor:
                self.report({"WARNING"},"Make this mask independent or paint its source")
                return {"CANCELLED"}
            from .ui import start_paint
            try:
                start_paint(context,mat,True,i)
                return {"FINISHED"}
            except (RuntimeError,ValueError) as exc:
                self.report({"ERROR"},str(exc)[:200])
                return {"CANCELLED"}
        if self.action=="MERGE":
            image=graph.packed(layer.name+" • Merged",patterns.mask_pixels(coverage(layer)))
            items.clear()
            layer.mask_index=0
            layer.mask=image
            return {"FINISHED"}
        if self.action=="DELETE":
            items.remove(i)
            layer.mask_index=max(0,min(i,len(items)-1))
        else:
            j=max(0,min(i+(-1 if self.action=="UP" else 1),len(items)-1))
            items.move(i,j)
            layer.mask_index=j
        graph.build(mat)
        return {"FINISHED"}


class SPP_UL_masks(bpy.types.UIList):
    def draw_item(self,context,layout,data,item,icon,active_data,active_propname,index):
        layout.prop(item,"visible",text="",icon="HIDE_OFF" if item.visible else "HIDE_ON",emboss=False)
        layout.prop(item,"name",text="",emboss=False,icon="MOD_MASK")


class SPP_PT_masks(bpy.types.Panel):
    bl_label="Mask Layers & Filters"
    bl_idname="SPP_PT_masks"
    bl_parent_id="SPP_PT_layers"
    bl_space_type="VIEW_3D"
    bl_region_type="UI"
    bl_category="Painter"

    @classmethod
    def poll(cls,context):
        return current(context) is not None

    def draw(self,context):
        layout=self.layout
        layer=current(context)
        if context.mode!="OBJECT":
            layout.label(text="Return to Object Mode to edit")
        row=layout.row(align=True)
        row.operator("spp.make_mask",text="Add mask",icon="ADD")
        anchors.draw(layout,layer)
        if not layer.mask:
            return
        row.operator("spp.make_mask",text="Add filter",icon="MODIFIER").kind="BLUR"
        layout.label(text="Base • "+layer.mask.name)
        if layer.masks:
            layout.label(text="Masks apply from top to bottom")
            row=layout.row()
            row.template_list("SPP_UL_masks","",layer,"masks",layer,"mask_index",rows=3)
            col=row.column(align=True)
            for action,icon in (("UP","TRIA_UP"),("DOWN","TRIA_DOWN"),("DELETE","X")):
                col.operator("spp.mask_item",text="",icon=icon).action=action
            if layer.mask_index<len(layer.masks):
                item=layer.masks[layer.mask_index]
                row=layout.row(align=True)
                row.prop(item,"blend",text="")
                row.prop(item,"invert")
                layout.prop(item,"opacity",slider=True)
                if item.anchor:
                    bar=layout.row(align=True)
                    bar.operator("spp.mask_link",text="Go to source").action="GO"
                    bar.operator("spp.mask_link",text="Make independent").action="FREEZE"
                else:
                    layout.operator("spp.mask_item",text="Paint selected mask",icon="BRUSH_DATA").action="PAINT"
            layout.operator("spp.mask_item",text="Merge into base mask").action="MERGE"
        layout.operator("spp.mask_item",text="Remove all masks",icon="X").action="REMOVE"
