"""Editable effects on one mask. Index zero is applied first, next to the base."""
from contextlib import contextmanager

import bpy
import numpy as np
from bpy.props import BoolProperty, EnumProperty, IntProperty

from . import (anchors, graph, mask_history, mask_tools, patterns, projection,
               stack_tools, targets, thumbs)


ACTIONS = (
    ("SELECT","Select effect","Edit a mask step. A paintable step becomes the active brush target"),
    ("BASE","Base mask","Paint the original mask underneath the effects"),
    ("PAINT","Add paint","Paint a new transparent grayscale layer over the mask"),
    ("FILL","Add fill","Add a live grayscale value without creating another texture"),
    ("LEVELS","Add Levels","Remap shadows, midtones and highlights on the steps below"),
    ("BACKGROUND","Invert base","Invert the mask before applying all the other effects"),
    ("LINK","Link mask","Follow another layer's mask in this texture set"),
    ("GO","Go to source","Select the linked mask"),
    ("FREEZE","Make paintable","Replace this one effect with a paintable copy of its current result"),
    ("UNPACK","Unpack original mask","Reconstruct saved mask steps and keep the previous base as a hidden copy"),
    ("VISIBLE","Visibility","Show or hide this step"),
    ("INVERT","Invert","Invert this step before blending"),
    ("RESET","Reset Levels","Return input and output levels and gamma to their defaults"),
    ("UP","Move up","Apply this effect later in the stack"),
    ("DOWN","Move down","Apply this effect earlier in the stack"),
    ("MOVE","Move effect","Apply this effect at another position in the same mask"),
    ("DUPLICATE","Duplicate effect","Make an independent copy. Linked masks keep following their source"),
    ("COPY","Copy effect","Copy a mask effect. Linked masks are copied as images"),
    ("CUT","Cut effect","Copy this effect and remove it from the mask"),
    ("PASTE","Paste effect","Insert the copied effect, matching the destination mask resolution"),
    ("DELETE","Delete effect","Remove this effect and keep the base mask"),
)


def active(layer, index=-1):
    if not layer:
        return None
    i = layer.mask_index if index < 0 else index
    return layer.masks[i] if 0 <= i < len(layer.masks) else None


def kind(item):
    if item.id_image:
        return "Color ID"
    if item.live:
        return "Levels"
    if item.solid:
        return "Fill"
    if item.anchor:
        return "Link"
    return "Pattern" if item.recipe else "Paint"


def select(ctx, layer, index, paint=True):
    """Keep solo across mask edits. A live step must never paint the old canvas."""
    from . import region_tool, studio
    mat = layer.id_data
    if index >= 0:
        item = active(layer,index)
        if not item:
            raise ValueError("Choose a mask effect")
        if not item.image or item.id_image:
            paint = False
            region_tool.stop(ctx)
    targets.select(ctx,mat,mat.spp_index,"EFFECT" if index >= 0 else "MASK",
                   paint=paint,item=index,keep_preview=True)
    studio.focus(ctx,"MASK")


@contextmanager
def editing(layer):
    mat = layer.id_data
    mat.spp_ready = False
    try:
        yield
    finally:
        mat.spp_ready = True
    graph.rebuild_mask(layer)


def insert(layer, data, position):
    """Insert already prepared properties. No RNA step reference survives a move."""
    items = layer.masks
    last = len(items)
    position = max(0,min(last,position))
    with editing(layer):
        item = items.add()
        try:
            for key,value in data.items():
                setattr(item,key,value)
        except Exception:
            items.remove(last)
            raise
        if last != position:
            items.move(last,position)
        layer.mask_index = position
    return position


def dimensions(layer):
    w,h = layer.mask.size
    if min(w,h)<1 or max(w,h)>4096:
        raise ValueError("Choose a mask up to 4096 px per side")
    return w,h


def paint_step(layer):
    w,h = dimensions(layer)
    image = graph.packed(layer.name+" • Mask paint",np.zeros((h,w,4),np.float32),alpha=True)
    # On white, begin with black ink. This only chooses the initial brush.
    if layer.mask.get("spp_white_mask",False):
        image["spp_white_mask"] = True
    return dict(name="Paint",image=image,use_alpha=True,blend="MIX")


def freeze(layer,index):
    item = layer.masks[index]
    w,h = dimensions(layer)
    if item.id_image:
        with editing(layer):
            item.id_image = None
            item.id_colors = ""
            layer.mask_index = index
        return
    if item.solid:
        value = np.full((h,w),item.value,np.float32)
    elif item.live:
        value = mask_tools.adjust(mask_tools.coverage(layer,stop=index),item)
    elif item.anchor:
        value = anchors.value(layer,item,set())
    else:
        raise ValueError("This effect is already paintable")
    image = graph.packed(layer.name+" • "+item.name,patterns.mask_pixels(value))
    with editing(layer):
        item.live = item.solid = False
        item.anchor = item.recipe = ""
        item.use_alpha = False
        item.image = image
        layer.mask_index = index


def capture(layer,item,snapshot=True):
    data = stack_tools.Capture().props(item)
    if item.anchor and snapshot:
        pixels = patterns.mask_pixels(anchors.value(layer,item,set()))
        pixels = np.rint(np.clip(pixels,0,1)*255).astype(np.uint8)
        data.update(image=stack_tools.Pixels(item.name,pixels,False,False,False),anchor="")
    return data


def materialize(layer,data):
    data = data.copy()
    if data.get("id_image"):
        data["id_image"] = data["id_image"].image()
    pixels = data.get("image")
    if pixels:
        w,h = dimensions(layer)
        image = pixels.image()
        try:
            if tuple(image.size)!=(w,h):
                image.scale(w,h)
                image.update()
                image.pack()
                thumbs.record(image,projection.rgba(image))
        except Exception:
            if not image.users:
                bpy.data.images.remove(image)
            raise
        data["image"] = image
    return data


def move(layer,source,dest):
    if not (0<=source<len(layer.masks) and 0<=dest<len(layer.masks)):
        raise ValueError("Choose a valid effect position")
    if source!=dest:
        with editing(layer):
            layer.masks.move(source,dest)
            layer.mask_index = dest
    return dest


def apply(ctx,layer,action,index=-1,destination=-1,individual=False):
    """Return the next effect index, -1 for the base, or None to keep the current target."""
    mat = layer.id_data
    items = layer.masks
    i = index if index>=0 else layer.mask_index
    pos = i+1 if mat.spp_target=="EFFECT" and i<len(items) else len(items)
    if action=="BASE":
        return -1
    if action=="PAINT":
        return insert(layer,paint_step(layer),pos)
    if action=="FILL":
        return insert(layer,dict(name="Fill",solid=True,blend="MIX"),pos)
    if action=="LEVELS":
        return insert(layer,dict(name="Levels",live=True,blend="MIX"),pos)
    if action=="BACKGROUND":
        return insert(layer,dict(name="Invert base",live=True,invert=True,blend="MIX"),0)
    if action=="LINK":
        if not 0<=destination<len(mat.spp_layers):
            raise ValueError("Choose a source layer")
        source = mat.spp_layers[destination]
        if not source.mask:
            raise ValueError("Choose a source with a mask")
        anchors.validate(mat,source,layer)
        return insert(layer,dict(name=source.name,anchor=anchors.key(source),blend=mask_tools.first_blend(layer)),pos)
    if action=="PASTE":
        data = stack_tools._clipboard.get("EFFECT")
        if not data:
            raise ValueError("Copy a mask effect first")
        return insert(layer,materialize(layer,data),pos)
    if action=="UNPACK":
        if not mask_history.find_source(layer):
            raise ValueError("No original mask steps are available")
        count = mask_history.unpack(ctx.active_object,layer,individual)
        return count-1
    item = active(layer,i)
    if not item:
        raise ValueError("Select a mask effect")
    if action=="SELECT":
        return i
    if action=="GO":
        j,_ = anchors.resolve(mat,item.anchor)
        targets.select(ctx,mat,j,"MASK",paint=True)
        return None
    if action=="VISIBLE":
        item.visible = not item.visible
        return None
    if action=="INVERT":
        item.invert = not item.invert
        return None
    if action=="RESET":
        if not item.live:
            raise ValueError("Select Levels")
        for key in ("black","white","gamma","floor","ceiling"):
            setattr(item,key,item.bl_rna.properties[key].default)
        return None
    if action=="FREEZE":
        freeze(layer,i)
        return i
    if action=="DUPLICATE":
        data = materialize(layer,capture(layer,item,snapshot=False))
        data["name"] += " copy"
        return insert(layer,data,i+1)
    if action in {"COPY","CUT"}:
        stack_tools._clipboard["EFFECT"] = capture(layer,item)
        if action=="COPY":
            return None
    if action in {"CUT","DELETE"}:
        with editing(layer):
            items.remove(i)
            layer.mask_index = max(0,min(i,len(items)-1))
        return min(i,len(items)-1)
    if action in {"UP","DOWN","MOVE"}:
        j = destination if action=="MOVE" else i+(1 if action=="UP" else -1)
        return move(layer,i,j)
    raise ValueError("Unknown effect action")


class SPP_OT_effect(bpy.types.Operator):
    bl_idname = "spp.effect"
    bl_label = "Edit Mask Effect"
    bl_options = {"UNDO","INTERNAL"}
    action: EnumProperty(items=ACTIONS,options={"SKIP_SAVE"})
    index: IntProperty(default=-1,min=-1,options={"SKIP_SAVE"})
    destination: IntProperty(default=-1,min=-1,options={"SKIP_SAVE"})
    paint: BoolProperty(default=True,options={"SKIP_SAVE"})
    individual: BoolProperty(default=False,options={"SKIP_SAVE"})

    @classmethod
    def poll(cls,ctx):
        layer = mask_tools.current(ctx)
        return bool(layer and layer.mask and ctx.mode in {"OBJECT","PAINT_TEXTURE"})

    @classmethod
    def description(cls,ctx,props):
        return cls.bl_rna.properties["action"].enum_items[props.action].description

    def execute(self,ctx):
        from . import deck
        layer = mask_tools.current(ctx)
        try:
            nxt = apply(ctx,layer,self.action,self.index,self.destination,self.individual)
        except (ValueError,RuntimeError,IndexError,MemoryError) as exc:
            self.report({"WARNING"},str(exc)[:180] or "Not enough memory for this mask")
            return {"CANCELLED"}
        if nxt is not None:
            try:
                select(ctx,layer,nxt,self.paint)
            except (ValueError,RuntimeError) as exc:
                self.report({"WARNING"},str(exc)[:180])
            if self.action=="UNPACK":
                self.report({"INFO"},f"Recovered {nxt+1} steps. Before unpacking holds the original base.")
        deck.refresh(ctx)
        return {"FINISHED"}
