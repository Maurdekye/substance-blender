"""Additional editable paint targets and generated masks for a layer or folder."""
import json
import bpy
import numpy as np
from bpy.props import EnumProperty, FloatProperty, IntProperty, BoolProperty
from . import graph, projection, patterns, replay, anchors, mask_history, modes, smart_fields


GENERATORS=(("WHITE","White"),("BLACK","Black"),("BORDER","UV borders"),
            ("WEAR","Edge wear"),("STITCH","Stitches"),("X","Position • left to right"),("Y","Position • bottom to top"),
            ("Z","Position • back to front"),("GRADIENT","Gradient"),
            ("RADIAL","Radial"),("DOTS","Dots"),("STRIPES","Stripes"),
            ("TILES","Tiles"),("CHECKER","Checker"),("STAR","Stars"),
            ("NOISE","Noise"),("FOLDS","Folds"),("WEAVE","Weave"),
            ("TILE_HEIGHT","Height in the first UV tile"))
FILTERS=(("BLUR","Blur"),("LEVELS","Levels"),("GROW","Grow"),
         ("SHRINK","Shrink"),("OUTLINE","Outline"),("HIGHPASS","High pass"),
         ("INVERT","Invert"))
# Append choices after existing filters to preserve enum ordinals in scenes.
LABELS=dict(GENERATORS+FILTERS+smart_fields.INPUTS+smart_fields.TEXTURES)
GENERATORS+=smart_fields.INPUTS+smart_fields.TEXTURES
MESH={"X","Y","Z","BORDER","WEAR","STITCH","TILE_HEIGHT"} | smart_fields.MESH


RECIPE_FIELDS=("kind","scale","scale_y","angle","radius","width","seed","balance","contrast",
               "offset_x","offset_y","invert_source")


def needs_mesh(d):
    return d["kind"] in MESH or "tri_blend" in d


def first_blend(layer):
    """Multiplication would hide the first generator on a newly added black mask."""
    image=layer.mask
    if image and not layer.masks and image.get("_spp_empty_black") and not image.is_dirty:
        return "ADD"
    return "MULTIPLY"


def adjust(a,item):
    t=np.clip((a-item.black)/max(1e-5,item.white-item.black),0,1)
    return item.floor+(item.ceiling-item.floor)*np.power(t,1/item.gamma)


def coverage(layer,parents=None,stop=None):
    """Combined mask before whole-mask invert and enable switches."""
    if parents is None:
        parents=set()
    if layer.as_pointer() in parents or len(parents)>32:
        raise ValueError("Invalid mask link chain")
    parents=parents|{layer.as_pointer()}
    luma=np.array([.2126,.7152,.0722],np.float32)
    result=projection.rgba(layer.mask)[:,:,:3]@luma
    for idx,item in enumerate(layer.masks):
        if idx==stop:
            break
        if not ((item.live or item.solid or item.image or item.anchor) and item.visible and item.opacity):
            continue
        amount=item.opacity
        if item.live:
            b=adjust(result,item)
        elif item.solid:
            b=np.broadcast_to(np.float32(item.value),result.shape)
        elif item.anchor:
            b=anchors.value(layer,item,parents)
        else:
            rgba=projection.rgba(item.image)
            b=rgba[:,:,:3]@luma
            if item.use_alpha:
                amount=amount*rgba[:,:,3]
        if item.invert:
            b=1-b
        if b.shape!=result.shape:
            raise ValueError("Mask images have different sizes")
        a=result
        value=modes.values(item.blend,a,b)
        result=np.clip(a+amount*(value-a),0,1)
    return result


def add_mask(mat,layer,image,name,mode):
    if not layer.mask:
        layer.mask_recipe=""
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
    graph.rebuild_mask(layer)


def current(context):
    obj=context.active_object
    if obj and obj.type=="MESH" and obj.active_material and obj.active_material.spp_ready:
        return graph.selected(obj.active_material)


class SPP_OT_mask_make(bpy.types.Operator):
    bl_idname="spp.make_mask"
    bl_label="Add Mask"
    bl_description="Create a new paintable mask image. Filters use a snapshot of the current combined mask"
    bl_options={"REGISTER","UNDO"}

    select_result: BoolProperty(options={"HIDDEN","SKIP_SAVE"})
    kind: EnumProperty(name="Pattern or filter",items=[(k,n,"") for k,n in LABELS.items()],default="BORDER")
    target: EnumProperty(items=[("NEW","New",""),("BASE","Base",""),("ITEM","Selected","")],
                         default="NEW",options={"HIDDEN"})
    offset_x: FloatProperty(name="Offset U",soft_min=-1,soft_max=1)
    offset_y: FloatProperty(name="Offset V",soft_min=-1,soft_max=1)
    invert_source: BoolProperty(name="Invert pattern")
    triplanar: BoolProperty(name="Triplanar",description="Wrap over the object using its position and normals")
    tri_blend: FloatProperty(name="Projection sharpness",min=0,max=1,default=.5,subtype="FACTOR")
    scale: FloatProperty(name="Repeat X",min=.01,max=2048,soft_max=64,default=8)
    scale_y: FloatProperty(name="Repeat Y",min=.01,max=2048,soft_max=64,default=8)
    angle: FloatProperty(name="Rotation",subtype="ANGLE")
    radius: FloatProperty(name="Radius (px)",min=.1,max=256,soft_max=32,default=3)
    width: FloatProperty(name="Width",min=.01,max=1,default=.6)
    seed: IntProperty(name="Seed",min=0,default=0)
    balance: FloatProperty(name="Balance",min=0,max=1,default=.5)
    contrast: FloatProperty(name="Contrast",min=-1,max=1,default=0)
    blend: EnumProperty(name="Combine",items=graph.MASK_MODES+modes.MASK_EXTRA,default="MULTIPLY")

    @classmethod
    def poll(cls,context):
        return context.mode in {"OBJECT","PAINT_TEXTURE"} and current(context) is not None

    def draw(self,context):
        layout=self.layout
        if self.target!="NEW":
            layout.label(text="Previous image kept as a hidden step")
        layout.prop(self,"kind")
        if self.kind in dict(FILTERS):
            layout.label(text="Uses a copy of the combined mask")
            if self.kind not in {"INVERT","LEVELS"}:
                layout.prop(self,"radius")
        elif self.kind in {"BORDER","WEAR","STITCH"}:
            layout.prop(self,"radius")
            if self.kind=="STITCH":
                layout.prop(self,"scale",text="Dashes per UV")
                layout.prop(self,"width",text="Thread width")
        elif self.kind in smart_fields.MESH:
            layout.prop(self,"radius",text="Edge radius" if self.kind in smart_fields.CURVES else "Blur radius")
        elif self.kind not in MESH and self.kind not in {"BLACK","WHITE"}:
            layout.prop(self,"scale")
            layout.prop(self,"scale_y")
            if self.kind in smart_fields.WRAP:
                layout.prop(self,"triplanar")
                if self.triplanar:
                    layout.prop(self,"tri_blend")
            layout.prop(self,"angle")
            layout.prop(self,"offset_x")
            layout.prop(self,"offset_y")
            if self.kind in {"DOTS","TILES","STRIPES","STAR"} or self.kind in smart_fields.NOISE:
                layout.prop(self,"width")
            if self.kind in {"NOISE","FOLDS"} or self.kind in smart_fields.NOISE:
                layout.prop(self,"seed")
        if self.kind=="LEVELS" or self.kind not in dict(FILTERS):
            layout.prop(self,"balance")
            layout.prop(self,"contrast")
        if self.kind not in dict(FILTERS):
            layout.prop(self,"invert_source")
        if self.target!="BASE" and current(context).mask and self.kind not in dict(FILTERS):
            layout.prop(self,"blend")

    def invoke(self,context,event):
        if self.target=="NEW" and self.select_result and not self.properties.is_property_set("blend"):
            self.blend=first_blend(current(context))
        if self.target!="NEW":
            layer=current(context)
            if self.target=="BASE":
                data=layer.mask_recipe
            else:
                item=layer.masks[layer.mask_index]
                data=item.recipe
                self.blend=item.blend
            if not data:
                return {"CANCELLED"}
            for k,v in json.loads(data).items():
                if k in RECIPE_FIELDS:
                    setattr(self,k,v)
                elif k=="tri_blend":
                    self.triplanar=True
                    self.tri_blend=v
        return context.window_manager.invoke_props_dialog(self,width=320)

    def execute(self,context):
        if context.mode=="PAINT_TEXTURE":
            from .ui import end_paint
            end_paint(context)
        layer=current(context)
        mat=layer.id_data
        initial_count=len(layer.masks)
        size=layer.mask.size[0] if layer.mask else int(mat.spp_size)
        if layer.mask and (size!=layer.mask.size[1] or size>4096):
            self.report({"ERROR"},"Choose a square mask up to 4096 px")
            return {"CANCELLED"}
        try:
            mode=self.blend
            d={k:getattr(self,k) for k in RECIPE_FIELDS}
            if self.kind in smart_fields.WRAP and self.triplanar:
                d["tri_blend"]=self.tri_blend
            if self.kind in dict(FILTERS):
                if not layer.mask:
                    raise ValueError("Add a mask before filtering")
                if self.target=="BASE":
                    raise ValueError("Filters need an earlier step. Use Add filter")
                stop=layer.mask_index if self.target=="ITEM" else None
                a=patterns.filtered(coverage(layer,stop=stop),self.kind,self.radius,self.balance,self.contrast)
                mode="MIX"
            else:
                from . import mask_presets
                target=(replay.Target(context.active_object,recorded=self.target!="NEW" and layer.original_index>=0
                                      and not layer.original_uid) if needs_mesh(d) else None)
                a=mask_presets.generate(d,size,target)
            name=LABELS[self.kind]
            record=json.dumps(d)
            if self.target=="ITEM" and (layer.mask_index>=len(layer.masks) or not layer.masks[layer.mask_index].recipe):
                raise ValueError("Select a generated mask first")
            im=graph.packed(layer.name+" • "+name,patterns.mask_pixels(a))
            from . import pattern_edit
            im["_spp_tuned"]=pattern_edit.stamp(im,record)
            if self.target=="NEW":
                base=not layer.mask
                add_mask(mat,layer,im,name,mode)
                if base:
                    layer.mask_recipe=record
                else:
                    layer.masks[layer.mask_index].recipe=record
            else:
                mat.spp_ready=False
                try:
                    index=layer.mask_index
                    item=layer.masks.add()
                    if self.target=="BASE":
                        item.name="Earlier base"
                        item.image=layer.mask
                        item.recipe=layer.mask_recipe
                        item.visible=False
                        item.blend="MIX"
                        layer.masks.move(len(layer.masks)-1,0)
                        layer.mask_index=0
                        layer.mask_recipe=record
                        layer.mask=im
                    else:
                        old=layer.masks[index]
                        item.name=name
                        item.image=im
                        item.recipe=record
                        item.blend=mode
                        item.opacity=old.opacity
                        item.invert=old.invert
                        old.visible=False
                        layer.masks.move(len(layer.masks)-1,index+1)
                        layer.mask_index=index+1
                finally:
                    mat.spp_ready=True
                graph.rebuild_mask(layer)
            if self.select_result:
                from . import mask_stack
                index=layer.mask_index if len(layer.masks)>initial_count and self.target!="BASE" else -1
                try:
                    mask_stack.select(context,layer,index)
                except (ValueError,RuntimeError) as exc:
                    self.report({"WARNING"},str(exc)[:180])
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
                         ("MERGE","Combine all into base"),("REMOVE","Remove all masks"),
                         ("LEVELS","Add live Levels"),("FREEZE","Make Levels paintable"))])

    @classmethod
    def poll(cls,context):
        layer=current(context)
        return bool(layer and layer.mask and context.mode in {"OBJECT","PAINT_TEXTURE"})

    def execute(self,context):
        if context.mode=="PAINT_TEXTURE" and self.action!="PAINT":
            from .ui import end_paint
            end_paint(context)
        layer=current(context)
        mat=layer.id_data
        items=layer.masks
        i=layer.mask_index
        if self.action=="LEVELS":
            mat.spp_ready=False
            try:
                item=items.add()
                item.name="Levels"
                item.live=True
                item.blend="MIX"
                layer.mask_index=len(items)-1
            finally:
                mat.spp_ready=True
            graph.rebuild_mask(layer)
            return {"FINISHED"}
        if self.action=="REMOVE":
            layer.mask_recipe=""
            if "_spp_smart" in layer:
                del layer["_spp_smart"]
            anchors.release(layer)
            items.clear()
            layer.mask_index=0
            layer.mask=None
            if mat.spp_target in {"MASK","EFFECT"}:
                mat.spp_target="CONTENT"
            return {"FINISHED"}
        if i>=len(items):
            return {"CANCELLED"}
        if self.action=="FREEZE":
            item=items[i]
            if not item.live:
                return {"CANCELLED"}
            a=adjust(coverage(layer,stop=i),item)
            mat.spp_ready=False
            try:
                item.image=graph.packed(layer.name+" • Levels",patterns.mask_pixels(a))
                item.live=False
            finally:
                mat.spp_ready=True
            graph.rebuild_mask(layer)
            return {"FINISHED"}
        if self.action=="PAINT":
            if items[i].live or items[i].solid:
                self.report({"WARNING"},"Make the filter paintable first")
                return {"CANCELLED"}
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
            layer.mask_recipe=""
            layer.mask=image
            if mat.spp_target=="EFFECT":
                mat.spp_target="MASK"
            return {"FINISHED"}
        if self.action=="DELETE":
            items.remove(i)
            layer.mask_index=max(0,min(i,len(items)-1))
            if not items and mat.spp_target=="EFFECT":
                mat.spp_target="MASK"
        else:
            j=max(0,min(i+(-1 if self.action=="UP" else 1),len(items)-1))
            items.move(i,j)
            layer.mask_index=j
        graph.rebuild_mask(layer)
        return {"FINISHED"}


class SPP_UL_masks(bpy.types.UIList):
    def draw_item(self,context,layout,data,item,icon,active_data,active_propname,index):
        layout.prop(item,"visible",text="",icon="HIDE_OFF" if item.visible else "HIDE_ON",emboss=False)
        if item.image and not item.anchor and not item.live:
            from . import thumbs
            value=thumbs.chip(item.image)
            op=layout.operator("spp.target",text="",icon="NONE" if value else "BRUSH_DATA",icon_value=value)
            op.item=index
            op.part="EFFECT"
        layout.prop(item,"name",text="",emboss=False,icon="MODIFIER" if item.live else "MOD_MASK")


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
        row=layout.row(align=True)
        row.operator("spp.make_mask",text="Add mask",icon="ADD")
        row.menu("SPP_MT_smart",text="Smart masks",icon="MOD_MASK")
        layout.operator("spp.pick_id",text="Add color selection",icon="EYEDROPPER")
        anchors.draw(layout,layer)
        if not layer.mask:
            return
        row.operator("spp.make_mask",text="Add filter",icon="MODIFIER").kind="BLUR"
        layout.operator("spp.mask_item",text="Add live Levels",icon="MODIFIER").action="LEVELS"
        mask_history.draw(layout,layer)
        layout.label(text="Base • "+layer.mask.name)
        if layer.mask_recipe:
            layout.operator("spp.make_mask",text="Edit base pattern as copy").target="BASE"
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
                if item.id_image:
                    from . import id_ui
                    id_ui.properties(layout,item)
                    layout.operator("spp.effect",text="Make paintable").action="FREEZE"
                elif item.live:
                    for name in ("black","white","gamma","floor","ceiling"):
                        layout.prop(item,name,slider=True)
                    layout.operator("spp.mask_item",text="Make Levels paintable").action="FREEZE"
                elif item.solid:
                    layout.prop(item,"value",slider=True)
                    layout.operator("spp.effect",text="Make fill paintable").action="FREEZE"
                elif item.anchor:
                    bar=layout.row(align=True)
                    bar.operator("spp.mask_link",text="Go to source").action="GO"
                    bar.operator("spp.mask_link",text="Make independent").action="FREEZE"
                else:
                    if item.recipe:
                        layout.operator("spp.make_mask",text="Edit settings as copy").target="ITEM"
                    if item.image and item.image.depth in {32,64,128}:
                        layout.prop(item,"use_alpha")
                    layout.operator("spp.mask_item",text="Paint selected mask",icon="BRUSH_DATA").action="PAINT"
            layout.operator("spp.mask_item",text="Merge into base mask").action="MERGE"
        layout.operator("spp.mask_item",text="Remove all masks",icon="X").action="REMOVE"
