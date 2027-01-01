"""One editable stroke canvas can reveal all of a layer's PBR channels."""
import json

import bpy

from . import unified
import numpy as np
from bpy.props import EnumProperty

from . import channels, graph, mask_history, patterns, replay, inks


def stroke_color(scene,reveal):
    paint = scene.tool_settings.image_paint
    prefs = paint.unified_paint_settings
    if "_spp_previous_ink" not in scene:
        shared = 0. if unified.per_brush() else float(prefs.use_unified_color)
        scene["_spp_previous_ink"]=[shared,*prefs.color,*prefs.secondary_color]
    if unified.per_brush():
        unified.mask_brush(scene)
    else:
        prefs.use_unified_color=True
    prefs.color=(float(reveal),)*3
    prefs.secondary_color=(float(not reveal),)*3


def restore_colors(scene):
    previous=scene.get("_spp_previous_ink")
    if previous is not None:
        if len(previous)==7:
            prefs=scene.tool_settings.image_paint.unified_paint_settings
            prefs.color=previous[1:4]
            prefs.secondary_color=previous[4:7]
            if not unified.per_brush():
                prefs.use_unified_color=bool(previous[0])
        unified.restore_brush(scene)
        del scene["_spp_previous_ink"]


def color_ui(layout,mat,settings):
    canvas=settings.canvas
    if not canvas:
        return
    layer=graph.selected(mat)
    if layer and (canvas in (layer.coverage,layer.mask) or any(i.image==canvas for i in layer.masks)
                  or any(inks.coverage_image(layer,key)==canvas for key in inks.OTHER)):
        bar=layout.row(align=True)
        bar.operator("spp.material_strokes",text="White • reveal").mode="WHITE"
        bar.operator("spp.material_strokes",text="Black • hide").mode="BLACK"


class SPP_OT_material_strokes(bpy.types.Operator):
    bl_idname="spp.material_strokes"
    bl_label="Paint Material Strokes"
    bl_description="Paint shared coverage for all enabled channels. The layer mask stays independent"
    bl_options={"UNDO"}
    mode: EnumProperty(items=[("NEW","New material brush layer",""),
                              ("PAINT","Paint strokes",""),
                              ("REVEAL","Reveal with strokes","Start from hidden, then paint white to reveal"),
                              ("HIDE","Hide with strokes","Keep the layer visible and paint black to hide"),
                              ("WHITE","White",""),("BLACK","Black","")])

    @classmethod
    def poll(cls,context):
        obj=context.active_object
        return bool(obj and obj.type=="MESH" and obj.active_material and obj.active_material.spp_ready
                    and context.mode in {"OBJECT","PAINT_TEXTURE"})

    def execute(self,context):
        from .ui import start_paint,end_paint
        obj=context.active_object
        mat=obj.active_material
        layer=graph.selected(mat)
        if self.mode in {"WHITE","BLACK"}:
            if context.mode!="PAINT_TEXTURE":
                return {"CANCELLED"}
            stroke_color(context.scene,self.mode=="WHITE")
            return {"FINISHED"}
        if not obj.data.uv_layers.active or (len(obj.material_slots)>1 and obj.data.users>1):
            self.report({"WARNING"},"Use a UV mesh with single-user data for multiple material slots")
            return {"CANCELLED"}
        if self.mode=="NEW":
            end_paint(context)
            layer=graph.add_layer(mat,"Material strokes")
            layer.use_rough=True
            layer.blend_height="ADD"
            layer.blend_normal="RNM"
        if self.mode in {"NEW","REVEAL","HIDE"}:
            if not layer or layer.folder or layer.coverage:
                return {"CANCELLED"}
            layer.coverage=graph.make_image(layer.name+" • Strokes",int(mat.spp_size),float(self.mode=="HIDE"))
        if not layer or not layer.coverage:
            return {"CANCELLED"}
        layer.use_coverage=True
        mat.spp_preview=False
        try:
            start_paint(context,mat,False,channel="coverage")
            if self.mode=="HIDE":
                stroke_color(context.scene,False)
        except (ValueError,RuntimeError) as exc:
            end_paint(context)
            self.report({"WARNING"},str(exc)[:200])
            return {"FINISHED"} if self.mode!="PAINT" else {"CANCELLED"}
        return {"FINISHED"}


def source(layer):
    if layer.folder or layer.source!="RECOVERED" or not (
            layer.paint or any(inks.coverage_image(layer,k) for k in inks.OTHER)):
        return
    result=mask_history.source_row(layer)
    if result and result[1].paint_ops:
        return result[1]


def draw(layout,layer,mode):
    if layer.coverage:
        row=layout.row(align=True)
        row.prop(layer,"use_coverage")
        row.operator("spp.material_strokes",text="Paint strokes",icon="BRUSH_DATA").mode="PAINT"
        layout.label(text="One stroke drives enabled channels")
    elif not layer.folder and mode=="OBJECT":
        bar=layout.row(align=True)
        bar.operator("spp.material_strokes",text="Reveal with strokes").mode="REVEAL"
        bar.operator("spp.material_strokes",text="Hide with strokes").mode="HIDE"
    if mode=="OBJECT" and source(layer):
        layout.operator("spp.unpack_paint",icon="PACKAGE")


def runs(row):
    """Keep adjacent commands of the same color within an action together."""
    commands=json.loads(row.paint_ops)
    breaks=set(json.loads(row.paint_breaks or "[]"))
    groups=[]
    previous=None
    for index,command in enumerate(commands):
        kind,ink=command[:2]
        signature=(kind,ink,inks.extra(command))
        if index in breaks or signature!=previous:
            groups.append((ink,kind,[]))
            previous=signature
        # A standalone eraser must produce its own coverage image before
        # clipping older paint. Reuse the very same brush and pressure.
        groups[-1][2].append([kind,[1,1,1],*command[2:]])
    return groups


def unpack(obj,layer):
    row=source(layer)
    if not row:
        raise ValueError("Select a rebuilt color paint layer with recorded marks")
    mat=layer.id_data
    layers=mat.spp_layers
    index=mat.spp_index
    if layers[index]!=layer:
        raise ValueError("Select the original paint row")
    base=layer.paint or next(inks.coverage_image(layer,k) for k in inks.OTHER if inks.coverage_image(layer,k))
    size,height=base.size
    groups=runs(row)
    active=sum(flag for key,_,flag,*_ in graph.CHANNEL_INFO if getattr(layer,"use_"+key))
    for ink,kind,commands in groups:
        if ink is None and (inks.extra(commands[0]).get("erase",inks.ALL) & active) != active:
            raise ValueError("This eraser targets individual channels. Edit their coverage on the layer")
    if len(groups)>256 or size!=height or size>4096 or (len(groups)+1)*size*size>128_000_000:
        raise ValueError("Too large to separate. Try a smaller reconstruction size")
    target=replay.Target(obj,recorded=not layer.original_uid)
    before=set(bpy.data.images)
    name=layer.name
    visible=layer.visible
    link=layer.anchor_id
    start=len(layers)
    created=moved=0
    parts=[]
    try:
        for i,(ink,kind,commands) in enumerate(groups):
            if ink is None and not parts:
                continue
            # Render the footprint even when the command did not write RGB.
            px=replay.replay(target,[c[:8] for c in commands],size,inputs=row.inputs)
            if px is None or not px[:,:,3].any():
                continue
            label="Eraser" if ink is None else "Polygon fill" if kind>=0 else "Paint"
            data=patterns.mask_pixels(px[:,:,3])
            image=graph.packed(name+f" • {label} {i+1}",data)
            parts.append((ink,image,f"{i+1} • {label}",inks.extra(commands[0])))
        if not parts:
            raise ValueError("No contributing paint on the target mesh")
        # Copy once, keeping the old layer (including any hand edits) intact.
        channels.duplicate(mat,replace_images={"paint":None,**{"cover_"+k:None for k in inks.OTHER}},refresh=False)
        created=1
        mat.spp_ready=False
        root=layers[index]
        old=layers[index+1]
        old.anchor_id=root.anchor_id
        root.anchor_id=link
        old.visible=False
        root.name=name+" • Actions"
        root.source="PAINT_HISTORY"
        root.folder=True
        root.folded=False
        root.note="Recorded paint • Previous layer hidden below"
        depth=root.depth+1
        start=len(layers)
        imported={k for _,_,cmds in groups for k in inks.extra(cmds[0]) if k in inks.OTHER}
        for ink,image,label,fields in reversed(parts):
            item=layers.add()
            root,old=layers[index],layers[index+1]
            item.name=label
            item.source="STROKES"
            item.depth=depth
            if ink is None:
                item.folder=True
                item.mask=image
                item.invert=True
                item.note="Disable the mask to undo this erasure"
                depth+=1
            else:
                item.coverage=image
                item.color=ink[:3]
                item.use_color=old.use_color and not fields.get("skip",False)
                for prop in ("adjust","hue","saturation","value"):
                    setattr(item,prop,getattr(old,prop))
                for key,*_ in graph.CHANNEL_INFO[1:]:
                    if key in imported and key not in fields:
                        continue
                    if getattr(old,"use_"+key):
                        setattr(item,"use_"+key,True)
                        setattr(item,key,fields[key] if key in fields and getattr(old,"map_"+key) else getattr(old,key))
                        setattr(item,"blend_"+key,getattr(old,"blend_"+key))
                        # Any channel images on the duplicate stay independent
                        # from the hidden original, shared across the new runs.
                        if key not in fields:
                            setattr(item,"map_"+key,getattr(root,"map_"+key))
        for j in range(len(parts)):
            layers.move(start+j,index+1+j)
            moved+=1
        mat.spp_ready=True
        graph.build(mat)
    except Exception:
        mat.spp_ready=False
        if created:
            while len(layers)>start+moved:
                layers.remove(len(layers)-1)
            for _ in range(1+moved):
                layers.remove(index)
            layers[index].visible=visible
            layers[index].anchor_id=link
        for image in set(bpy.data.images)-before:
            if not image.users:
                bpy.data.images.remove(image)
        mat.spp_ready=True
        if created:
            graph.build(mat)
        raise
    finally:
        mat.spp_ready=True
    return len(parts),len(groups)-len(parts)


class SPP_OT_unpack_paint(bpy.types.Operator):
    bl_idname="spp.unpack_paint"
    bl_label="Separate Recorded Paint"
    bl_description="Replay the original colors as editable stroke layers, with eraser masks and a hidden backup"
    bl_options={"UNDO"}

    @classmethod
    def poll(cls,context):
        obj=context.active_object
        mat=obj.active_material if obj and obj.type=="MESH" else None
        layer=graph.selected(mat) if mat and mat.spp_ready else None
        return bool(context.mode=="OBJECT" and layer and source(layer))

    def execute(self,context):
        obj=context.active_object
        try:
            count,skipped=unpack(obj,graph.selected(obj.active_material))
            self.report({"INFO"},f"Separated {count} steps. Skipped {skipped} empty steps. Check the result.")
        except Exception as exc:
            self.report({"WARNING"},str(exc)[:200])
            return {"CANCELLED"}
        return {"FINISHED"}
