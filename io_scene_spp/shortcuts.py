"""Optional Painter bindings. Inactive outside the add-on's studio workspace."""
import bpy
from bpy.props import EnumProperty

from . import sets, tools, workspace, gestures

# (event, command, modifier string). No changes to the user's default key configuration.
KEYS = [
    ("ONE", "PAINT", ""), ("TWO", "ERASE", ""), ("THREE", "PROJECT", ""),
    ("FOUR", "POLYGON", ""), ("FIVE", "SMEAR", ""), ("SIX", "CLONE", ""),
    ("L", "MIRROR", ""), ("L", "MIRROR_OPTIONS", "SHIFT"), ("D", "LAZY", ""), ("X", "INVERT", ""),
    ("P", "SAMPLE", ""), ("P", "SAMPLE_ALL", "SHIFT"),
    ("C", "CHANNEL", ""), ("C", "PREVIOUS", "SHIFT"), ("M", "MATERIAL", ""),
    ("B", "MESH", ""), ("B", "MESH_BACK", "SHIFT"), ("N", "STENCIL", ""),
    ("LEFT_BRACKET", "SMALLER", ""), ("RIGHT_BRACKET", "LARGER", ""),
    ("F1", "SPLIT", ""), ("F2", "MODEL", ""), ("F3", "IMAGE", ""), ("F4", "SWAP", ""),
    ("F5", "PERSP", ""), ("F6", "ORTHO", ""), ("F", "FRAME", ""),
    ("U", "QUICK", ""), ("Y", "CLEAR_QUICK", ""), ("I", "INVERT_QUICK", ""),
    ("B", "BAKE", "CTRL SHIFT"), ("E", "EXPORT", "CTRL SHIFT"),
    ("Q", "SOLO", "ALT"), ("RIGHTMOUSE", "PICK_SET", "CTRL ALT"),
    ("LEFTMOUSE", "ORBIT", "ALT"), ("MIDDLEMOUSE", "PAN", "ALT"),
    ("LEFTMOUSE", "PAN", "CTRL ALT"), ("RIGHTMOUSE", "ZOOM", "ALT"),
    ("RIGHTMOUSE", "SIZE", "CTRL"), ("LEFTMOUSE", "FLOW", "CTRL"),
    ("LEFTMOUSE", "POINT", ""), ("LEFTMOUSE", "LINE", "SHIFT"), ("LEFTMOUSE", "SNAP", "CTRL SHIFT"),
    ("RIGHTMOUSE", "PROPERTIES", ""), ("RIGHTMOUSE", "LIGHT", "SHIFT"),
    ("S", "POSITION_STENCIL", ""), ("S", "POSITION_STENCIL", "SHIFT"),
    ("LEFTMOUSE", "ROTATE_STENCIL", "S"), ("MIDDLEMOUSE", "MOVE_STENCIL", "S"),
    ("RIGHTMOUSE", "SIZE_STENCIL", "S"),
]
VIEW = {"PERSP", "ORTHO", "PAN", "ZOOM", "ORBIT", "LIGHT", "PICK_SET"}
_NAV = {"PAN": "move", "ZOOM": "zoom", "ORBIT": "rotate"}
_STENCIL = {"MOVE_STENCIL": "TRANSLATION", "SIZE_STENCIL": "SCALE", "ROTATE_STENCIL": "ROTATION"}
_keymaps = []


def get_keys(manager):
    """Store the preference on this workspace so the saved layout travels with a blend."""
    from . import deck
    ws = getattr(bpy.context,"workspace",None)
    if ws and ws.get(workspace.MARK):
        return bool(ws.get("_spp_keys",ws.get(deck.MARK,False)))
    return bool(manager.get("_spp_keys",False))


def set_keys(manager,enabled):
    ws = getattr(bpy.context,"workspace",None)
    if ws and ws.get(workspace.MARK) and not ws.library:
        ws["_spp_keys"] = enabled
    else:
        manager["_spp_keys"] = enabled


def enabled(context):
    return bool(getattr(context.window_manager, "spp_keys", False) and workspace.dedicated(context)
                and context.mode in {"OBJECT", "PAINT_TEXTURE"} and context.area and context.region
                and context.area.type in {"IMAGE_EDITOR", "VIEW_3D"} and context.region.type == "WINDOW")


def dispatch(context, action, event):
    from . import region_tool, particle_tool
    if particle_tool.active(context):
        if action in {"POINT","LINE","SNAP","POSITION_STENCIL"}:
            return {"PASS_THROUGH"}
        if action=="PROPERTIES":
            bpy.ops.spp.physics_settings("INVOKE_DEFAULT")
            return {"FINISHED"}
    if action=="MIRROR_OPTIONS":
        from . import mirror_guide
        if not event.is_repeat:
            mirror_guide.toggle(context)
        return {"FINISHED"}
    if action=="POSITION_STENCIL":
        if not bpy.ops.spp.move_stencil.poll():
            return {"PASS_THROUGH"}
        if not event.is_repeat:
            bpy.ops.spp.move_stencil("INVOKE_DEFAULT",hold=True)
        return {"FINISHED"}
    if action in {"POINT","LINE","SNAP","PROPERTIES"} and region_tool.active(context):
        return {"PASS_THROUGH"}
    if action in {key for key, *_ in workspace.VIEWS}:
        bpy.ops.spp.workspace(view=action)
        return {"FINISHED"}
    if action in VIEW and context.area.type != "VIEW_3D":
        return {"PASS_THROUGH"}
    if action in {"PERSP", "ORTHO"}:
        context.space_data.region_3d.view_perspective = action
    elif action == "FRAME":
        workspace.focus(context, True)
    elif action in _NAV:
        getattr(bpy.ops.view3d, _NAV[action])("INVOKE_DEFAULT")
    elif action == "LIGHT":
        bpy.ops.spp.rotate_light("INVOKE_DEFAULT")
    elif action == "PICK_SET":
        sets.pick_at(context, (event.mouse_region_x, event.mouse_region_y))
    elif not tools.material(context):
        return {"PASS_THROUGH"}
    elif action in {"QUICK", "CLEAR_QUICK", "INVERT_QUICK"}:
        bpy.ops.spp.quick_mask("EXEC_DEFAULT",True,action={"QUICK": "EDIT", "CLEAR_QUICK": "CLEAR", "INVERT_QUICK": "INVERT"}[action])
    elif action in {"SAMPLE","SAMPLE_ALL"}:
        if not bpy.ops.spp.pick_color.poll():
            return {"PASS_THROUGH"}
        if not event.is_repeat:
            bpy.ops.spp.pick_color("INVOKE_DEFAULT",True,all_channels=action=="SAMPLE_ALL")
    elif action in {"SIZE", "FLOW", "POINT", "LINE", "SNAP"}:
        if context.mode != "PAINT_TEXTURE" or not context.tool_settings.image_paint.canvas:
            return {"PASS_THROUGH"}
        xy = (event.mouse_region_x, event.mouse_region_y)
        if action == "POINT":
            gestures.record(context, xy)
            return {"PASS_THROUGH"}
        if action in {"LINE", "SNAP"}:
            gestures.line_click(context, xy, action == "SNAP")
        else:
            bpy.ops.spp.brush_drag("INVOKE_DEFAULT", mode=action)
    elif action == "SOLO":
        bpy.ops.spp.texture_set(action="SOLO")
    elif action == "PROPERTIES":
        if context.mode != "PAINT_TEXTURE":
            return {"PASS_THROUGH"}
        from . import brush_panel
        if not brush_panel.toggle(context):
            bpy.ops.spp.brush_popup("INVOKE_DEFAULT")
    elif action in _STENCIL:
        brush = context.tool_settings.image_paint.brush
        if (context.mode != "PAINT_TEXTURE" or not brush or not brush.mask_texture
                or brush.mask_texture_slot.mask_map_mode != "STENCIL"):
            return {"PASS_THROUGH"}
        bpy.ops.brush.stencil_control("INVOKE_DEFAULT", mode=_STENCIL[action], texmode="SECONDARY")
    else:
        tools.command(context, action)
    return {"FINISHED"}


class SPP_OT_shortcut(bpy.types.Operator):
    bl_idname = "spp.shortcut"
    bl_label = "Painter Shortcut"
    # See N release even if the subsequent native brush is still dragging.
    bl_options = {"INTERNAL","MODAL_PRIORITY"}
    action: EnumProperty(items=[(name, name.replace("_", " ").title(), "")
                                for name in sorted({name for _, name, _ in KEYS})], options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        return enabled(context)

    def invoke(self, context, event):
        try:
            if event.type in {"LEFTMOUSE","MIDDLEMOUSE","RIGHTMOUSE"}:
                from .interaction import over
                if over(context,event):
                    return {"PASS_THROUGH"}
            if self.action=="STENCIL":
                from . import deck, tip_stack
                brush = tip_stack.active(context)
                if brush and deck.active(context):
                    if event.is_repeat or context.scene.spp_paint.muted_brush:
                        return {"FINISHED"}
                    self.scene = context.scene
                    self.brush = brush
                    tools.toggle_stencil(context)
                    context.window_manager.modal_handler_add(self)
                    deck.refresh(context)
                    return {"RUNNING_MODAL"}
            return dispatch(context, self.action, event)
        except (ValueError, RuntimeError) as exc:
            self.report({"WARNING"}, str(exc)[:150])
            return {"CANCELLED"}

    def cancel(self,context):
        from . import deck, tip_stack
        try:
            b = self.scene.spp_paint.muted_brush
            if b and tip_stack.painter(b)==tip_stack.painter(self.brush):
                tools.restore_stencil(self.scene)
            deck.refresh(context)
        except (ReferenceError,AttributeError):
            pass

    def modal(self,context,event):
        if event.type in {"WINDOW_DEACTIVATE","ESC"} or not enabled(context):
            self.cancel(context)
            return {"CANCELLED","PASS_THROUGH"}
        if event.type=="N":
            if event.value=="RELEASE":
                self.cancel(context)
                return {"FINISHED"}
            return {"RUNNING_MODAL"}
        return {"PASS_THROUGH"}


class SPP_OT_rotate_light(bpy.types.Operator):
    bl_idname = "spp.rotate_light"
    bl_label = "Rotate Studio Light"
    bl_options = {"INTERNAL", "BLOCKING"}

    def invoke(self, context, event):
        self.space = context.space_data
        if self.space.type != "VIEW_3D" or self.space.shading.type != "MATERIAL":
            return {"CANCELLED"}
        self.x = event.mouse_x
        self.initial = self.space.shading.studiolight_rotate_z
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def modal(self, context, event):
        if event.type == "ESC":
            self.space.shading.studiolight_rotate_z = self.initial
            return {"CANCELLED"}
        if event.type == "RIGHTMOUSE" and event.value == "RELEASE":
            return {"FINISHED"}
        if event.type == "MOUSEMOVE":
            import math
            angle = self.initial + (event.mouse_x - self.x) * .012
            self.space.shading.studiolight_rotate_z = (angle + math.pi) % math.tau - math.pi
        return {"RUNNING_MODAL"}


STACK_KEYS = [("UP_ARROW", "UP", "ALT"), ("DOWN_ARROW", "DOWN", "ALT"),
              ("C", "COPY", "CTRL"), ("X", "CUT", "CTRL"), ("V", "PASTE", "CTRL"),
              ("D", "DUPLICATE", "CTRL"), ("G", "GROUP", "CTRL"), ("DEL", "DELETE", ""),
              ("C", "COPY_CONTENT", "CTRL SHIFT"), ("V", "PASTE_CONTENT", "CTRL SHIFT")]


class SPP_OT_layer_key(bpy.types.Operator):
    bl_idname = "spp.layer_key"
    bl_label = "Painter Layer Shortcut"
    bl_options = {"INTERNAL"}
    action: EnumProperty(items=[(name, name.replace("_", " ").title(), "") for _, name, _ in STACK_KEYS],
                         options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        return bool(getattr(context.window_manager, "spp_keys", False) and workspace.dedicated(context)
                    and context.mode in {"OBJECT", "PAINT_TEXTURE"} and context.area
                    and ((context.area.type == "PROPERTIES" and context.space_data.context == "SCENE")
                         or (context.area.type == "NODE_EDITOR" and context.space_data.tree_type == "SPP_PainterDock"))
                    and context.region and context.region.type == "WINDOW" and tools.material(context))

    def invoke(self, context, event):
        mat = tools.material(context)
        action = self.action
        if context.area.type=="NODE_EDITOR" and mat.spp_target in {"EFFECT","MASK"}:
            from . import graph, stack_tools, mask_stack
            layer = graph.selected(mat)
            effect = mat.spp_target=="EFFECT" and mask_stack.active(layer)
            if mat.spp_target=="EFFECT" and not effect:
                self.report({"WARNING"},"Choose an existing effect or layer")
                return {"CANCELLED"}
            if ((effect and action in {"UP","DOWN","COPY","CUT","DELETE","DUPLICATE","PASTE"})
                    or (action=="PASTE" and "EFFECT" in stack_tools._clipboard)):
                return bpy.ops.spp.effect("EXEC_DEFAULT",True,action=action)
        if action in {"UP","DOWN"}:
            return {"PASS_THROUGH"}
        if mat.spp_target in {"MASK", "EFFECT"} and action in {"COPY_CONTENT", "PASTE_CONTENT"}:
            action = action.replace("CONTENT", "MASK")
        return bpy.ops.spp.stack("INVOKE_DEFAULT", True, action=action)


def register():
    cfg = bpy.context.window_manager.keyconfigs.addon
    if not cfg or _keymaps:
        return
    for name, space in (("Property Editor", "PROPERTIES"), ("Node Editor", "NODE_EDITOR")):
        km = cfg.keymaps.new(name=name, space_type=space, region_type="WINDOW")
        for key, action, mod in STACK_KEYS:
            item = km.keymap_items.new("spp.layer_key", key, "PRESS", ctrl="CTRL" in mod,
                                      shift="SHIFT" in mod, alt="ALT" in mod, head=True)
            item.properties.action = action
            _keymaps.append((km, item))
    for name, space in (("3D View", "VIEW_3D"), ("Image", "IMAGE_EDITOR"),
                        ("Image Paint", "EMPTY"), ("Object Mode", "EMPTY"), ("Window", "EMPTY")):
        km = cfg.keymaps.new(name=name, space_type=space, region_type="WINDOW")
        for key, action, mod in KEYS:
            # Application-wide bindings are only needed for Blender's global function keys.
            if (name == "Window") != (key in {"F1", "F2", "F3", "F4", "F5", "F6"}):
                continue
            if space == "IMAGE_EDITOR" and action in VIEW:
                continue
            item = km.keymap_items.new("spp.shortcut", key, "PRESS", ctrl="CTRL" in mod, shift="SHIFT" in mod,
                                       alt="ALT" in mod, key_modifier="S" if mod == "S" else "NONE", head=True)
            item.properties.action = action
            _keymaps.append((km, item))


def unregister():
    gestures.clear()
    for km, item in _keymaps:
        try:
            km.keymap_items.remove(item)
        except (ReferenceError, RuntimeError):
            pass
    _keymaps.clear()
