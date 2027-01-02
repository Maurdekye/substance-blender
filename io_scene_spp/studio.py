"""Painter dock in a separate workspace, plus shared layer and brush controls."""
from types import SimpleNamespace

import bpy

from . import unified
from bpy.props import EnumProperty

from . import (graph, workspace, targets, sets, projectors, pick, brush_assets,
               paint_history, mask_tools, mesh_maps, stencils, slot_tools, thumbs, tools, quick, stack_tools, detail, inks, lighting, surface)

SECTIONS = [("LAYER", "Layer", "Channel settings, paint and fill properties"),
            ("MASK", "Mask", "Mask paint, selection, generators and effects"),
            ("ASSETS", "Assets", "Materials, decals, stencils and brush tips"),
            ("MAPS", "Maps", "Texture set settings and mesh maps"),
            ("SOURCE", "Source", "Project stacks, reconstruction and reports")]
SHORT = {"color": "Color", "rough": "Rough", "metal": "Metal", "height": "Height",
         "glow": "Emissive", "alpha": "Opacity", "normal": "Normal", "ao": "AO"}


def material(context):
    obj = context.active_object
    if obj and obj.type == "MESH" and obj.active_material and obj.active_material.spp_ready:
        return obj.active_material


def focus(context, kind):
    wm = getattr(context, "window_manager", None)
    if wm and hasattr(wm, "spp_section") and workspace.dedicated(context):
        wm.spp_section = kind


def insert(mat, name, kind, build=True):
    """Place a new row above the selection, or inside an open folder."""
    size = int(mat.spp_size)
    ref = graph.selected(mat)
    inside = bool(ref and ref.folder and not ref.folded)
    pos = mat.spp_index + int(inside) if ref else 0
    depth = ref.depth + int(inside) if ref else 0
    number = 1
    names = {layer.name for layer in mat.spp_layers}
    while f"{name} {number}" in names:
        number += 1
    name = f"{name} {number}"
    stack_tools.clear_marks(mat)
    image = graph.make_image(mat.spp_set + " • " + name, size) if kind == "PAINT" else None
    strokes = graph.make_image(name + " • Strokes", size, 0) if kind == "MATERIAL" else None
    mat.spp_ready = False
    try:
        layer = mat.spp_layers.add()
        layer.name = name
        layer.folder = kind == "FOLDER"
        layer.depth = depth
        layer.paint = image
        layer.coverage = strokes
        if kind == "MATERIAL":
            layer.use_rough = True
            layer.blend_height = "ADD"
            layer.blend_normal = "RNM"
        mat.spp_layers.move(len(mat.spp_layers) - 1, pos)
        mat.spp_index = pos
        mat.spp_layer_channel = "color"
        mat.spp_preview = False
        mat.spp_target = "STROKES" if strokes else "CONTENT"
    finally:
        mat.spp_ready = True
    if build:
        graph.build(mat)
    return graph.selected(mat)


class SPP_OT_add(bpy.types.Operator):
    bl_idname = "spp.add"
    bl_label = "Add Layer or Mask"
    bl_options = {"UNDO"}
    kind: EnumProperty(items=[("PAINT", "Paint", "Add a transparent paint layer and start drawing"),
                              ("FILL", "Fill", "Add an editable uniform fill"),
                              ("FOLDER", "Folder", "Add a folder for layers and masks"),
                              ("MATERIAL", "Material", "Paint the coverage of several channels with one stroke"),
                              ("WHITE", "White mask", "Show everything. Start with a black brush to hide"),
                              ("BLACK", "Black mask", "Hide everything. Start with a white brush to reveal")],
                       options={"SKIP_SAVE"})

    @classmethod
    def description(cls, context, props):
        return cls.bl_rna.properties["kind"].enum_items[props.kind].description

    @classmethod
    def poll(cls, context):
        return material(context) is not None and context.mode in {"PAINT_TEXTURE", "OBJECT"}

    def execute(self, context):
        from .ui import end_paint
        mat = material(context)
        layer = graph.selected(mat)
        mask = self.kind in {"WHITE", "BLACK"}
        if mask and (not layer or layer.mask):
            self.report({"WARNING"}, "Choose a layer without a mask")
            return {"CANCELLED"}
        end_paint(context)
        try:
            if mask:
                layer.mask = graph.make_image(layer.name + " • Mask", int(mat.spp_size), float(self.kind == "WHITE"))
                layer.use_mask = True
                layer.invert = False
            else:
                insert(mat, self.kind.title(), self.kind)
        except (ValueError, RuntimeError) as exc:
            self.report({"WARNING"}, str(exc)[:190])
            return {"CANCELLED"}
        try:
            targets.select(context, mat, mat.spp_index, "MASK" if mask else "CONTENT",
                           paint=mask or self.kind in {"PAINT", "MATERIAL"})
        except (ValueError, RuntimeError) as exc:
            self.report({"WARNING"}, "Created. " + str(exc)[:160])
        focus(context, "MASK" if mask else "LAYER")
        return {"FINISHED"}


class SPP_MT_layer(bpy.types.Menu):
    bl_label = "Layer"
    bl_idname = "SPP_MT_layer"

    def draw(self, context):
        from .ui import button
        layout = self.layout
        layout.operator("spp.add", text="Paint layer", icon="BRUSH_DATA").kind = "PAINT"
        from . import path_layers
        layout.operator("spp.path",text="Paint along path",icon="CURVE_BEZCURVE")
        if material(context) and path_layers.selected(material(context)):
            layout.operator("spp.path",text="Edit path",icon="GREASEPENCIL").edit = True
        layout.operator("spp.add", text="Material strokes", icon="MATERIAL").kind = "MATERIAL"
        layout.operator("spp.add", text="Fill layer", icon="COLOR").kind = "FILL"
        layout.operator("spp.image_fill", text="Image fill", icon="IMAGE_DATA").edit = False
        layout.operator("spp.add", text="Folder", icon="NEWFOLDER").kind = "FOLDER"
        mat = material(context)
        layout.separator()
        stack_tools.menu(layout)
        if mat and graph.selected(mat):
            layout.separator()
            layout.operator("spp.stack", text="Duplicate selection", icon="DUPLICATE").action = "DUPLICATE"
            button(layout, "INDENT", "Move into folder above", "TRIA_RIGHT")
            button(layout, "OUTDENT", "Move out of folder", "TRIA_LEFT")
            button(layout, "DELETE", "Remove layer or ungroup", "TRASH")
            if graph.selected(mat).source in {"REBUILD", "OTHER"}:
                layout.operator("spp.discard_folder", icon="TRASH")


class SPP_MT_mask(bpy.types.Menu):
    bl_label = "Mask"
    bl_idname = "SPP_MT_mask"

    def draw(self, context):
        layout = self.layout
        mat = material(context)
        layer = graph.selected(mat) if mat else None
        if not layer:
            layout.label(text="Select a layer or folder")
            return
        layout.operator("spp.pick_id", text="Add mask with color selection" if not layer.mask else
                        "Add color selection", icon="EYEDROPPER")
        stack_tools.menu(layout, mask=True)
        layout.separator()
        if layer.mask:
            layout.operator("spp.smart_save",text="Create smart mask",icon="ADD")
        layout.menu("SPP_MT_smart",text="Smart masks",icon="MOD_MASK")
        layout.separator()
        if not layer.mask:
            layout.operator("spp.add", text="Add black mask", icon="RADIOBUT_OFF").kind = "BLACK"
            layout.operator("spp.add", text="Add white mask", icon="RADIOBUT_ON").kind = "WHITE"
        else:
            layout.operator("spp.target", text="Paint mask", icon="BRUSH_DATA").part = "MASK"
            layout.prop(layer, "use_mask", text="Enable mask")
            layout.prop(layer, "invert")
            layout.prop(mat, "spp_preview", text="View mask")
            if workspace.dedicated(context):
                layout.operator("spp.options",text="Add effect",icon="ADD").section = "FX_ADD"
            layout.operator("spp.effect",text="Invert base below effects",icon="ARROW_LEFTRIGHT").action = "BACKGROUND"
            layout.operator("spp.effect",text="Add live Levels",icon="MODIFIER").action = "LEVELS"
            layout.operator("spp.mask_item", text="Remove mask and effects", icon="TRASH").action = "REMOVE"
        layout.separator()
        layout.operator("spp.quick_mask", text="Edit quick mask", icon="MOD_MASK").action = "EDIT"
        if layer.mask:
            layout.operator("spp.quick_mask", text="Use mask as quick mask").action = "FROM_LAYER"
        if mat.spp_quick_mask:
            layout.operator("spp.quick_mask", text="Add quick mask to layer").action = "TO_LAYER"
        layout.separator()
        layout.operator("spp.make_mask", text="Generator or filter", icon="MODIFIER").select_result = True
        layout.operator("spp.mask_selection", text="From selected faces", icon="FACESEL")
        layout.operator("spp.pick_mask", text="Polygon fill", icon="UV_ISLANDSEL").action = "ADD"


class SPP_MT_project(bpy.types.Menu):
    bl_label = "Painter Project"
    bl_idname = "SPP_MT_project"

    def draw(self, context):
        from .ui import button
        layout = self.layout
        layout.operator_context = "INVOKE_DEFAULT"
        layout.operator("import_scene.painter_spp", text="Import .spp", icon="IMPORT")
        layout.operator("spp.new_material", icon="MATERIAL")
        layout.prop(context.window_manager, "spp_keys", text="Painter shortcuts")
        for area in context.screen.areas:
            space = area.spaces.active
            if area.type == "VIEW_3D":
                layout.prop(space.overlay, "show_overlays", text="3D overlays")
            elif area.type == "IMAGE_EDITOR":
                layout.prop(space.overlay, "show_overlays", text="2D overlays")
                layout.prop(space.uv_editor, "show_uv", text="UV wireframe")
                layout.prop(space.uv_editor, "uv_edge_opacity", text="UV wire opacity", slider=True)
        if material(context):
            button(layout, "SAVE", "Pack edited images", "PACKAGE")
            layout.operator("wm.save_as_mainfile", text="Save as .blend", icon="FILE_TICK")
            layout.operator("export_scene.painter_spp",text="Save a copy as .spp",icon="DUPLICATE")
            layout.operator("spp.output", text="Export textures", icon="EXPORT")
            layout.separator()
            layout.operator("spp.texture_set", text="Check UVs", icon="UV").action = "CHECK"
            layout.operator("spp.bake_snapshot", icon="RENDER_STILL")
        layout.separator()
        from . import deck
        if deck.active(context):
            layout.operator("spp.workspace", text="Classic controls", icon="PROPERTIES").view = "CLASSIC"
        else:
            layout.operator("spp.workspace", text="Painter studio", icon="BRUSH_DATA").view = "OPEN"
        layout.operator("spp.workspace", text="New Painter workspace", icon="WORKSPACE").view = "NEW"


def paint_bar(layout, context, mat):
    from .ui import button
    if context.mode != "PAINT_TEXTURE":
        return
    settings = context.tool_settings.image_paint
    bar = layout.row(align=True)
    if settings.canvas:
        bar.label(text=settings.canvas.name, icon="BRUSH_DATA")
    else:
        bar.label(text="Select a paint target", icon="INFO")
    button(bar, "EXIT", "Done", "CHECKMARK")


def brush_controls(layout, context, mat):
    settings = context.tool_settings.image_paint
    brush = settings.brush
    if not brush or context.mode != "PAINT_TEXTURE":
        return
    row = layout.row(align=True)
    color = unified.owner(settings,"color")
    row.prop(color, "color", text="")
    row.prop(color, "secondary_color", text="")
    row.prop(brush, "blend", text="")
    paint_history.color_ui(layout, mat, settings)
    row = layout.row(align=True)
    row.prop(unified.owner(settings,"size"), "size", text="Size")
    row.prop(unified.owner(settings,"strength"), "strength", text="Flow", slider=True)
    row = layout.row(align=True)
    row.prop(brush, "spacing", text="Spacing")
    row.prop(brush, "use_smooth_stroke", text="Lazy mouse", toggle=True)
    if brush.use_smooth_stroke:
        row = layout.row(align=True)
        row.prop(brush, "smooth_stroke_radius", text="Radius")
        row.prop(brush, "smooth_stroke_factor", text="Smoothing")
    row = layout.row(align=True)
    row.prop(brush, "stroke_method", text="")
    row.prop(brush, "curve_distance_falloff_preset", text="")
    stencils.paint_ui(layout, context, mat)


def layer_controls(layout, context, mat, layer):
    box = layout.column(align=True)
    box.prop(layer, "name", text="", icon="FILE_FOLDER" if layer.folder else "BRUSH_DATA" if layer.paint else "COLOR")
    row = box.row(align=True)
    row.prop(layer, "opacity", text="Layer", slider=True)
    if layer.mask:
        op = row.operator("spp.target", text="Mask", icon="MOD_MASK")
        op.part = "MASK"
    else:
        row.menu("SPP_MT_mask", text="Add mask", icon="MOD_MASK")
    if layer.note:
        for note in layer.note.split(" • "):
            box.label(text=note, icon="INFO")
    if layer.source == "REBUILD":
        detail.draw(box, mat, layer)
    if layer.folder:
        lighting.draw(box, layer)
        return
    if layer.fill_image and layer.fill_settings:
        box.operator("spp.image_fill", text="Edit mapping as copy", icon="IMAGE_DATA").edit = True
    surface.controls(box, layer)
    if layer.stamp:
        box.operator("spp.projector", text="Edit placement", icon="EMPTY_DATA").action = "EDIT"
    if layer.coverage or paint_history.source(layer):
        paint_history.draw(box, layer, context.mode)
    grid = box.grid_flow(row_major=True, columns=4, even_columns=True, align=True)
    for key, *_ in graph.CHANNEL_INFO:
        grid.prop(layer, "use_" + key, text=SHORT[key], toggle=True)
    for key, label, *_ in graph.CHANNEL_INFO:
        if not getattr(layer, "use_" + key):
            continue
        image = layer.paint if key == "color" else getattr(layer, "map_" + key)
        row = box.row(align=True)
        if image:
            row.label(text=label, icon="IMAGE_DATA")
            row.operator("spp.channel", text="Paint", icon="BRUSH_DATA").channel = key
            op = row.operator("spp.channel", text="", icon="X")
            op.channel = key
            op.action = "CLEAR"
        else:
            if key in {"color", "normal", "glow"}:
                row.label(text=label)
                if key=="color":
                    from . import color_links
                    color_links.field(row,layer)
                else:
                    row.prop(layer, key, text="")
            else:
                row.prop(layer, key, text=label, slider=True)
            row.operator("spp.channel", text="", icon="BRUSH_DATA").channel = key
        inks.draw(box, layer, key, label, row)
    if layer.use_color:
        box.prop(layer, "adjust")
        if layer.adjust:
            for key in ("hue", "saturation", "value"):
                box.prop(layer, key, slider=True)


def mask_controls(layout, context, mat, layer):
    if not layer.mask:
        row = layout.row(align=True)
        row.operator("spp.add", text="Black mask", icon="RADIOBUT_OFF").kind = "BLACK"
        row.operator("spp.add", text="White mask", icon="RADIOBUT_ON").kind = "WHITE"
        layout.operator("spp.mask_selection", icon="FACESEL")
    else:
        row = layout.row(align=True)
        row.prop(layer, "use_mask", text="Enabled", toggle=True)
        row.prop(layer, "invert", text="Invert", toggle=True)
        row.prop(mat, "spp_preview", text="View mask", toggle=True)
        layout.operator("spp.target", text="Paint base mask", icon="BRUSH_DATA").part = "MASK"
    pick.pick_ui(layout, mat)
    mask_tools.SPP_PT_masks.draw(SimpleNamespace(layout=layout), context)


def stack(layout, context, mat):
    from .ui import button
    row = layout.row(align=True)
    row.prop(mat, "spp_layer_channel", text="")
    row.operator("spp.add", text="", icon="BRUSH_DATA").kind = "PAINT"
    row.operator("spp.add", text="", icon="COLOR").kind = "FILL"
    row.operator("spp.add", text="", icon="NEWFOLDER").kind = "FOLDER"
    row.menu("SPP_MT_mask", text="", icon="MOD_MASK")
    row.menu("SPP_MT_layer", text="", icon="DOWNARROW_HLT")
    if not mat.spp_layers:
        row = layout.row(align=True)
        row.operator("spp.add", text="Paint", icon="BRUSH_DATA").kind = "PAINT"
        row.operator("spp.add", text="Fill", icon="COLOR").kind = "FILL"
        row.operator("spp.add", text="Material", icon="MATERIAL").kind = "MATERIAL"
        if mat.spp_source:
            layout.prop(mat, "spp_rebuild_size", text="Rebuild size")
            layout.operator("spp.rebuild_stack", text="Rebuild original layers", icon="FILE_REFRESH")
            layout.label(text="Approximation over saved maps", icon="INFO")
        return
    row = layout.row()
    row.template_list("SPP_UL_layers", "dock", mat, "spp_layers", mat, "spp_index", rows=5, maxrows=12)
    col = row.column(align=True)
    for action, icon in (("UP", "TRIA_UP"), ("DOWN", "TRIA_DOWN")):
        button(col, action, "", icon)
    col.operator("spp.stack", text="", icon="DUPLICATE").action = "DUPLICATE"
    marked = sum(l.marked for l in mat.spp_layers)
    if marked:
        col.operator("spp.stack", text="", icon="TRASH").action = "DELETE"
        row = layout.row(align=True)
        row.label(text=f"{marked} selected")
        row.operator("spp.stack", text="Group", icon="NEWFOLDER").action = "GROUP"
        row.operator("spp.stack", text="", icon="X").action = "CLEAR"
    else:
        button(col, "DELETE", "", "TRASH")
    layer = graph.selected(mat)
    key = mat.spp_layer_channel
    if layer and (layer.folder or getattr(layer, "use_" + key)):
        row = layout.row(align=True)
        if key != "normal" or not layer.folder:
            row.prop(layer, "blend" if key == "color" else "blend_" + key, text="")
        row.prop(layer, "opacity_" + key, slider=True, text=SHORT[key])


def draw(layout, context):
    from . import ui
    wm = context.window_manager
    ob = context.active_object
    layout.use_property_decorate = False
    layout.use_property_split = False
    layout.operator_context = "INVOKE_DEFAULT"
    if ob:
        layout.context_pointer_set("object", ob)
    row = layout.row(align=True)
    row.menu("SPP_MT_project", text="", icon="FILE")
    workspace.draw_views(row, context)
    row.prop(wm, "spp_keys", text="", icon="EVENT_K", toggle=True)
    row.operator("spp.tool", text="", icon="EXPORT").action = "EXPORT"
    if context.workspace.get("_spp_layout_error"):
        layout.label(text=context.workspace["_spp_layout_error"], icon="ERROR")
    if projectors.find(ob):
        projectors.draw(layout, ob)
        return
    sets.draw(layout, ob)
    mat = material(context)
    if not mat:
        layout.operator("import_scene.painter_spp", text="Import .spp", icon="IMPORT")
        layout.operator("spp.new_material", icon="MATERIAL")
        slot_tools.draw(layout, context, ob)
        return
    row = layout.row(align=True)
    row.label(text="Layers", icon="RENDERLAYERS")
    row.prop(mat, "spp_display_channel", text="")
    if mat.spp_preview:
        row.prop(mat, "spp_preview", text="", icon="MOD_MASK", toggle=True)
    if mat.spp_display_channel == "MESH":
        if mat.spp_mesh_index < len(mat.spp_mesh_maps):
            layout.label(text=mat.spp_mesh_maps[mat.spp_mesh_index].name, icon="IMAGE_DATA")
        else:
            layout.label(text="Load or bake a mesh map in Maps", icon="INFO")
    stack(layout, context, mat)
    tools.toolbar(layout, context)
    layout.separator(factor=.5)
    layout.row(align=True).prop(wm, "spp_section", expand=True)
    paint_bar(layout, context, mat)
    if context.mode == "PAINT_TEXTURE" or mat.spp_quick_mask:
        quick.draw(layout, context, mat)
    layer = graph.selected(mat)
    section = wm.spp_section
    if section in {"LAYER", "MASK"}:
        if context.mode == "PAINT_TEXTURE":
            brush_controls(layout, context, mat)
        if layer and section == "LAYER":
            layer_controls(layout, context, mat, layer)
        elif layer:
            mask_controls(layout, context, mat, layer)
        else:
            layout.label(text="Add a layer to start painting", icon="INFO")
    elif section == "ASSETS":
        layout.row(align=True).prop(wm, "spp_asset_type", expand=True)
        if wm.spp_asset_type == "SURFACE":
            surface.shelf(layout, context)
        elif wm.spp_asset_type == "STAMPS":
            ui.SPP_PT_stamps.draw(SimpleNamespace(layout=layout), context)
        elif brush_assets.SPP_PT_tips.poll(context):
            brush_assets.SPP_PT_tips.draw(SimpleNamespace(layout=layout), context)
        else:
            layout.label(text="Choose a paintable target to use tips", icon="INFO")
    elif section == "MAPS":
        layout.prop(mat, "spp_size")
        layout.prop(mat, "spp_display_ao")
        slot_tools.draw(layout, context, ob)
        mesh_maps.SPP_PT_mesh_maps.draw(SimpleNamespace(layout=layout), context)
    else:
        layout.operator("import_scene.painter_spp", text="Import .spp", icon="IMPORT")
        if ui.SPP_PT_reference.poll(context):
            ui.SPP_PT_reference.draw(SimpleNamespace(layout=layout), context)
        if ui.SPP_PT_unassigned.poll(context):
            ui.SPP_PT_unassigned.draw(SimpleNamespace(layout=layout), context)
    layout.separator()
    row = layout.row(align=True)
    row.prop(wm, "spp_keys", text="Painter keys", icon="EVENT_K", toggle=True)
    row.operator("spp.tool", text="Export textures", icon="EXPORT").action = "EXPORT"


class SPP_PT_studio(bpy.types.Panel):
    bl_idname = "SPP_PT_studio"
    bl_label = "Painter"
    bl_context = "scene"
    bl_space_type = "PROPERTIES"
    bl_region_type = "WINDOW"
    bl_options = {"HIDE_HEADER"}
    bl_order = -500

    @classmethod
    def poll(cls, context):
        return workspace.dedicated(context)

    def draw(self, context):
        draw(self.layout, context)


CLASSES = (SPP_OT_add, SPP_MT_mask, SPP_MT_layer, SPP_MT_project, SPP_PT_studio)
