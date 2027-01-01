"""Local, reversible brush edits for the Painter canvas."""
from dataclasses import dataclass
import math

import bpy
from bpy.props import FloatProperty, StringProperty

from . import brush_assets, deck, gestures, tip_stack, tools, stencil_view


@dataclass(frozen=True)
class Field:
    title: str
    low: float
    high: float
    suffix: str = "%"
    scale: float = 100.
    ceiling: float = 0.

    def label(self,x):
        return f"{x*self.scale:.0f}"+self.suffix

    def value(self,x):
        if not math.isfinite(x):
            raise ValueError("Choose a finite value")
        if self.suffix=="°":
            return math.remainder(x,math.tau)
        return min(self.ceiling or self.high,max(self.low,x))


FIELDS = {
    "size":Field("Size",1,300," px",1.,10000),
    "strength":Field("Flow",0,1),
    "spacing":Field("Spacing",1,140,"%",1.,1000),
    "hardness":Field("Hardness",0,1),
    "angle":Field("Angle",-math.pi,math.pi,"°",180/math.pi),
    "random_angle":Field("Angle jitter",0,math.tau,"%",100/math.tau),
    "jitter":Field("Position jitter",0,2),
    "radius":Field("Radius",10,200," px",1.),
    "lag":Field("Smoothing",.5,.99),
    "overlay":Field("Overlay",0,100,"%",1.),
    "rotation":Field("Rotation",-math.pi,math.pi,"°",180/math.pi),
    "width":Field("Width",4,1600," px",1.,8192),
}
PRESSURE = {"size":"use_pressure_size","strength":"use_pressure_strength",
            "spacing":"use_pressure_spacing","jitter":"use_pressure_jitter"}
FLAGS = {**PRESSURE,"follow":"use_rake","lazy":"use_smooth_stroke","accumulate":"use_accumulate",
         "show":"use_secondary_overlay"}
NAMES = {"radius":"smooth_stroke_radius","lag":"smooth_stroke_factor","overlay":"mask_overlay_alpha"}
SCREEN = {"rotation","width","overlay","show"}


def active(ctx):
    settings = ctx.tool_settings.image_paint
    if ctx.mode=="PAINT_TEXTURE" and settings.canvas:
        return settings.brush


def owner(ctx,key,brush):
    settings = ctx.tool_settings.image_paint
    if key=="size":
        return gestures.size_parent(settings)
    if key=="strength":
        return gestures.strength_parent(settings)
    if key in {"angle","random_angle","follow"}:
        return gestures.angle_slot(brush)
    return brush


def hardness(brush):
    preset = brush.curve_distance_falloff_preset
    if preset=="CUSTOM" and "spp_hardness" in brush:
        return float(brush["spp_hardness"])
    return {"CONSTANT":1.,"SPHERE":.55,"SMOOTH":.22,"SMOOTHER":.24,"ROOT":.33}.get(preset,0.)


def value(ctx,key,b):
    if key=="strength":
        return gestures.flow(ctx.tool_settings.image_paint)
    if key=="hardness":
        return hardness(b)
    if key=="rotation":
        return math.remainder(b.mask_texture_slot.angle,math.tau)
    if key=="width":
        return stencil_view.dimension(b)[0]*2
    if key=="overlay":
        return stencil_view.opacity(b)
    target = owner(ctx,key,b)
    if key=="angle":
        return math.remainder(target.angle,math.tau)
    if key=="random_angle" and not target.use_random:
        return 0.
    return getattr(target,NAMES.get(key,key))


def local(ctx,b):
    if b.library or not b.get("spp_local_tip"):
        b = gestures.owned(ctx,b)
        if b.image_brush_type=="DRAW" and b.blend!="ERASE_ALPHA":
            ctx.scene.spp_paint.draw_brush = b
    return b


def toggle(ctx,key):
    b = active(ctx)
    if key not in FLAGS or not b or (key in SCREEN and not tip_stack.screen(b)):
        raise ValueError("Choose the matching brush first")
    b = local(ctx,b)
    if key=="show":
        stencil_view.manage(b)
    target = gestures.angle_slot(b) if key=="follow" else b
    prop = FLAGS[key]
    setattr(target,prop,not getattr(target,prop))
    if key=="show":
        stencil_view.sync_native(b)
    if key=="jitter":
        b.jitter_unit = "BRUSH"
    if key not in SCREEN:
        tip_stack.sync(b)
    deck.refresh(ctx)


class Change:
    def __init__(self,ctx,key):
        b = active(ctx)
        if key not in FIELDS or not b or (key in SCREEN and not tip_stack.screen(b)):
            raise ValueError("Choose the matching brush first")
        self.key = key
        self.field = FIELDS[key]
        self.initial = value(ctx,key,b)
        self.before = self.brush = b
        self.original = None
        self.changing = False
        self.dimension = stencil_view.dimension(b) if key=='width' else None
        self.random = gestures.angle_slot(b).random_angle,gestures.angle_slot(b).use_random
        self.units = b.jitter_unit
        self.hardness = b.get("spp_hardness")

    def valid(self,ctx):
        return self.brush==active(ctx)

    def set(self,ctx,x):
        key = self.key
        x = self.field.value(x)
        if not self.valid(ctx):
            raise ValueError("The brush changed")
        if not self.changing:
            if x==self.initial:
                return
            if key not in {"size","strength"} or owner(ctx,key,self.brush)==self.brush:
                self.brush = local(ctx,self.brush)
            if key=="hardness":
                self.original = gestures.curve_state(self.brush)
            self.changing = True
        b = self.brush
        if key=="strength":
            gestures.set_flow(ctx.tool_settings.image_paint,x)
        elif key=="hardness":
            gestures.hardness(b,x)
        elif key=="width":
            stencil_view.resize(b,(x*.5,max(1.,x*.5*self.dimension[1]/max(1.,self.dimension[0]))))
        elif key=="overlay":
            stencil_view.set_opacity(b,x)
        elif key=="rotation":
            b.mask_texture_slot.angle = x%math.tau
        elif key=="angle":
            gestures.angle_slot(b).angle = x%math.tau
        elif key=="random_angle":
            slot = gestures.angle_slot(b)
            slot.use_random = x>.00001
            slot.random_angle = x
        else:
            if key=="jitter":
                b.jitter_unit = "BRUSH"
            target = owner(ctx,key,b)
            attr = NAMES.get(key,key)
            setattr(target,attr,round(x) if isinstance(getattr(target,attr),int) else x)
        deck.refresh(ctx)

    def commit(self,ctx):
        if self.valid(ctx) and self.changing and self.key not in SCREEN:
            tip_stack.sync(self.brush)
        deck.refresh(ctx)

    def cancel(self,ctx):
        if not self.changing or not self.valid(ctx):
            return
        b = self.brush
        if self.key=="hardness":
            gestures.set_curve(b,*self.original)
            if self.hardness is not None:
                b["spp_hardness"] = self.hardness
            elif "spp_hardness" in b:
                del b["spp_hardness"]
        elif self.key=="width":
            stencil_view.resize(b,self.dimension)
        elif self.key=="random_angle":
            slot = gestures.angle_slot(b)
            slot.random_angle,slot.use_random = self.random
        else:
            self.set(ctx,self.initial)
            if self.key=="jitter":
                b.jitter_unit = self.units
        if b!=self.before and ctx.scene.spp_prior_brush:
            bpy.ops.spp.brush_tip(mode="RESTORE")
            ctx.scene.spp_paint.draw_brush = self.before
            if active(ctx)==self.before and not b.library:
                bpy.data.brushes.remove(b)
        deck.refresh(ctx)


KNOWN = (TypeError,ValueError,RuntimeError,ReferenceError,AttributeError,OverflowError)


def fail(op,exc):
    op.report({"WARNING"},str(exc)[:150])
    return {"CANCELLED"}


class SPP_OT_brush_value(bpy.types.Operator):
    bl_idname = "spp.brush_value"
    bl_label = "Set Brush Value"
    bl_options = {"INTERNAL"}
    key: StringProperty(options={"HIDDEN","SKIP_SAVE"})
    value: FloatProperty(name="Value",precision=2,options={"SKIP_SAVE"})

    def invoke(self,ctx,event):
        try:
            session = Change(ctx,self.key)
            field = session.field
            self.value = session.initial*field.scale
            return ctx.window_manager.invoke_props_dialog(self,title=field.title,width=245,confirm_text="Apply")
        except KNOWN as exc:
            return fail(self,exc)

    def draw(self,ctx):
        f = FIELDS[self.key]
        self.layout.prop(self,"value",text=f.suffix.strip())
        self.layout.label(text=f.label(f.low)+"  –  "+f.label(f.ceiling or f.high))

    def execute(self,ctx):
        try:
            session = Change(ctx,self.key)
            session.set(ctx,self.value/session.field.scale)
            session.commit(ctx)
            return {"FINISHED"}
        except KNOWN as exc:
            return fail(self,exc)


class SPP_OT_brush_field(bpy.types.Operator):
    bl_idname = "spp.brush_field"
    bl_label = "Adjust Brush Value"
    bl_options = {"INTERNAL","BLOCKING"}
    key: StringProperty(options={"SKIP_SAVE"})
    width: FloatProperty(min=1.,default=185.,options={"SKIP_SAVE"})

    def invoke(self,ctx,event):
        try:
            self.session = session = Change(ctx,self.key)
        except KNOWN as exc:
            return fail(self,exc)
        self.x = self.origin = event.mouse_x
        self.distance = 0.
        self.dragging = False
        self.span = max(session.initial,session.field.high)-session.field.low
        ctx.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def cancel(self,ctx):
        if hasattr(self,"session"):
            self.session.cancel(ctx)

    def change(self,ctx,event):
        self.distance += (event.mouse_x-self.x)*(.1 if event.shift else 1.)
        self.x = event.mouse_x
        if not self.dragging and abs(self.x-self.origin)<3*ctx.preferences.system.ui_scale:
            return
        self.dragging = True
        self.session.set(ctx,self.session.initial+self.span*self.distance/self.width)

    def modal(self,ctx,event):
        if event.type in {"ESC","RIGHTMOUSE","WINDOW_DEACTIVATE"} or not self.session.valid(ctx):
            self.cancel(ctx)
            return {"CANCELLED"}
        try:
            if event.type=="MOUSEMOVE":
                self.change(ctx,event)
            if event.type=="LEFTMOUSE" and event.value=="RELEASE":
                self.change(ctx,event)
                if self.dragging:
                    self.session.commit(ctx)
                    return {"FINISHED"}
                bpy.ops.spp.brush_value("INVOKE_DEFAULT",key=self.key)
                return {"CANCELLED"}
        except KNOWN as exc:
            self.cancel(ctx)
            return fail(self,exc)
        return {"RUNNING_MODAL"}


class SPP_OT_brush_save(bpy.types.Operator):
    bl_idname = "spp.brush_save"
    bl_label = "Save Brush"
    bl_description = "Save the current tip and drawing settings on this file's Brushes shelf"
    bl_options = {"INTERNAL","UNDO"}
    name: StringProperty(name="Name",maxlen=48,options={"SKIP_SAVE"})

    def invoke(self,ctx,event):
        b = active(ctx)
        if not b:
            return {"CANCELLED"}
        self.name = (tip_stack.plain(b) or b).name.removeprefix("Painter • ")[:38]+" copy"
        return ctx.window_manager.invoke_props_dialog(self,width=280,confirm_text="Save brush")

    def draw(self,ctx):
        self.layout.prop(self,"name")
        self.layout.label(text="The tip and settings stay in this file.")

    def execute(self,ctx):
        from . import interaction, palette
        try:
            b = tip_stack.save(ctx,self.name)
            palette.select_brush(ctx,ctx.active_object.active_material,"LOCAL",b.name)
            state = interaction.state(ctx)
            state["tab"] = "BRUSH"
            ctx.window_manager.spp_brush_search = ""
            ctx.window_manager.spp_brush_category = "ALL"
            entries = palette.entries(ctx,state,"BRUSH")
            state["shelf_BRUSH"] = next((i for i,row in enumerate(entries)
                if row[2]==("ASSET","LOCAL",b.name)),0)
            deck.refresh(ctx)
            return {"FINISHED"}
        except KNOWN as exc:
            return fail(self,exc)


CLASSES = (SPP_OT_brush_value,SPP_OT_brush_field,SPP_OT_brush_save)
