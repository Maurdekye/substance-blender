"""Use native fields for keyboard entry, color management and advanced settings."""
from types import SimpleNamespace

import bpy
from bpy.props import StringProperty

from . import (deck, interface, studio, graph, workspace, tools, sets, surface, brush_assets,
               mesh_maps, slot_tools, quick, projectors)


def color(layout, owner, name):
    if owner:
        layout.template_color_picker(owner, name, value_slider=True)
        layout.prop(owner,name,text="")


def list_property(layout, owner, name):
    col = layout.column(align=True)
    col.prop(owner,name,expand=True)


def section(layout, ctx, name):
    from . import ui
    wm = ctx.window_manager
    obj = ctx.active_object
    mat = studio.material(ctx)
    layer = graph.selected(mat) if mat else None
    view = SimpleNamespace(layout=layout)
    layout.use_property_decorate = False
    layout.operator_context = "INVOKE_DEFAULT"
    if projectors.find(obj) and name in {"LAYER","MAPS"}:
        projectors.draw(layout,obj)
        return
    if name == "VIEW":
        workspace.draw_views(layout,ctx)
        layout.prop(wm,"spp_keys",text="Painter shortcuts")
        for area in ctx.screen.areas:
            sp = area.spaces.active
            if area.type == "VIEW_3D":
                layout.operator("spp.isolate",text="Only active model",icon="SOLO_ON",depress=bool(sp.local_view))
                layout.prop(sp.overlay,"show_overlays",text="Model overlays")
                layout.prop(sp,"show_gizmo",text="Navigation gizmo")
                if sp.shading.type == "MATERIAL":
                    layout.prop(sp.shading,"studio_light",text="Lighting")
                    layout.prop(sp.shading,"studiolight_intensity",text="Intensity")
                    layout.prop(sp.shading,"studiolight_rotate_z",text="Rotation")
            if area.type == "IMAGE_EDITOR":
                layout.prop(sp.overlay,"show_overlays",text="2D overlays")
                layout.prop(sp.uv_editor,"show_uv",text="UV wireframe")
                layout.prop(sp.uv_editor,"uv_edge_opacity",text="Wire opacity")
        layout.separator()
        layout.operator("spp.workspace",text="Classic controls",icon="PROPERTIES").view = "CLASSIC"
    elif name == "FILTER":
        layout.prop(wm, "spp_finish_search", text="", icon="VIEWZOOM")
        list_property(layout,wm,"spp_finish_category")
        layout.separator()
        layout.prop(wm,"spp_material_full")
        layout.operator("import_scene.painter_brushes",text="Import .spsm or .sppr",icon="FILE_FOLDER")
    elif name == "MAPS":
        if mat:
            layout.prop(mat,"spp_size")
            layout.prop(mat,"spp_display_ao")
            layout.operator("spp.texture_set",text="Check UVs",icon="UV").action = "CHECK"
        slot_tools.draw(layout,ctx,obj)
        if mat:
            mesh_maps.SPP_PT_mesh_maps.draw(view,ctx)
            layout.operator("spp.tool",text="Bake mesh maps",icon="RENDER_STILL").action = "BAKE"
    elif not mat:
        layout.label(text="Open a project or set up a material first")
    elif name == "CHANNEL":
        list_property(layout,mat,"spp_layer_channel")
    elif name == "DISPLAY":
        if mat.spp_preview:
            layout.prop(mat,"spp_preview")
        list_property(layout,mat,"spp_display_channel")
        if mat.spp_mesh_maps:
            layout.prop(mat,"spp_mesh_index")
    elif name == "BLEND" and layer:
        k = mat.spp_layer_channel
        layout.prop(layer, "blend" if k=="color" else "blend_"+k, text="Mode")
        layout.prop(layer, "opacity_"+k, text=interface.CHANNELS[k],slider=True)
    elif name == "NAME" and layer:
        layout.prop(layer,"name",text="")
    elif name == "COLOR":
        from . import region_paint
        color(layout,region_paint.brush(ctx),"color")
        layout.operator("spp.tool", text="Swap colors    X", icon="ARROW_LEFTRIGHT").action="INVERT"
    elif name.startswith("SWATCH_") and mat and name[7:].isdigit():
        from . import color_links
        color_links.pick(layout,mat,int(name[7:]),color)
    elif name == "BASE" and layer:
        from . import color_links
        color_links.draw(layout,layer,color)
    elif name == "BRUSH":
        tools.toolbar(layout,ctx)
        studio.brush_controls(layout,ctx,mat)
        if ctx.mode=="PAINT_TEXTURE":
            quick.draw(layout,ctx,mat)
        if brush_assets.SPP_PT_tips.poll(ctx):
            brush_assets.SPP_PT_tips.draw(view,ctx)
    elif name == "SURFACE" and layer:
        surface.controls(layout,layer)
    elif name == "LAYER" and layer:
        studio.layer_controls(layout,ctx,mat,layer)
    elif name.startswith("FX_") and layer and layer.mask:
        from . import effect_ui
        effect_ui.popup(layout,ctx,name,layer)
    elif name == "MASK" and layer:
        studio.mask_controls(layout,ctx,mat,layer)
    elif name == "STAMPS":
        ui.SPP_PT_stamps.draw(view,ctx)
        if brush_assets.SPP_PT_tips.poll(ctx):
            brush_assets.SPP_PT_tips.draw(view,ctx)
    elif name == "SOURCE":
        if mat.spp_source:
            ui.SPP_PT_reference.draw(view,ctx)
        else:
            layout.label(text="No original layers in this material")
        if ui.SPP_PT_unassigned.poll(ctx):
            ui.SPP_PT_unassigned.draw(view,ctx)
    elif name == "ASSETS":
        surface.shelf(layout,ctx)
    elif name == "POLYGON":
        from . import region_ui
        region_ui.popup(layout,ctx,mat)
    else:
        layout.label(text="Select a layer first")


NAMES = {"FX_ADD":"Add mask effect","FX_VALUES":"Mask effect","FX_BLEND":"Effect blending",
         "FX_NAME":"Effect name","FX_LINK":"Link a mask","COLOR":"Brush color","BASE":"Base color","BRUSH":"Brush settings","LAYER":"Layer",
         "MASK":"Mask effects","VIEW":"View and shortcuts","DISPLAY":"Viewport channel","BLEND":"Blending",
         "CHANNEL":"Layer channel","FILTER":"Find a material","MAPS":"Texture set","NAME":"Layer name",
         "SOURCE":"Original layers","STAMPS":"Decals and stencils","POLYGON":"Fill region",
         "SURFACE":"Surface detail","ASSETS":"Materials"}


class SPP_OT_options(bpy.types.Operator):
    bl_idname = "spp.options"
    bl_label = "Painter Settings"
    bl_options = {"INTERNAL"}
    section: StringProperty(options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        return deck.active(context)

    def invoke(self, context, event):
        small = self.section in {"FX_BLEND","FX_NAME","FX_LINK","COLOR","BASE","NAME","BLEND","FILTER","CHANNEL","DISPLAY","POLYGON"}
        return context.window_manager.invoke_popup(self,width=236 if small else 263 if self.section.startswith("SWATCH_") else 343)

    def draw(self, context):
        if not self.section.startswith("SWATCH_"):
            self.layout.label(text=NAMES.get(self.section,"Painter"))
        section(self.layout,context,self.section)

    def execute(self, context):
        return {"FINISHED"}


CLASSES = (SPP_OT_options,)
