"""Viewport gestures using native Blender brush assets and paint operators."""
import math
import bpy

from . import unified
from bpy.props import EnumProperty

from . import brush_assets


def owned(context, brush):
    """Localize a falloff edit without modifying Blender's stock asset."""
    if brush.get("spp_local_tip") and not brush.library:
        return brush
    copy = brush.copy()
    try:
        copy.name = "Painter • " + brush.name
        copy["spp_local_tip"] = True
        copy["_spp_working_tip"] = True
        if not copy.asset_data:
            copy.asset_mark()
        brush_assets.activate(context, copy)
        return copy
    except Exception:
        bpy.data.brushes.remove(copy)
        raise


def curve_state(brush):
    curve = brush.curve_distance_falloff
    curve.initialize()
    return brush.curve_distance_falloff_preset, [(tuple(p.location), p.handle_type) for p in curve.curves[0].points]


def set_curve(brush, preset, state):
    curve = brush.curve_distance_falloff
    points = curve.curves[0].points
    while len(points) > 2:
        points.remove(points[1])
    for p, (xy, kind) in zip((points[0], points[-1]), (state[0], state[-1])):
        p.location = xy
        p.handle_type = kind
    for xy, kind in state[1:-1]:
        points.new(*xy).handle_type = kind
    curve.update()
    brush.curve_distance_falloff_preset = preset


def hardness(brush, value):
    value = min(.998, max(.001, value))
    set_curve(brush, "CUSTOM", [((0., 1.), "VECTOR"), ((value, 1.), "VECTOR"), ((1., 0.), "VECTOR")])
    brush["spp_hardness"] = value


def size_parent(settings):
    return unified.owner(settings,"size")


def strength_parent(settings):
    return unified.owner(settings,"strength")


def flow(settings):
    value = strength_parent(settings).strength
    return value*value if settings.brush and "_spp_erase_pair" in settings.brush else value


def set_flow(settings,value):
    parent = strength_parent(settings)
    parent.strength = math.sqrt(value) if "_spp_erase_pair" in settings.brush else value


def angle_slot(brush):
    if brush.mask_texture and brush.mask_texture_slot.mask_map_mode != "STENCIL":
        return brush.mask_texture_slot
    return brush.texture_slot


class SPP_OT_brush_drag(bpy.types.Operator):
    bl_idname = "spp.brush_drag"
    bl_label = "Adjust Painter Brush"
    bl_options = {"BLOCKING", "INTERNAL"}
    mode: EnumProperty(items=[("SIZE", "Size and hardness", "Horizontal size, vertical hardness"),
                              ("FLOW", "Flow and angle", "Horizontal strength, vertical brush angle")])

    @classmethod
    def poll(cls, context):
        return bool(context.mode == "PAINT_TEXTURE" and context.tool_settings.image_paint.brush)

    def invoke(self, context, event):
        self.area = context.area
        self.origin = (event.mouse_x, event.mouse_y)
        settings = context.tool_settings.image_paint
        self.original = settings.brush
        self.brush = self.original
        self.size = size_parent(settings).size
        self.flow = flow(settings)
        self.angle = angle_slot(self.brush).angle
        self.falloff = curve_state(self.brush)
        points = self.falloff[1]
        self.hard = float(self.brush.get("spp_hardness", max((p[0][0] for p in points if p[0][1] >= .99), default=0)))
        self.changed_curve = False
        self.button = "RIGHTMOUSE" if self.mode == "SIZE" else "LEFTMOUSE"
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def cancel(self, context):
        self.area.header_text_set(None)
        settings = context.tool_settings.image_paint
        if self.brush == settings.brush:
            size_parent(settings).size = self.size
            set_flow(settings,self.flow)
            angle_slot(self.brush).angle = self.angle
            if self.changed_curve:
                set_curve(self.brush, *self.falloff)
                self.brush["spp_hardness"] = self.hard
            if self.original != self.brush and context.scene.spp_prior_brush:
                bpy.ops.spp.brush_tip(mode="RESTORE")

    def modal(self, context, event):
        settings = context.tool_settings.image_paint
        if event.type == "ESC" or settings.brush != self.brush or context.mode != "PAINT_TEXTURE":
            self.cancel(context)
            return {"CANCELLED"}
        if event.type == self.button and event.value == "RELEASE":
            self.area.header_text_set(None)
            return {"FINISHED"}
        if event.type != "MOUSEMOVE":
            return {"RUNNING_MODAL"}
        dx = event.mouse_x - self.origin[0]
        dy = event.mouse_y - self.origin[1]
        try:
            if self.mode == "SIZE":
                if abs(dy) > 2 or self.changed_curve:
                    self.brush = owned(context, self.brush)
                    self.changed_curve = True
                    hardness(self.brush, self.hard + dy / 180)
                size = size_parent(settings)
                size.size = max(1, round(self.size * math.exp(min(10, dx/170))))
                value = self.brush.get("spp_hardness", self.hard)
                label = f"Size {size.size} px   •   Hardness {value:.0%}"
            else:
                if abs(dy) > 2 and (self.brush.mask_texture or self.brush.texture):
                    self.brush = owned(context, self.brush)
                set_flow(settings,max(0, min(1, self.flow + dx / 230)))
                slot = angle_slot(self.brush)
                if self.brush.texture or slot == self.brush.mask_texture_slot:
                    slot.angle = (self.angle + math.radians(dy)) % math.tau
                label = f"Flow {flow(settings):.0%}   •   Angle {math.degrees(slot.angle):.0f}°"
            self.area.header_text_set(label + "   •   Esc to cancel")
            self.area.tag_redraw()
        except (RuntimeError, ValueError, AttributeError) as exc:
            self.cancel(context)
            self.report({"WARNING"}, str(exc)[:180])
            return {"CANCELLED"}
        return {"RUNNING_MODAL"}


_last = {}


def clear():
    _last.clear()


def anchor_key(context):
    canvas = context.tool_settings.image_paint.canvas
    if context.mode != "PAINT_TEXTURE" or not canvas or not context.region:
        return None
    region = context.region
    if context.area.type == "VIEW_3D":
        view = context.space_data.region_3d
        xy = tuple(round(t, 5) for row in view.perspective_matrix for t in row)
    else:
        xy = tuple(region.view2d.region_to_view(0, 0)) + tuple(region.view2d.region_to_view(100, 100))
    return canvas.session_uid, region.as_pointer(), region.width, region.height, xy


def record(context, xy):
    key = anchor_key(context)
    if key:
        if len(_last) >= 64:
            clear()
        _last[key] = xy


def snapped(a, b):
    dx, dy = b[0]-a[0], b[1]-a[1]
    angle = round(math.atan2(dy, dx) * 4 / math.pi) * math.pi / 4
    d = math.hypot(dx, dy)
    return a[0] + d*math.cos(angle), a[1] + d*math.sin(angle)


def line(context, a, b):
    """Send one straight stroke, including the endpoint, through Blender's paint engine."""
    settings = context.tool_settings.image_paint
    if context.mode != "PAINT_TEXTURE" or not settings.canvas or not settings.brush:
        raise ValueError("Choose a paint target first")
    if settings.brush.image_brush_type not in {"DRAW", "SOFTEN", "SMEAR", "CLONE"}:
        raise ValueError("Choose a brush that supports strokes")
    size = size_parent(settings).size
    spacing = max(1, size*settings.brush.spacing*.01)
    n = min(4096, max(1, math.ceil(math.dist(a, b) / spacing)))
    path = []
    for j in range(n+1):
        point = (a[0]+(b[0]-a[0])*j/n, a[1]+(b[1]-a[1])*j/n)
        path.append(dict(name="Line", mouse=point, mouse_event=point, pressure=1., size=size,
                         location=(0., 0., 0.), x_tilt=0., y_tilt=0., time=j/120., is_start=j==0))
    if bpy.ops.paint.image_paint(stroke=path) != {"FINISHED"}:
        raise ValueError("Could not draw a straight stroke here")
    record(context, b)


def line_click(context, point, snap=False):
    key = anchor_key(context)
    if key is None:
        raise ValueError("Select a paint layer or mask")
    if key not in _last:
        record(context, point)
        return False
    a = _last[key]
    line(context, a, snapped(a, point) if snap else point)
    return True
