"""A dedicated paint workspace. All area changes are confined to the duplicate."""
import bpy
from bpy.props import EnumProperty, BoolProperty

from . import graph

MARK = "_spp_paint_workspace"
VIEWS = [("SPLIT", "3D + 2D", "Show the model and editable UV canvas side by side"),
         ("MODEL", "3D", "Show the 3D viewport"),
         ("IMAGE", "2D", "Show the UV canvas"),
         ("SWAP", "Swap views", "Swap the two views, or switch to the other editor")]
_pending = {}
_views = {}


def dedicated(context):
    space = getattr(context, "workspace", None)
    return bool(space and space.get(MARK))


def canvas(context):
    """Only the active editable image enters 2D paint mode. Caches are read-only here."""
    ob = context.active_object
    mat = ob.active_material if ob and ob.type == "MESH" else None
    if not mat or not mat.spp_ready:
        return None, False
    from . import id_ui
    picker = id_ui.active(context)
    if picker and picker.mat==mat:
        return picker.image,False
    layer = graph.selected(mat)
    settings = context.tool_settings.image_paint
    if context.scene.spp_paint.quick and mat.spp_quick_mask:
        return mat.spp_quick_mask, True
    if context.mode == "PAINT_TEXTURE" and settings.mode == "IMAGE" and settings.canvas and layer:
        from .targets import belongs
        if belongs(layer, settings.canvas):
            return settings.canvas, True
    if layer:
        if mat.spp_preview or mat.spp_target == "MASK":
            if layer.mask:
                return layer.mask, False
        if mat.spp_target == "EFFECT" and layer.mask_index < len(layer.masks):
            return layer.masks[layer.mask_index].image or layer.mask, False
        key = mat.spp_layer_channel
        if mat.spp_target == "CHANNEL" and key != "color" and getattr(layer, "cover_" + key):
            return getattr(layer, "cover_" + key), False
        image = layer.paint if key == "color" else getattr(layer, "map_" + key)
        if image or layer.coverage:
            return image or layer.coverage, False
    if mat.spp_display_channel == "MESH" and mat.spp_mesh_index < len(mat.spp_mesh_maps):
        return mat.spp_mesh_maps[mat.spp_mesh_index].image, False
    key = mat.spp_display_channel if mat.spp_display_channel != "LIT" else mat.spp_layer_channel
    flag = next((flag for k, _, flag, *_ in graph.CHANNEL_INFO if k == key), 1)
    return graph.get_image(mat, flag) or graph.get_image(mat, 1), False


def new_image_view(context,previous):
    """Record a dedicated UV view just before replacing a generated texture."""
    if bpy.app.version < (5,3,0) or not dedicated(context) or not context.screen:
        return
    for area in context.screen.areas:
        if area.type!="IMAGE_EDITOR":
            continue
        space = area.spaces.active
        if space.use_image_pin or space.image!=previous:
            continue
        region = next((r for r in area.regions if r.type=="WINDOW"),None)
        if not region or not region.width or not region.height:
            continue
        view = region.view2d
        lo = view.region_to_view(0,0)
        hi = view.region_to_view(region.width,region.height)
        # Blender 5.3 centers the first texel half a pixel from the origin.
        offset = tuple(((a+b-1)*n-1)*.5 for a,b,n in zip(lo,hi,previous.size))
        return area,space.zoom[0],offset


def apply_new_view(context,view,image):
    """5.3 stores zoom and pan per image. Only seed the newly created ID."""
    if view is None:
        return
    area,zoom,offset = view
    space = area.spaces.active
    if space.type!="IMAGE_EDITOR" or space.image!=image or space.use_image_pin:
        return
    with override(context,area):
        if bpy.ops.image.view_zoom_ratio.poll() and bpy.ops.image.view_pan.poll():
            bpy.ops.image.view_zoom_ratio(ratio=zoom)
            bpy.ops.image.view_pan(offset=offset)


def sync(context):
    if not dedicated(context) or not context.screen:
        return
    from . import deck
    image, editable = canvas(context)
    for area in context.screen.areas:
        if deck.active(context) and deck.kind(area):
            area.tag_redraw()
        if area.type != "IMAGE_EDITOR":
            continue
        space = area.spaces.active
        if space.type != "IMAGE_EDITOR" or space.use_image_pin:
            continue
        mode = "PAINT" if editable else "VIEW"
        if space.mode != mode:
            space.mode = mode
        if space.image != image:
            space.image = image
        area.tag_redraw()


def viewport(context):
    if context.area and context.area.type == "VIEW_3D":
        return context.area
    return max((a for a in context.screen.areas if a.type == "VIEW_3D"),
               key=lambda a: a.width * a.height, default=None) if context.screen else None


def override(context, area):
    region = next((r for r in area.regions if r.type == "WINDOW"), None)
    return context.temp_override(area=area, region=region)


def prepare_model(area):
    space = area.spaces.active
    if space.type != "VIEW_3D":
        return
    space.show_region_ui = False
    space.show_region_toolbar = True
    space.shading.type = "MATERIAL"
    space.overlay.show_floor = False
    space.overlay.show_axis_x = False
    space.overlay.show_axis_y = False
    space.overlay.show_cursor = False
    space.overlay.show_relationship_lines = False
    space.overlay.show_extras = False
    space.overlay.show_text = False
    space.overlay.show_outline_selected = False
    # Face masking protects other sets, but Blender tints the unselected
    # polygons white. Keep the paint selection and show the real colors.
    space.overlay.show_overlays = False


def aspect(area):
    region = next((r for r in area.regions if r.type == "WINDOW"), area)
    return max(1, region.width, region.height) / max(1, min(region.width, region.height))


def remember(context):
    """Only copy plain values. Area and Space references die when editors are joined."""
    data = _views.setdefault(context.screen.session_uid, {})
    for area in context.screen.areas:
        space = area.spaces.active
        if area.type == "IMAGE_EDITOR":
            uv = space.uv_editor
            data["uv"] = (space.overlay.show_overlays, uv.show_uv, uv.uv_edge_opacity)
        elif area.type == "VIEW_3D":
            data["local"] = (frozenset(obj.session_uid for obj in context.view_layer.objects
                                       if obj.local_view_get(space)) if space.local_view else None)
            rv = space.region_3d
            if not rv or rv.view_perspective == "CAMERA":
                data.pop("view", None)
                continue
            ob = context.active_object
            data["view"] = (ob.session_uid if ob else None, tuple(rv.view_location),
                            tuple(rv.view_rotation), rv.view_distance / reference_distance(context, area),
                            rv.view_perspective, space.lens, space.overlay.show_overlays,
                            space.shading.studio_light, space.shading.studiolight_rotate_z,
                            space.shading.studiolight_intensity)
    return data


def restore_isolation(context, area, members):
    """Blender may discard the original local view when it joins two areas."""
    space = area.spaces.active
    if bool(space.local_view) != bool(members):
        with override(context, area):
            if bpy.ops.view3d.localview.poll():
                bpy.ops.view3d.localview(frame_selected=False)
    if not members or not space.local_view:
        return
    for obj in context.view_layer.objects:
        visible = obj.session_uid in members
        if obj.local_view_get(space) != visible:
            obj.local_view_set(space, visible)


def restore(context, area, data):
    if area.type == "IMAGE_EDITOR":
        space = area.spaces.active
        enabled, wire, opacity = data.get("uv", (True, True, .12))
        space.overlay.show_overlays = enabled
        space.uv_editor.show_uv = wire
        space.uv_editor.uv_edge_opacity = opacity
        return
    prepare_model(area)
    if "local" in data:
        restore_isolation(context, area, data["local"])
    saved = data.get("view")
    ob = context.active_object
    if not saved or saved[0] != (ob.session_uid if ob else None):
        frame_model(context, area)
        return
    _, location, rotation, distance, projection, lens, overlays, light, angle, power = saved
    space = area.spaces.active
    rv = space.region_3d
    space.lens = lens
    space.overlay.show_overlays = overlays
    if light:
        try:
            space.shading.studio_light = light
        except (TypeError, ValueError):
            pass
    space.shading.studiolight_rotate_z = angle
    space.shading.studiolight_intensity = power
    rv.view_perspective = projection
    rv.view_location = location
    rv.view_rotation = rotation
    rv.view_distance = distance * reference_distance(context, area)
    rv.update()


def framing(context, area):
    """Object fit in this exact view, including lens and orientation."""
    from mathutils import Vector
    obj = context.active_object
    rv = area.spaces.active.region_3d
    if not obj or obj.type != "MESH" or not rv:
        return
    points = [obj.matrix_world @ Vector(p) for p in obj.bound_box]
    center = sum(points, Vector()) / len(points)
    radius = max((p-center).length for p in points)
    if radius < 1e-7:
        return
    space = area.spaces.active
    # Blender's camera lens maps the larger window dimension to the film gate.
    region = next((r for r in area.regions if r.type == "WINDOW"), None)
    if not region:
        return
    width, height = max(region.width, 32), max(region.height, 32)
    w = max(width, height) / width
    h = max(width, height) / height
    view = rv.view_rotation.inverted()
    margins = [view @ (p - center) for p in points]
    lens = max(.1, space.lens / 36)
    distance = max(max(abs(p.x) * w, abs(p.y) * h) * lens * 1.18 +
                   (p.z if rv.view_perspective == "PERSP" else 0) for p in margins)
    return center, max(distance, radius * .5, .001)


def reference_distance(context, area):
    # Preserve how far the artist has zoomed in relative to a fit, even when
    # a wide garment moves from a landscape viewport to a portrait split.
    fit = framing(context, area)
    return fit[1] if fit else aspect(area)


def frame_model(context, area):
    """Fit the mesh even when Blender's View Selected follows the last stroke."""
    fit = framing(context, area)
    if fit:
        rv = area.spaces.active.region_3d
        rv.view_location, rv.view_distance = fit
        rv.update()


def focus(context, model=False):
    for area in context.screen.areas:
        if area.type == "IMAGE_EDITOR":
            # Blender can also frame its default tile for a solid-color fill.
            with override(context, area):
                if bpy.ops.image.view_all.poll():
                    bpy.ops.image.view_all(fit_view=True)
        if model and area.type == "VIEW_3D":
            with override(context, area):
                frame_model(context, area)


def initialize(context):
    # This generator is only scheduled with the identity of a newly duplicated screen.
    screen = context.screen
    for _ in range(len(screen.areas) - 1):
        keep = viewport(context) or max(screen.areas, key=lambda a: a.width * a.height)
        others = [a for a in screen.areas if a != keep]
        if not others:
            break
        old_count = len(screen.areas)
        small = min(others, key=lambda a: a.width * a.height)
        with override(context, small):
            if not bpy.ops.screen.area_close.poll() or bpy.ops.screen.area_close() != {"FINISHED"}:
                raise RuntimeError("Cannot simplify this layout. Start from the Layout workspace")
        yield .04
        if len(screen.areas) >= old_count:
            raise RuntimeError("Blender could not merge the duplicated editors")
    if len(screen.areas) != 1:
        raise RuntimeError("Use a window with one main 3D view")
    main = screen.areas[0]
    if main.type != "VIEW_3D":
        main.type = "VIEW_3D"
        yield .06
    from . import deck
    pixels = 354 if deck.active(context) else 350
    width = min(.45, max(.17, pixels * context.preferences.system.ui_scale / max(1, main.width)))
    with override(context, main):
        if bpy.ops.screen.area_split(direction="VERTICAL", factor=1 - width) != {"FINISHED"}:
            raise RuntimeError("Could not make room for the layer stack")
    yield .06
    if len(screen.areas) != 2:
        raise RuntimeError("Blender did not create the dock")
    dock = max(screen.areas, key=lambda a: a.x)
    if deck.active(context):
        yield from deck.layout(context, dock)
        return
    dock.type = "PROPERTIES"
    yield .06
    space = dock.spaces.active
    space.use_pin_id = False
    space.show_properties_scene = True
    space.context = "SCENE"
    for key in space.bl_rna.properties.keys():
        if key.startswith("show_properties_") and key != "show_properties_scene":
            setattr(space, key, False)
    space.show_region_header = False
    main = viewport(context)
    prepare_model(main)
    yield .08
    focus(context, True)


def layout(context, view):
    screen = context.screen
    editors = sorted([a for a in screen.areas if a.type in {"VIEW_3D", "IMAGE_EDITOR"}], key=lambda a: a.x)
    from . import deck
    basic = len(editors) in {1, 2} and len({a.type for a in editors}) == len(editors)
    if deck.active(context):
        valid = basic and deck.standard(screen, editors)
    else:
        props = [a for a in screen.areas if a.type == "PROPERTIES"]
        valid = (basic and len(props) == 1 and len(screen.areas) == len(editors) + 1 and
                 editors[-1].x < props[0].x and
                 max(a.height for a in screen.areas) - min(a.height for a in screen.areas) <= 6)
    if not valid:
        raise RuntimeError("This workspace was customized. Start a new Painter workspace for view shortcuts")
    saved = remember(context)
    if view == "SPLIT" and len(editors) == 1:
        with override(context, editors[0]):
            if bpy.ops.screen.area_split(direction="VERTICAL", factor=.52) != {"FINISHED"}:
                raise RuntimeError("Window too narrow for two views")
        yield .06
        editors = sorted([a for a in screen.areas if a.type in {"VIEW_3D", "IMAGE_EDITOR"}], key=lambda a: a.x)
        if len(editors) != 2:
            raise RuntimeError("Could not create the second editor")
        editors[0].type = "VIEW_3D"
        editors[1].type = "IMAGE_EDITOR"
    elif view in {"MODEL", "IMAGE"}:
        if len(editors) == 2:
            # Closing the leftmost area joins it with the next editor, never the dock.
            with override(context, editors[0]):
                if bpy.ops.screen.area_close() != {"FINISHED"}:
                    raise RuntimeError("Could not join both views")
            yield .06
        area = next(a for a in screen.areas if a.type in {"VIEW_3D", "IMAGE_EDITOR"})
        area.type = "VIEW_3D" if view == "MODEL" else "IMAGE_EDITOR"
    elif view == "SWAP":
        for area in editors:
            area.type = "IMAGE_EDITOR" if area.type == "VIEW_3D" else "VIEW_3D"
    yield .08
    for area in screen.areas:
        if area.type == "IMAGE_EDITOR":
            space = area.spaces.active
            space.show_region_ui = False
            space.show_region_toolbar = True
        if area.type in {"VIEW_3D", "IMAGE_EDITOR"}:
            restore(context, area, saved)
            if deck.active(context):
                deck.hide(area)
    sync(context)
    yield .08
    if deck.active(context):
        for area in screen.areas:
            if area.type in {"VIEW_3D", "IMAGE_EDITOR"}:
                deck.clean_canvas(context, area)
        yield .05
    focus(context)


def schedule(window, target, view, fresh=False, paint=False, solo="NONE"):
    """Run layout steps only while this exact workspace and screen are still active."""
    from . import deck
    identity = window.as_pointer()
    if identity in _pending:
        raise RuntimeError("Finish the current layout change first")
    workspace_uid = target.session_uid
    state = {"attempt": 0}
    def step():
        ctx = bpy.context
        win = next((w for w in ctx.window_manager.windows if w.as_pointer() == identity), None)
        if not win:
            return
        if win.workspace.session_uid != workspace_uid or not win.workspace.get(MARK):
            if "generator" not in state and state["attempt"] < 12:
                state["attempt"] += 1
                return .05
            return
        with ctx.temp_override(window=win):
            try:
                if view == "RETURN":
                    sync(ctx)
                    focus(ctx, True)
                    deck.opened(ctx,solo,paint)
                    return
                if "generator" not in state:
                    state["screen"] = win.screen.session_uid
                    state["generator"] = initialize(ctx) if fresh else layout(ctx, view)
                if win.screen.session_uid != state["screen"]:
                    return
                return next(state["generator"])
            except StopIteration:
                deck.opened(ctx,solo,paint)
                if "_spp_layout_error" in win.workspace:
                    del win.workspace["_spp_layout_error"]
            except Exception as exc:
                win.workspace["_spp_layout_error"] = str(exc)[:200]
                print("Painter workspace:", exc)
    def run():
        try:
            delay = step()
        except (RuntimeError, ReferenceError) as exc:
            print("Painter workspace stopped:", exc)
            delay = None
        if delay is None:
            _pending.pop(identity, None)
        return delay
    _pending[identity] = run
    bpy.app.timers.register(run, first_interval=.05)


def after_import(context, obj, paint=False, solo="NONE"):
    """Wait until Blender has dismissed the file browser before changing layouts."""
    window = context.window
    if not window:
        return
    if window.parent:
        window = window.parent
    identity = window.as_pointer()
    uid = obj.session_uid
    if identity in _pending:
        return
    def activate():
        _pending.pop(identity, None)
        ctx = bpy.context
        win = next((w for w in ctx.window_manager.windows if w.as_pointer() == identity), None)
        if not win or win.screen.is_temporary:
            return
        with ctx.temp_override(window=win):
            if not ctx.active_object or ctx.active_object.session_uid != uid:
                return
            if dedicated(ctx):
                sync(ctx)
                focus(ctx, True)
                from . import deck
                deck.opened(ctx,solo,paint)
            elif bpy.ops.spp.workspace.poll():
                bpy.ops.spp.workspace(view="OPEN", paint=paint, solo=solo)
    _pending[identity] = activate
    bpy.app.timers.register(activate, first_interval=.08)


@bpy.app.handlers.persistent
def reset(_=None):
    from . import gestures
    gestures.clear()
    cancel()


def cancel():
    from . import deck
    deck.cancel()
    _views.clear()
    for run in tuple(_pending.values()):
        if bpy.app.timers.is_registered(run):
            bpy.app.timers.unregister(run)
    _pending.clear()


class SPP_OT_workspace(bpy.types.Operator):
    bl_idname = "spp.workspace"
    bl_label = "Painter Workspace"
    bl_description = "Open a dedicated Painter layout. The original workspace stays intact"
    view: EnumProperty(items=[("OPEN", "Open Painter", "Open or switch to the Painter workspace"),
                              ("NEW", "New Painter workspace", "Create a new layout from a copy"),
                              ("CLASSIC", "Classic controls", "Use a separate workspace with native panels"),
                              *VIEWS], options={"SKIP_SAVE"})
    paint: BoolProperty(options={"HIDDEN", "SKIP_SAVE"})
    solo: EnumProperty(items=[(k,k,"") for k in ("NONE","NEW","PARTS")],options={"HIDDEN","SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        return bool(context.window and context.screen and not context.screen.is_temporary
                    and not bpy.app.background and context.mode in {"OBJECT", "PAINT_TEXTURE"})

    def execute(self, context):
        win = context.window
        try:
            if win.as_pointer() in _pending:
                raise ValueError("Finish the current layout change first")
            if self.view in {"OPEN", "NEW", "CLASSIC"}:
                from . import deck
                modern = self.view != "CLASSIC"
                known = next((w for w in bpy.data.workspaces if w.get(MARK) and not w.library
                              and bool(w.get(deck.MARK)) == modern), None)
                if self.view != "NEW" and known:
                    win.workspace = known
                    schedule(win, known, "RETURN", paint=self.paint, solo=self.solo)
                    return {"FINISHED"}
                old = {w.session_uid for w in bpy.data.workspaces}
                screens = {s.session_uid for s in bpy.data.screens}
                if bpy.ops.workspace.duplicate() != {"FINISHED"}:
                    raise ValueError("Could not duplicate the workspace")
                new = [w for w in bpy.data.workspaces if w.session_uid not in old]
                if len(new) != 1 or any(s.session_uid in screens for s in new[0].screens):
                    raise ValueError("Blender did not give the copy an independent screen")
                new[0].name = "Painter" if modern else "Painter Classic"
                new[0][MARK] = True
                new[0][deck.MARK] = modern
                new[0]["_spp_keys"] = modern
                schedule(win, new[0], self.view, True, paint=self.paint, solo=self.solo)
            else:
                if not dedicated(context):
                    raise ValueError("Open the Painter workspace first")
                schedule(win, win.workspace, self.view)
            return {"FINISHED"}
        except (ValueError, RuntimeError) as exc:
            self.report({"WARNING"}, str(exc))
            return {"CANCELLED"}


def draw_views(layout, context):
    if dedicated(context):
        row = layout.row(align=True)
        two = any(a.type == "IMAGE_EDITOR" for a in context.screen.areas)
        three = bool(viewport(context))
        for key, label, icon, state in (("MODEL", "3D", "VIEW3D", three and not two),
                                         ("SPLIT", "3D + 2D", "WINDOW", two and three),
                                         ("IMAGE", "2D", "IMAGE", two and not three),
                                         ("SWAP", "", "ARROW_LEFTRIGHT", False)):
            row.operator("spp.workspace", text=label, icon=icon, depress=state).view = key
    else:
        layout.operator("spp.workspace", text="Open Painter workspace", icon="WORKSPACE")
