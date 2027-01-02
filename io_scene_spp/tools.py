"""Painter-style native brush switching and preview commands for the dedicated layout."""
import bpy

from . import unified
from bpy.props import EnumProperty

from . import graph, targets, workspace, brush_assets, paint_history

TOOLS = (("PAINT", "Paint", "BRUSH_DATA", "Draw on the selected paint image, strokes or mask"),
         ("ERASE", "Eraser", "X", "Erase image alpha or paint black on a mask or material stroke"),
         ("PROJECT", "Projection", "IMAGE_PLANE", "Project the chosen image onto the model as a decal"),
         ("POLYGON", "Polygon fill", "UV_FACESEL", "Fill faces, UV islands, loops or patches on a paint layer or mask"),
         ("SMEAR", "Smudge", "HAND", "Use Blender's Smear brush"),
         ("CLONE", "Clone", "DUPLICATE", "Use Blender's Clone brush"),
         ("BLUR", "Blur", "MOD_SMOOTH", "Soften paint with Blender's Blur brush"),
         ("BUCKET", "Fill", "COLOR", "Use the image Fill brush"))
COMMANDS = [("MATERIAL", "Material", "Return from channel, mesh map or mask view"),
            ("CHANNEL", "Next channel", "Solo the next channel"),
            ("PREVIOUS", "Previous channel", "Solo the previous channel"),
            ("MESH", "Next mesh map", "Solo the next available mesh map"),
            ("MESH_BACK", "Previous mesh map", "Solo the previous available mesh map"),
            ("INVERT", "Invert grayscale", "Invert the brush grayscale or swap the paint colors"),
            ("MIRROR", "Symmetry", "Toggle the X symmetry axis"),
            ("LAZY", "Lazy mouse", "Toggle stroke stabilization"),
            ("LARGER", "Increase size", "Increase brush size by 10%"),
            ("SMALLER", "Decrease size", "Decrease brush size by 10%"),
            ("STENCIL", "Toggle stencil", "Temporarily disable a local screen stencil or restore it"),
            ("EXPORT", "Export textures", "Finish the active stroke and export maps"),
            ("BAKE", "Bake mesh maps", "Finish the active stroke and open mesh baking settings")]
CHOICES = [(key, name, desc) for key, name, _, desc in TOOLS] + COMMANDS
_NATIVE = {"PAINT": ("builtin.brush", "Paint Hard"),
           "ERASE": ("builtin.brush", "Erase Hard"),
           "SMEAR": ("builtin_brush.smear", "Smear"),
           "CLONE": ("builtin_brush.clone", "Clone"),
           "BLUR": ("builtin_brush.soften", "Blur"),
           "BUCKET": ("builtin_brush.fill", "Fill")}


def material(context):
    ob = context.active_object
    if ob and ob.type == "MESH" and ob.active_material and ob.active_material.spp_ready:
        return ob.active_material


def available(mat):
    return [key for key, label, flag, *_ in graph.CHANNEL_INFO
            if key in {"color", "rough", "metal", "normal", "height"} or graph.get_image(mat, flag)
            or any(not l.folder and getattr(l, "use_" + key) for l in mat.spp_layers)]


def display(context, mat, action):
    mat.spp_preview = False
    if action == "MATERIAL":
        mat.spp_display_channel = "LIT"
    elif action in {"MESH", "MESH_BACK"}:
        if not mat.spp_mesh_maps:
            raise ValueError("Load or bake mesh maps in Maps first")
        delta = 1 if action == "MESH" else -1
        if mat.spp_display_channel == "MESH":
            mat.spp_mesh_index = (mat.spp_mesh_index + delta) % len(mat.spp_mesh_maps)
        else:
            mat.spp_mesh_index = 0 if delta > 0 else len(mat.spp_mesh_maps) - 1
        mat.spp_display_channel = "MESH"
    else:
        choices = available(mat)
        delta = 1 if action == "CHANNEL" else -1
        current = mat.spp_display_channel
        i = choices.index(current) if current in choices else (-1 if delta > 0 else 0)
        mat.spp_display_channel = choices[(i + delta) % len(choices)]
    view = workspace.viewport(context)
    if view and view.spaces.active.shading.type not in {"MATERIAL", "RENDERED"}:
        view.spaces.active.shading.type = "MATERIAL"
    workspace.sync(context)


def draw_area(context):
    if context.area and context.area.type in {"VIEW_3D", "IMAGE_EDITOR"}:
        return context.area
    return workspace.viewport(context) or next((a for a in context.screen.areas if a.type == "IMAGE_EDITOR"), None)


def use_tool(context, action, restore=None):
    settings = context.tool_settings.image_paint
    area = draw_area(context)
    if not area:
        raise ValueError("Open a viewport or image editor")
    identifier, name = _NATIVE[action]
    with workspace.override(context, area):
        if bpy.ops.wm.tool_set_by_id.poll():
            bpy.ops.wm.tool_set_by_id(name=identifier)
        if restore and restore.get("spp_local_tip") and action == "PAINT":
            brush_assets.activate(context, restore)
        elif not settings.brush or settings.brush.name != name:
            path = "brushes/essentials_brushes-mesh_texture.blend/Brush/" + name
            if bpy.ops.brush.asset_activate(asset_library_type="ESSENTIALS",
                                           relative_asset_identifier=path) != {"FINISHED"}:
                raise ValueError("Choose a brush in Blender's asset shelf")
    if not settings.brush:
        raise ValueError("No active brush")
    unified.mask_brush(context.scene)


def restore_stencil(scene):
    data = scene.spp_paint
    if data.muted_brush and data.muted_texture and not data.muted_brush.mask_texture:
        data.muted_brush.mask_texture = data.muted_texture
    data.muted_texture = None
    data.muted_brush = None


def toggle_stencil(context):
    data = context.scene.spp_paint
    if data.muted_brush:
        restore_stencil(context.scene)
        return
    brush = context.tool_settings.image_paint.brush
    if (not brush or not brush.get("spp_local_tip") or not brush.mask_texture or
            brush.mask_texture_slot.mask_map_mode != "STENCIL"):
        raise ValueError("Choose a screen stencil in Assets first")
    data.muted_texture = brush.mask_texture
    data.muted_brush = brush
    brush.mask_texture = None


def end_eraser(context):
    from . import tip_stack
    state = context.scene.spp_paint
    if state.eraser and context.mode == "PAINT_TEXTURE":
        brush = context.tool_settings.image_paint.brush
        if brush and brush.blend == "ERASE_ALPHA":
            tip_stack.finish_erase(context,brush)
            try:
                use_tool(context, "PAINT", state.draw_brush)
            except (ValueError, RuntimeError):
                pass
    state.eraser = False


def ensure_canvas(context, mat):
    from . import ui
    if context.mode == "PAINT_TEXTURE" and context.tool_settings.image_paint.canvas and targets.session(context, mat):
        return
    if not graph.selected(mat):
        if bpy.ops.spp.add("EXEC_DEFAULT",True,kind="PAINT") != {"FINISHED"}:
            raise ValueError("Add a paint layer to begin")
    elif targets.current(mat)[0]:
        targets.select(context, mat, mat.spp_index, mat.spp_target, True)
    elif mat.spp_target=="EFFECT" and graph.selected(mat).mask:
        # Never draw into a material layer when a live mask effect is selected.
        if bpy.ops.spp.effect("EXEC_DEFAULT",True,action="PAINT") != {"FINISHED"}:
            raise ValueError("Add a mask paint step first")
    elif not graph.selected(mat).folder:
        # Keep a uniform fill editable. Create a separate paint layer above it.
        if bpy.ops.spp.add("EXEC_DEFAULT",True,kind="PAINT") != {"FINISHED"}:
            raise ValueError("Select a paintable layer or mask first")
    else:
        raise ValueError("Select a paintable layer or a mask")
    if context.mode != "PAINT_TEXTURE" or not context.tool_settings.image_paint.canvas:
        raise ValueError("Select a paintable layer on a UV mesh")


def brush_mode(context, mat, action):
    from . import deck, pattern_transform, region_tool, tip_stack, particle_tool
    particle_tool.stop(context)
    if deck.active(context) and pattern_transform.active(context):
        pattern_transform.stop(context)
    region_tool.stop(context)
    ensure_canvas(context, mat)
    settings = context.tool_settings.image_paint
    state = context.scene.spp_paint
    current = settings.brush
    gray = targets.current(mat)[2] or state.quick
    if current and current.image_brush_type == "DRAW" and current.blend != "ERASE_ALPHA":
        state.draw_brush = current
    layer = graph.selected(mat)
    alpha = (not state.quick and mat.spp_target=="EFFECT" and layer and layer.mask_index<len(layer.masks)
             and layer.masks[layer.mask_index].use_alpha)
    if current and tip_stack.ERASING in current:
        if action=="ERASE" and (not gray or alpha):
            return
        tip_stack.finish_erase(context,current)
    if action == "ERASE" and gray and not alpha:
        if not current or current.image_brush_type != "DRAW" or current.blend == "ERASE_ALPHA":
            use_tool(context, "PAINT", state.draw_brush)
        paint_history.stroke_color(context.scene, False)
    elif action=="ERASE" and deck.active(context) and tip_stack.for_eraser(context,state.draw_brush):
        pass
    elif action == "PAINT":
        if not current or current.image_brush_type != "DRAW" or current.blend == "ERASE_ALPHA":
            use_tool(context, action, state.draw_brush)
        if gray and state.eraser and not alpha:
            paint_history.stroke_color(context.scene, True)
    else:
        use_tool(context, action)
    state.eraser = action == "ERASE"


def mode(context):
    from . import region_tool, particle_tool
    if particle_tool.active(context):
        return "PARTICLES"
    if region_tool.active(context):
        return "POLYGON"
    settings = context.tool_settings.image_paint
    if context.mode != "PAINT_TEXTURE" or not settings.brush or not settings.canvas:
        return ""
    brush = settings.brush
    if brush.image_brush_type == "DRAW":
        return "ERASE" if context.scene.spp_paint.eraser or brush.blend == "ERASE_ALPHA" else "PAINT"
    return {"SOFTEN": "BLUR", "FILL": "BUCKET"}.get(brush.image_brush_type, brush.image_brush_type)


def command(context, action):
    from . import ui
    mat = material(context)
    if not mat:
        raise ValueError("Choose a Painter texture set")
    if action in {"MATERIAL", "CHANNEL", "PREVIOUS", "MESH", "MESH_BACK"}:
        display(context, mat, action)
        return
    from . import deck, pattern_transform, region_tool, particle_tool
    if action=="INVERT" and particle_tool.active(context):
        particle_tool.invert(context)
        return
    if action in {"PROJECT","BAKE","EXPORT","STENCIL"}:
        particle_tool.stop(context)
    if (action in {"POLYGON","PROJECT","STENCIL"} and deck.active(context)
            and pattern_transform.active(context)):
        pattern_transform.stop(context)
    if action=="POLYGON" and deck.active(context):
        region_tool.toggle(context)
        return
    if action=="INVERT" and region_tool.active(context):
        s = region_tool.active(context)
        s.sync(context)
        opt = context.window_manager.spp_region
        if s.gray:
            opt.value = 1.-opt.value
        else:
            opt.reverse = not opt.reverse
            s.reverse = not s.reverse
        return
    if action in {"PROJECT","BAKE","EXPORT","STENCIL"}:
        region_tool.stop(context)
    if action in _NATIVE:
        brush_mode(context, mat, action)
        return
    if action in {"PROJECT", "POLYGON", "BAKE", "EXPORT"}:
        if action == "POLYGON" and not workspace.viewport(context):
            raise ValueError("Switch to the model or split view")
        if action == "BAKE":
            ui.end_paint(context)
        if action == "PROJECT":
            from . import deck
            if deck.active(context):
                from . import interaction
                interaction.state(context)["tab"] = "IMAGE"
                deck.refresh(context)
                if not mat.spp_stamp:
                    return
            if not mat.spp_stamp:
                from .studio import focus
                focus(context, "ASSETS")
                context.window_manager.spp_asset_type = "STAMPS"
                bpy.ops.spp.load_image("INVOKE_DEFAULT",True)
            elif context.area.type=="IMAGE_EDITOR" or not workspace.viewport(context):
                bpy.ops.spp.uv_stamp("INVOKE_DEFAULT", True)
            else:
                bpy.ops.spp.project("INVOKE_DEFAULT", True, mode="DECAL")
        elif action == "POLYGON":
            from .studio import focus
            focus(context, "MASK")
            bpy.ops.spp.pick_mask("INVOKE_DEFAULT", True, action="ADD")
        elif action == "BAKE":
            bpy.ops.spp.bake_mesh("INVOKE_DEFAULT")
        else:
            bpy.ops.spp.output("INVOKE_DEFAULT")
        return
    settings = context.tool_settings.image_paint
    brush = settings.brush
    if action == "MIRROR":
        # Blender's 3D Texture Paint reads mesh flags. The paint settings
        # flag alone only reaches the add-on's polygon and particle tools.
        mesh = context.active_object.data
        if not mesh.is_editable:
            raise ValueError("Make the mesh editable before changing symmetry")
        mesh.use_mirror_x = not mesh.use_mirror_x
        settings.use_symmetry_x = mesh.use_mirror_x
        if s:=region_tool.active(context):
            s.clear()
            deck.refresh(context)
    elif context.mode != "PAINT_TEXTURE" or not brush:
        raise ValueError("Select a paint target first")
    elif action == "INVERT":
        if mat.spp_target=="EFFECT" and brush.blend=="ERASE_ALPHA":
            brush_mode(context,mat,"PAINT")
            brush = settings.brush
        owner = unified.owner(settings,"color")
        if targets.current(mat)[2] or context.scene.spp_paint.quick:
            gray = 1.0 - sum(owner.color) / 3
            owner.secondary_color = tuple(owner.color)
            owner.color = (gray,) * 3
            context.scene.spp_paint.eraser = False
        else:
            owner.color, owner.secondary_color = tuple(owner.secondary_color), tuple(owner.color)
    elif action == "LAZY":
        brush.use_smooth_stroke = not brush.use_smooth_stroke
    elif action in {"LARGER", "SMALLER"}:
        owner = unified.owner(settings,"size")
        step = max(1, round(owner.size * .1))
        owner.size = max(1, owner.size + (step if action == "LARGER" else -step))
    elif action == "STENCIL":
        toggle_stencil(context)


class SPP_OT_tool(bpy.types.Operator):
    bl_idname = "spp.tool"
    bl_label = "Painter Tool"
    action: EnumProperty(items=CHOICES, options={"SKIP_SAVE"})

    @classmethod
    def description(cls, context, props):
        return next(desc for k, label, desc in CHOICES if k == props.action)

    @classmethod
    def poll(cls, context):
        return bool(material(context) and context.mode in {"OBJECT", "PAINT_TEXTURE"})

    def execute(self, context):
        try:
            command(context, self.action)
        except (ValueError, RuntimeError) as exc:
            self.report({"WARNING"}, str(exc)[:180])
            return {"CANCELLED"}
        return {"FINISHED"}


class SPP_OT_brush_popup(bpy.types.Operator):
    bl_idname = "spp.brush_popup"
    bl_label = "Brush Properties"
    bl_options = {"INTERNAL"}

    def invoke(self, context, event):
        return context.window_manager.invoke_popup(self, width=310)

    def draw(self, context):
        from .studio import brush_controls
        mat = material(context)
        if mat:
            toolbar(self.layout, context)
            brush_controls(self.layout, context, mat)
            self.layout.prop(mat, "spp_pick_mode", text="Polygon fill")
            self.layout.prop(mat, "spp_stamp", text="Stencil")

    def execute(self, context):
        return {"FINISHED"}


def toolbar(layout, context):
    row = layout.row(align=True)
    row.scale_x = 1.75
    row.scale_y = 1.18
    active = mode(context)
    for key, _, icon, _ in TOOLS:
        row.operator("spp.tool", text="", icon=icon, depress=key == active).action = key
