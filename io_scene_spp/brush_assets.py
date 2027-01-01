"""Make reusable local Texture Paint brushes without changing a linked brush."""
import json
import math

import bpy

from . import unified
import numpy as np
from bpy.props import EnumProperty, IntProperty, StringProperty

from . import graph, patterns, tips


def preview(preset,inputs):
    if preset["kind"]=="BITMAP":
        data=tips.bitmap(preset,inputs,{})
        if data is None:
            raise ValueError("No image for this tip. Reimport with original images enabled")
        return data
    edge=(np.arange(512,dtype=np.float32)+.5)/256-1
    return tips.shape(edge[None,:],edge[:,None],preset,step=1/256)


def activate(context,brush):
    if not brush or brush.library or not brush.asset_data or not brush.get("spp_local_tip"):
        raise ValueError("Choose a local Painter brush")
    settings=context.tool_settings.image_paint
    current=settings.brush
    previous=""
    if current and not current.get("spp_local_tip"):
        ref=settings.brush_asset_reference
        if ref:
            previous=json.dumps({k:getattr(ref,k) for k in
                       ("asset_library_type","asset_library_identifier","relative_asset_identifier")})
    status=bpy.ops.brush.asset_activate(asset_library_type="LOCAL",relative_asset_identifier="Brush/"+brush.name)
    if status!={"FINISHED"} or settings.brush!=brush:
        raise ValueError("Cannot activate local brush here")
    unified.mask_brush(context.scene)
    if previous:
        context.scene.spp_prior_brush=previous


def fit(context,brush):
    if not brush or brush.library or not brush.get("spp_local_tip") or not brush.mask_texture:
        raise ValueError("Select a local stencil brush")
    area=context.area
    if not area or area.type not in {"VIEW_3D","IMAGE_EDITOR"}:
        area=next((a for a in context.screen.areas if a.type in {"VIEW_3D","IMAGE_EDITOR"}),None)
    region=next((r for r in area.regions if r.type=="WINDOW"),None) if area else None
    if not region:
        raise ValueError("Open a 3D or UV view first")
    w,h=brush.mask_texture.image.size
    if not min(w,h):
        raise ValueError("Missing stencil image")
    scale=.35*min(region.width/w,region.height/h)
    brush.mask_stencil_pos=(region.width*.5,region.height*.5)
    from . import stencil_view
    stencil_view.resize(brush,(max(1,w*scale),max(1,h*scale)))
    brush.mask_texture_slot.angle=0


def create(context,name,coverage,tip=None,screen=False):
    base=context.tool_settings.image_paint.brush
    if not base or base.image_brush_type!="DRAW":
        raise ValueError("Choose a Draw brush such as Paint Hard first")
    if max(coverage.shape)>2048:
        scale=2048/max(coverage.shape)
        y,x=[((np.arange(max(1,round(n*scale)))+.5)*n/max(1,round(n*scale))).astype(int)
             for n in coverage.shape]
        coverage=coverage[y[:,None],x]
    name="Painter • "+name.replace("/","-").replace(chr(92),"-")[:36]
    image=graph.packed(name,patterns.mask_pixels(coverage))
    texture=bpy.data.textures.new(name,type="IMAGE")
    brush=None
    try:
        texture.image=image
        texture.extension="CLIP"
        texture.use_alpha=False
        brush=base.copy()
        from . import tip_stack
        tip_stack.reset_tags(brush)
        brush.name=name
        brush["spp_local_tip"]=True
        if not brush.asset_data:
            brush.asset_mark()
        brush.texture=None
        brush.mask_texture=texture
        brush.mask_texture_slot.mask_map_mode="STENCIL" if screen else "VIEW_PLANE"
        brush.use_secondary_overlay=screen
        if screen:
            brush[tip_stack.SCREEN]=True
            brush.use_secondary_overlay_override=False
            brush.mask_overlay_alpha=45
            fit(context,brush)
            from . import deck, stencil_view
            if deck.active(context):
                stencil_view.manage(brush)
        brush.mask_texture_slot.angle=0
        brush.mask_texture_slot.use_rake=False
        brush.mask_texture_slot.use_random=False
        if tip:
            brush.spacing=min(1000,max(1,round(tip["spacing"]*100)))
            brush.mask_texture_slot.angle=tip["angle"]%(math.pi*2)
            brush.mask_texture_slot.use_rake=tip["follow"]
            brush.use_pressure_size=tip["scale"]<1
            brush.use_pressure_strength=tip["flow"]<1
        activate(context,brush)
        return brush
    except Exception:
        if brush:
            bpy.data.brushes.remove(brush)
        bpy.data.textures.remove(texture)
        bpy.data.images.remove(image)
        raise


class SPP_OT_tip(bpy.types.Operator):
    bl_idname="spp.brush_tip"
    bl_label="Choose Brush Tip"
    bl_description="Create or select a local Blender brush. New tips use the current Draw brush as a starting point"
    bl_options={"UNDO"}
    mode: EnumProperty(items=[("ALPHA","Stamp transparency",""),("LUMA","Stamp brightness",""),
                              ("SCREEN_LUMA","On-screen brightness stencil",""),
                              ("SCREEN_ALPHA","On-screen alpha stencil",""),
                              ("FIT","Center and fit stencil",""),
                              ("SOURCE","Recorded tip",""),("LOCAL","Existing tip",""),
                              ("RESTORE","Restore previous brush","")])
    index: IntProperty(min=0)
    brush_name: StringProperty()

    @classmethod
    def poll(cls,context):
        obj=context.active_object
        return bool(context.mode=="PAINT_TEXTURE" and obj and obj.active_material and obj.active_material.spp_ready)

    def execute(self,context):
        mat=context.active_object.active_material
        try:
            if self.mode=="RESTORE":
                previous=json.loads(context.scene.spp_prior_brush)
                if bpy.ops.brush.asset_activate(**previous)!={"FINISHED"}:
                    raise ValueError("Select the prior brush in the asset shelf")
                context.scene.spp_prior_brush=""
            elif self.mode=="FIT":
                fit(context,context.tool_settings.image_paint.brush)
            elif self.mode=="LOCAL":
                brush = bpy.data.brushes.get((self.brush_name,None))
                if brush and brush.get("spp_preset_id"):
                    from . import palette
                    palette.select_brush(context,mat,"LOCAL",self.brush_name)
                else:
                    activate(context,brush)
            elif self.mode=="SOURCE":
                row=mat.spp_source[mat.spp_source_index]
                tip=json.loads(row.tip_settings)[self.index]
                data=preview(tip,row.inputs)
                create(context,row.name.split("  [")[0],data,tip)
            else:
                if not mat.spp_stamp:
                    raise ValueError("Choose a stamp image first")
                data=tips.channel(mat.spp_stamp,self.mode.endswith("ALPHA"))
                screen=self.mode.startswith("SCREEN_")
                name=("Stencil • " if screen else "")+mat.spp_stamp.name
                create(context,name,data,screen=screen)
            return {"FINISHED"}
        except (RuntimeError,ValueError,IndexError,KeyError,TypeError,AttributeError) as exc:
            self.report({"WARNING"},str(exc)[:180])
            return {"CANCELLED"}


def source_ui(layout,row):
    if not row.tip_settings:
        return
    layout.label(text="Copy recorded tips to local brushes")
    for i,tip in enumerate(json.loads(row.tip_settings)):
        name={"ROUND":"Round","CONE":"Cone","BOX":"Rectangle",
              "BITMAP":"Image","FALLBACK":"Round fallback"}.get(tip["kind"],"Tip")
        if tip["kind"]!="BITMAP":
            name+=f' • {tip["hard"]:.0%} hard'
        op=layout.operator("spp.brush_tip",text=name+f' • {tip["spacing"]:.0%} spacing',icon="BRUSH_DATA")
        op.mode="SOURCE"
        op.index=i


class SPP_PT_tips(bpy.types.Panel):
    bl_label="Brush Tips"
    bl_idname="SPP_PT_tips"
    bl_parent_id="SPP_PT_layers"
    bl_space_type="VIEW_3D"
    bl_region_type="UI"
    bl_category="Painter"

    @classmethod
    def poll(cls,context):
        return SPP_OT_tip.poll(context)

    def draw(self,context):
        layout=self.layout
        mat=context.active_object.active_material
        brush=context.tool_settings.image_paint.brush
        if brush:
            layout.label(text=brush.name,icon="BRUSH_DATA")
            if brush.get("spp_local_tip"):
                layout.prop(brush,"spacing")
                if brush.mask_texture_slot.mask_map_mode=="STENCIL":
                    box=layout.box()
                    box.label(text="Screen stencil")
                    box.prop(brush,"mask_stencil_pos",text="Position")
                    box.prop(brush,"mask_stencil_dimension",text="Size")
                    box.prop(brush.mask_texture_slot,"angle",text="Rotation")
                    box.prop(brush,"use_secondary_overlay",text="Show overlay")
                    from . import stencil_view
                    if stencil_view.enabled(brush):
                        box.operator("spp.brush_value",text=f"Overlay opacity  {stencil_view.opacity(brush)}%").key="overlay"
                    else:
                        box.prop(brush,"mask_overlay_alpha",text="Overlay opacity",slider=True)
                    box.operator("spp.brush_tip",text="Center and fit").mode="FIT"
                else:
                    layout.prop(brush.mask_texture_slot,"angle",text="Tip angle")
                    layout.prop(brush.mask_texture_slot,"use_rake",text="Follow stroke")
                row=layout.row(align=True)
                row.prop(brush,"use_pressure_size",text="Pressure size",toggle=True)
                row.prop(brush,"use_pressure_strength",text="Strength",toggle=True)
        if context.scene.spp_prior_brush:
            layout.operator("spp.brush_tip",text="Restore prior brush").mode="RESTORE"
        layout.operator("import_scene.painter_brushes",text="Import brushes (.sppr)",icon="FILE_FOLDER")
        layout.label(text="New brush from a stamp")
        bar=layout.row(align=True)
        bar.prop(mat,"spp_stamp",text="")
        bar.operator("spp.load_image",text="",icon="FILE_FOLDER")
        if mat.spp_stamp:
            row=layout.row(align=True)
            row.operator("spp.brush_tip",text="Brightness").mode="LUMA"
            row.operator("spp.brush_tip",text="Alpha").mode="ALPHA"
            layout.label(text="Stencil fixed to the screen")
            row=layout.row(align=True)
            row.operator("spp.brush_tip",text="Brightness").mode="SCREEN_LUMA"
            row.operator("spp.brush_tip",text="Alpha").mode="SCREEN_ALPHA"
        if mat.spp_source and mat.spp_source_index<len(mat.spp_source):
            row=mat.spp_source[mat.spp_source_index]
            if row.tip_settings:
                layout.label(text=row.name)
                source_ui(layout,row)
            else:
                layout.label(text="Select a paint row in Original Painter Stack")
        local=[b for b in bpy.data.brushes if not b.library and b.get("spp_local_tip") and b.asset_data and not b.get("_spp_working_tip")]
        if local:
            layout.label(text="Brushes in this file")
            if len(local)>16:
                layout.prop(context.window_manager,"spp_brush_search",text="",icon="VIEWZOOM")
                query=context.window_manager.spp_brush_search.casefold().strip()
                local=[b for b in local if query in b.name.casefold()]
                if len(local)>16:
                    layout.label(text=f"Showing 16 of {len(local)} • type to filter")
            for b in local[:16]:
                op=layout.operator("spp.brush_tip",text=b.name,depress=b==brush)
                op.mode="LOCAL"
                op.brush_name=b.name
