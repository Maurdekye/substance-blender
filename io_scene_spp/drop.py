"""Resolve and validate a shelf destination before touching the current paint session."""
from typing import NamedTuple

import bpy
import numpy as np
from bpy.props import BoolProperty, FloatProperty, IntProperty, IntVectorProperty, StringProperty

from . import (deck, finishes, graph, hits, palette, projection, sets,
               shapes, studio, targets, workspace)


class Target(NamedTuple):
    obj: object
    slot: int
    mat: object
    label: str
    mode: str
    row: int
    part: str
    hit: object
    xy: object
    effect: int = -1


def resolve(ctx, tab, *, xy=None, slot=-1, row=-1, part="CONTENT", masked=False, effect=-1):
    """XY refers to a model or UV view. Explicit slots and rows refer to the dock."""
    obj = ctx.active_object
    hit = None
    if xy is not None and ctx.area.type == "VIEW_3D":
        hit = hits.surface(ctx,xy)
        if not hit:
            raise ValueError("Point at a visible mesh")
        obj, slot = hit.obj, hit.slot
        row = -1
    elif xy is not None and ctx.area.type == "IMAGE_EDITOR":
        if ctx.space_data.use_image_pin:
            raise ValueError("Unpin this view to target the active UVs")
        u,v = ctx.region.view2d.region_to_view(*xy)
        if not (0 <= u <= 1 and 0 <= v <= 1):
            raise ValueError("Point inside the UV tile")
    elif xy is not None:
        raise ValueError("Point at the model or UV tile")
    elif tab.startswith("IMAGE"):
        raise ValueError("Drop a decal on the model or UV tile")
    if not obj or obj.type != "MESH" or not hits.selectable(ctx,obj) or not obj.is_editable:
        raise ValueError("Choose a selectable, editable mesh")
    if slot == -1:
        slot = obj.active_material_index
    if not 0 <= slot < len(obj.material_slots):
        raise ValueError("No material on this face")
    mat = obj.material_slots[slot].material
    if not mat or not mat.spp_ready or not mat.is_editable:
        raise ValueError("Choose a Painter texture set")
    if row >= 0 and not 0 <= row < len(mat.spp_layers):
        raise ValueError("That layer is no longer available")
    if effect>=0:
        if tab=="SURFACE":
            raise ValueError("Drop materials on the parent layer")
        row = mat.spp_index if row<0 else row
        part = "EFFECT"
    layer = mat.spp_layers[row] if 0<=row<len(mat.spp_layers) else graph.selected(mat)
    if part=="EFFECT" and not (layer and layer.mask and 0<=effect<len(layer.masks)):
        raise ValueError("Choose a visible mask effect")
    label = mat.spp_set or mat.name
    if tab == "SURFACE":
        mode = "REPLACE" if row >= 0 else ctx.window_manager.spp_finish_mode
        if masked:
            mode = "MASKED"
            label = "Masked fill • " + (layer.name if row>=0 else label)
        elif mode == "REPLACE":
            if not layer or layer.folder or layer.paint:
                raise ValueError("Replace a fill or material brush layer")
            label = "Replace " + layer.name
        elif mode == "PAINT":
            label = "Brush on " + label
        else:
            label = "Fill " + label
    elif tab.startswith("IMAGE"):
        mode = "DECAL" if hit else "UV_DECAL"
        label = ("Place on " if hit else "Place in UVs • ") + label
    else:
        mode = "BRUSH"
        if effect>=0:
            item = layer.masks[effect]
            label = ("Paint • " if item.image else "Add paint above ") + item.name
        elif row >= 0:
            if part == "MASK" and not layer.mask:
                raise ValueError("Choose a mask thumbnail")
            if part != "MASK" and layer.folder:
                raise ValueError("Choose a paint layer or a mask")
            label = ("Mask • " if part == "MASK" else "Paint • ") + layer.name
        else:
            if layer and layer.folder and not targets.current(mat)[0]:
                raise ValueError("Choose a paint layer or a mask")
            label = "Paint on " + label
    if not obj.data.uv_layers.active:
        raise ValueError("The mesh needs a UV map")
    if mode in {"BRUSH","PAINT","MASKED"} and (not obj.data.is_editable or
            (len(obj.material_slots)>1 and obj.data.users>1)):
        raise ValueError("Painting needs editable, single-user faces")
    if not sets.visible(obj,slot) and mode == "REPLACE" and row >= 0:
        raise ValueError("Show this texture set first")
    return Target(obj,slot,mat,label,mode,row,part,hit,xy,effect)


def graphic(source,tab,key,quality=512):
    """A built-in patch needs no new image or stroke while dragging."""
    if tab == "IMAGE_FILE":
        image = palette.user_image(source,key)
    elif tab == "IMAGE" and key in shapes.PATCHES:
        image = palette.existing(key)
        if image is None:
            return shapes.patch(key,quality)
    else:
        raise ValueError("Choose an available decal")
    if not min(image.size) or max(image.size) > 8192:
        raise ValueError("Choose a readable decal up to 8192 px")
    return image


def frame(ctx, dest, image, width, depth, angle):
    size = image.shape[1::-1] if isinstance(image,np.ndarray) else image.size
    if dest.mode == "DECAL":
        ev = dest.obj.evaluated_get(ctx.evaluated_depsgraph_get())
        return projection.surface_frame(ev,ctx.region_data,dest.hit,size,width,depth,angle)
    from . import uv_stamps
    return uv_stamps.frame(ctx.region,dest.xy,size,width,angle)


def prepare(ctx, source, dest, tab, key, width, depth, angle):
    image = graphic(source,tab,key)
    box = frame(ctx,dest,image,width,depth,angle)
    src = image if isinstance(image,np.ndarray) else projection.rgba(image)
    size = int(dest.mat.spp_size)
    if dest.mode == "DECAL":
        ev = dest.obj.evaluated_get(ctx.evaluated_depsgraph_get())
        pixels = projection.rasterize(ev.data,dest.slot,size,src,box,"DECAL",dest.mat.spp_project_faces)
    else:
        from . import uv_stamps
        pixels = uv_stamps.rasterize(src,size,box)
    if isinstance(image,np.ndarray):
        image = palette.patch(key,src)
    return image, pixels, box


def apply(ctx, dest, tab, key, width=.15, depth=.4, angle=0.):
    source = studio.material(ctx)
    mat = dest.mat
    decal = None
    stencil = None
    if tab.startswith("IMAGE"):
        decal = prepare(ctx,source,dest,tab,key,width,depth,angle)
    elif tab == "SURFACE":
        if key not in finishes.FINISHES:
            raise ValueError("Unknown material")
    elif tab == "STENCIL_FILE":
        stencil = palette.user_image(source,key)
        if not min(stencil.size) or max(stencil.size) > 8192:
            raise ValueError("Choose a readable stencil up to 8192 px")
    elif tab == "LOCAL":
        brush = bpy.data.brushes.get((key,None))
        if not brush or not brush.asset_data or not brush.get("spp_local_tip"):
            raise ValueError("Choose a local Painter brush")
    elif not ((tab == "BRUSH" and key in shapes.TIPS) or (tab == "STENCIL" and key in shapes.STAMPS)):
        raise ValueError("This asset is unavailable")

    from . import region_tool
    region_tool.stop(ctx)
    if (dest.obj != ctx.active_object or dest.slot != dest.obj.active_material_index or
            not sets.visible(dest.obj,dest.slot)):
        sets.choose(ctx,dest.obj,dest.slot,resume=False)
    if dest.row >= 0:
        targets.select(ctx,mat,dest.row,dest.part,paint=False,item=dest.effect,keep_preview=dest.effect>=0)
    if decal:
        from . import ui
        ui.end_paint(ctx)
        image,pixels,box = decal
        mat.spp_stamp = image
        projection.commit(mat,image,pixels,box,dest.mode)
        studio.focus(ctx,"LAYER")
    elif tab == "SURFACE":
        if bpy.ops.spp.finish(kind=key,mode=dest.mode) != {"FINISHED"}:
            raise ValueError("Unable to apply this material")
    else:
        palette.select_brush(ctx,mat,tab,key,stencil=stencil)
        brush = ctx.tool_settings.image_paint.brush
        if dest.xy is not None and brush and brush.mask_texture and brush.mask_texture_slot.mask_map_mode=="STENCIL":
            brush.mask_stencil_pos = dest.xy
    area = workspace.viewport(ctx)
    if area and area.spaces.active.shading.type not in {"MATERIAL","RENDERED"}:
        area.spaces.active.shading.type = "MATERIAL"
    workspace.sync(ctx)
    deck.refresh(ctx)


class SPP_OT_drop(bpy.types.Operator):
    bl_idname = "spp.drop"
    bl_label = "Drop Painter Asset"
    bl_options = {"INTERNAL","UNDO"}
    tab: StringProperty(options={"SKIP_SAVE"})
    key: StringProperty(options={"SKIP_SAVE"})
    xy: IntVectorProperty(size=2,default=(-1,-1),options={"SKIP_SAVE"})
    slot: IntProperty(default=-1,options={"SKIP_SAVE"})
    row: IntProperty(default=-1,options={"SKIP_SAVE"})
    part: StringProperty(default="CONTENT",options={"SKIP_SAVE"})
    masked: BoolProperty(options={"SKIP_SAVE"})
    effect: IntProperty(default=-1,min=-1,options={"SKIP_SAVE"})
    uid: StringProperty(options={"SKIP_SAVE"})
    width: FloatProperty(min=.00001,max=40.,default=.15,options={"SKIP_SAVE"})
    depth: FloatProperty(min=.001,max=4.,default=.4,options={"SKIP_SAVE"})
    angle: FloatProperty(options={"SKIP_SAVE"})

    @classmethod
    def poll(cls,ctx):
        return bool(studio.material(ctx) and ctx.mode in {"OBJECT","PAINT_TEXTURE"}
                    and ctx.area and ctx.area.type in {"VIEW_3D","IMAGE_EDITOR"})

    def execute(self,ctx):
        try:
            xy = tuple(self.xy) if min(self.xy) >= 0 else None
            dest = resolve(ctx,self.tab,xy=xy,slot=self.slot,row=self.row,part=self.part,masked=self.masked,
                           effect=self.effect)
            if self.uid and self.uid != str(dest.mat.session_uid):
                raise ValueError("The destination changed. Drop the asset again")
            apply(ctx,dest,self.tab,self.key,self.width,self.depth,self.angle)
            return {"FINISHED"}
        except (RuntimeError,ValueError,TypeError,ReferenceError,IndexError,KeyError,MemoryError) as exc:
            self.report({"WARNING"},str(exc)[:170] or "Unable to apply this asset")
            return {"CANCELLED"}
