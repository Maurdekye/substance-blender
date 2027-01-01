"""Hosts for Painter controls. No nodes or datablocks are used as widget storage."""
import bpy

from . import workspace


MARK = "_spp_studio_ui"
DOCK = "SPP_PainterDock"
SHELF = "SPP_PainterShelf"


def active(context):
    return workspace.dedicated(context) and bool(context.workspace.get(MARK))


class SPP_PainterDock(bpy.types.NodeTree):
    bl_idname = DOCK
    bl_label = "Painter layers"
    bl_icon = "BRUSH_DATA"

    @classmethod
    def poll(cls, context):
        return active(context)

    @classmethod
    def get_from_context(cls, context):
        return None, None, None


class SPP_PainterShelf(bpy.types.NodeTree):
    bl_idname = SHELF
    bl_label = "Painter assets"
    bl_icon = "MATERIAL"

    @classmethod
    def poll(cls, context):
        return active(context)

    @classmethod
    def get_from_context(cls, context):
        return None, None, None


def kind(area):
    if not area:
        return ""
    if area.type in {"VIEW_3D", "IMAGE_EDITOR"}:
        return area.type
    if area.type == "NODE_EDITOR":
        space = area.spaces.active
        if space.type == "NODE_EDITOR" and space.tree_type in {DOCK, SHELF}:
            return space.tree_type
    return ""


def host(area, role):
    area.type = "NODE_EDITOR"
    space = area.spaces.active
    space.tree_type = role
    space.pin = True
    hide(area)


def hide(area):
    space = area.spaces.active
    for prop in ("show_region_ui", "show_region_toolbar", "show_region_tool_header",
                 "show_region_header", "show_gizmo", "show_region_hud"):
        if hasattr(space, prop) and not space.is_property_readonly(prop):
            setattr(space, prop, False)


PARKED = "_spp_parked_views"


def studio_screens():
    for ws in bpy.data.workspaces:
        if not ws.library and ws.get(workspace.MARK) and ws.get(MARK):
            for screen in ws.screens:
                if screen.is_editable:
                    yield screen


def park():
    """Leave Blender with valid, accessible editors when the add-on is disabled."""
    if bpy.app.background:
        return
    for screen in studio_screens():
        roles = []
        for area in screen.areas:
            role = kind(area)
            space = area.spaces.active
            if role in {DOCK,SHELF}:
                space.tree_type = "ShaderNodeTree"
                space.pin = False
                space.show_region_header = True
            elif role in {"VIEW_3D","IMAGE_EDITOR"} and not space.show_region_header:
                space.show_region_header = True
            else:
                role = ""
            roles.append(role)
        if any(role in {DOCK,SHELF} for role in roles):
            screen[PARKED] = "|".join(roles)


@bpy.app.handlers.persistent
def resume(*_):
    """Restore the dedicated dock only if the user left its editors in place."""
    if bpy.app.background:
        return
    for screen in studio_screens():
        saved = screen.get(PARKED)
        if not isinstance(saved,str):
            continue
        roles = saved.split("|")
        del screen[PARKED]
        if len(roles)!=len(screen.areas) or DOCK not in roles or SHELF not in roles:
            continue
        pairs = list(zip(screen.areas,roles))
        if any((area.type!="NODE_EDITOR" or area.spaces.active.tree_type!="ShaderNodeTree")
               if role in {DOCK,SHELF} else role and role!=area.type for area,role in pairs):
            continue
        for area,role in pairs:
            if role in {DOCK,SHELF}:
                host(area,role)
            elif role in {"VIEW_3D","IMAGE_EDITOR"}:
                area.spaces.active.show_region_header = False
            area.tag_redraw()


def clean_canvas(context, area):
    space = area.spaces.active
    if getattr(space, "show_region_asset_shelf", False):
        with workspace.override(context, area):
            if bpy.ops.screen.region_toggle.poll():
                bpy.ops.screen.region_toggle(region_type="ASSET_SHELF")


_later = {}


def cancel():
    for fn in _later.values():
        if bpy.app.timers.is_registered(fn):
            bpy.app.timers.unregister(fn)
    _later.clear()


def entered_paint(context):
    """Blender reopens the native shelf after entering Texture Paint."""
    if bpy.app.background or not context.window or not active(context):
        return
    wid = context.window.as_pointer()
    screen_id = context.screen.session_uid
    if wid in _later:
        return

    def settle():
        _later.pop(wid, None)
        ctx = bpy.context
        win = next((w for w in ctx.window_manager.windows if w.as_pointer() == wid), None)
        if win and win.screen.session_uid == screen_id:
            with ctx.temp_override(window=win):
                if active(ctx) and ctx.mode == "PAINT_TEXTURE":
                    for area in ctx.screen.areas:
                        if area.type in {"VIEW_3D", "IMAGE_EDITOR"}:
                            clean_canvas(ctx, area)

    _later[wid] = settle
    bpy.app.timers.register(settle, first_interval=.08)


def layout(context, dock):
    screen = context.screen
    host(dock, DOCK)
    yield .06
    main = workspace.viewport(context)
    height = 170 * context.preferences.system.ui_scale
    ratio = min(.32, max(.08, height / max(1, main.height)))
    with workspace.override(context, main):
        if bpy.ops.screen.area_split(direction="HORIZONTAL", factor=ratio) != {"FINISHED"}:
            raise RuntimeError("Could not create the asset shelf")
    yield .06
    views = [a for a in screen.areas if a.type == "VIEW_3D"]
    if len(views) != 2:
        raise RuntimeError("Blender did not create the asset shelf")
    shelf, model = sorted(views, key=lambda a: a.y)
    host(shelf, SHELF)
    workspace.prepare_model(model)
    hide(model)
    yield .06
    clean_canvas(context, model)
    yield .08
    workspace.focus(context, True)


def standard(screen, editors):
    """Only change views with exactly the three expected edges and host types."""
    dock = [a for a in screen.areas if kind(a) == DOCK]
    shelf = [a for a in screen.areas if kind(a) == SHELF]
    if len(dock) != 1 or len(shelf) != 1 or len(screen.areas) != len(editors) + 2:
        return False
    d, s = dock[0], shelf[0]
    return (all(a.x < d.x and a.y > s.y for a in editors) and
            abs(s.x - editors[0].x) <= 6 and abs(s.x + s.width - d.x) <= 8 and
            max(a.height for a in editors) - min(a.height for a in editors) <= 6)


def refresh(context):
    if context.screen:
        for area in context.screen.areas:
            if kind(area):
                area.tag_redraw()


def isolate(context, area, enabled, report=None):
    """Use the duplicate viewport's local view. Do not hide scene objects globally."""
    obj = context.active_object
    if not obj or area.type != "VIEW_3D" or not active(context):
        return
    with workspace.override(context,area):
        space = area.spaces.active
        if bool(space.local_view) != enabled:
            if not bpy.ops.view3d.localview.poll():
                return
            bpy.ops.view3d.localview(frame_selected=False)
        if not enabled or not space.local_view:
            return
        for other in context.view_layer.objects:
            keep = other == obj
            if report and other.type == "MESH":
                keep |= any(s.material and s.material.spp_report == report for s in other.material_slots)
            if other.local_view_get(space) != keep:
                other.local_view_set(space,keep)
        workspace.frame_model(context,area)


def opened(context, mode, paint):
    if mode != "NONE" and active(context):
        area = workspace.viewport(context)
        if area:
            try:
                obj = context.active_object
                mat = obj.active_material if obj and obj.type == "MESH" else None
                report = mat.spp_report if mat and mode=="PARTS" else None
                isolate(context,area,True,report)
            except (ValueError,RuntimeError,ReferenceError) as exc:
                print("Painter local view:",exc)
    if paint:
        start(context)


def start(context, undo=True):
    """Prepare an empty transparent layer on first use of a blank set."""
    from . import studio, sets
    obj = context.active_object
    mat = studio.material(context)
    if not (mat and obj.data.uv_layers.active and not mat.spp_layers and
            obj.data.is_editable and mat.is_editable and
            (len(obj.material_slots) == 1 or obj.data.users == 1)):
        return
    if obj.active_material_index in obj.get("_spp_bad_uv", ()):
        return
    area = workspace.viewport(context) or next((a for a in context.screen.areas
                                               if a.type == "IMAGE_EDITOR"), None)
    if area and sets.visible(obj, obj.active_material_index):
        with workspace.override(context, area):
            if bpy.ops.spp.add.poll():
                bpy.ops.spp.add("EXEC_DEFAULT",undo,kind="PAINT")


def topbar(self, context):
    if not workspace.dedicated(context) and bpy.ops.spp.workspace.poll():
        self.layout.operator("spp.workspace", text="Painter", icon="BRUSH_DATA",
                             emboss=False).view = "OPEN"


CLASSES = (SPP_PainterDock, SPP_PainterShelf)
