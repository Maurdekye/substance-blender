"""Temporary P eyedropper for the model and UV canvas."""
from time import monotonic

import bpy
import numpy as np
from bpy.props import BoolProperty

from . import brush_panel, color_pick, deck, drawkit, hits, material_sample as sample, studio, workspace
from .drawkit import ACCENT, ACTIVE, ALERT, BG, INK, MUTED, PANEL, RAISED, SUBTLE, fade

_active = {}
NUMBERS = ("ONE","TWO","THREE","FOUR","FIVE","SIX","SEVEN","EIGHT")


def active(ctx):
    return _active.get(ctx.window.as_pointer()) if ctx.window else None


def reset():
    _active.clear()


def surface(ctx,event,mat,gray):
    """An occluding mesh is never a license to sample through it."""
    from . import interaction
    for area in ctx.screen.areas:
        if area.type not in brush_panel.CANVAS:
            continue
        with workspace.override(ctx,area):
            r = ctx.region
            x,y = event.mouse_x-r.x,event.mouse_y-r.y
            if not (0<=x<r.width and 0<=y<r.height):
                continue
            if interaction.blocked(ctx,r,x,y):
                break
            if area.type=="IMAGE_EDITOR":
                if ctx.space_data.use_image_pin:
                    raise ValueError("Unpin the UV view or pick on the model")
                return area.as_pointer(),mat,sample.point(r.view2d.region_to_view(x,y))
            hit = hits.surface(ctx,(x,y))
            source = hit.material() if hit else None
            if not source or not source.spp_ready:
                break
            if gray and source!=mat:
                raise ValueError("Pick on the active texture set")
            obj = hit.obj.evaluated_get(ctx.evaluated_depsgraph_get())
            uv = color_pick.lookup(obj.data,hit.face,np.asarray(hit.point))
            return area.as_pointer(),source,sample.point(uv)
    raise ValueError("Point at the model or UV map")


def chip(key,value):
    if key in {"color","glow"}:
        return drawkit.srgb(value)
    if key=="normal":
        return (*value,1.)
    return ((.5+.5*value if key=="height" else value),)*3+(1.,)


def overlay(p,ctx,tool):
    if p.w<185 or p.h<160 or ctx.area.as_pointer()!=tool.host:
        return
    gray = tool.gray is not None
    cols = 8 if p.w>=536 else 4
    left = 70 if p.w>=345 else 6
    w = min(412 if gray else (560 if cols==8 else 345),p.w-left-12)
    x = max(left,(p.w-w)*.5)
    h = 62 if gray else 114 if cols==8 else 159
    if h>p.h-100:
        h = 62
    y = p.h-58-h
    p.rect(x-1,y+2,w+2,h+1,fade(BG,.5),10)
    p.rect(x,y,w,h,PANEL,9)
    tool.box = (ctx.region.x+x*p.s,ctx.region.y+p.pixels-(y+h)*p.s,w*p.s,h*p.s)
    tool.regions = []
    p.icon("sample",x+20,y+18,ACCENT,16)
    name = "Pick mask value" if gray else "Pick material"
    p.text(x+36,y+18,name,INK,13,min(117,w-48))
    values = tool.values
    k = sample.GRAY if gray else "color"
    label = tool.hint
    if values and k in values:
        c = chip(k,values[k])
        label = f"{values[k]:.3f}" if gray else "#"+bytes(round(255*v) for v in c[:3]).hex().upper()
        if w>=238:
            p.rect(x+w-91,y+9,18,18,c,4)
            p.text(x+w-66,y+18,label,INK,12,62)
        else:
            p.rect(x+w-30,y+9,18,18,c,4)
        label = tool.hint
        if w>=378:
            p.text(x+151,y+18,label,MUTED,11,w-254)
    elif w>=245:
        p.text(x+146,y+18,label,MUTED,11,w-155)
    if h>62:
        pitch = (w-16)/cols
        for i,key in enumerate(sample.KEYS):
            a,b = x+10+i%cols*pitch,y+35+i//cols*45
            on = key in tool.enabled
            box = (a,b,pitch-4,41)
            tool.regions.append(((ctx.region.x+a*p.s,ctx.region.y+p.pixels-(b+41)*p.s,
                                  (pitch-4)*p.s,41*p.s),key))
            p.rect(*box,ACTIVE if on else RAISED,5)
            p.text(a+6,b+11,studio.SHORT[key],ACCENT if on else MUTED,11,pitch-12)
            value = values.get(key)
            if value is not None:
                color = chip(key,value)
                if key in sample.VECTORS:
                    p.rect(a+6,b+23,pitch-16,10,color,3)
                else:
                    p.dot(a+11,b+28,5,color)
                    p.text(a+20,b+28,f"{value:.2f}",INK if on else SUBTLE,11,pitch-25)
            else:
                p.text(a+6,b+29,str(i+1),MUTED,11,pitch-10)
            if on:
                p.rect(a+6,b+39,pitch-16,2,ACCENT,1)
    tip = "Click to pick   •   Esc cancel"
    if not gray and w>=335:
        tip = "Click to pick   •   1–8 channels   •   A all   •   Esc cancel"
    if not values and tool.hint:
        tip = tool.hint
    p.text(x+14,y+h-16,tip,MUTED if not tool.error else ALERT,11,w-28)


def inside(box,event):
    if not box:
        return False
    x,y,w,h = box
    return x<=event.mouse_x<x+w and y<=event.mouse_y<y+h


class SPP_OT_sample(bpy.types.Operator):
    bl_idname = "spp.pick_color"
    bl_label = "Pick Material"
    bl_description = ("Sample the unlit material or mask in 3D or UV. "
                      "Choose channels with 1–8 or use A for all")
    bl_options = {"INTERNAL","BLOCKING","UNDO"}
    all_channels: BoolProperty(default=False,options={"SKIP_SAVE"})

    @classmethod
    def poll(cls,ctx):
        mat = studio.material(ctx)
        return bool(mat and not mat.library and ctx.mode in {"OBJECT","PAINT_TEXTURE"}
                    and ctx.window and not bpy.app.background and not active(ctx))

    def invoke(self,ctx,event):
        from . import interface, interaction
        self.mat = mat = studio.material(ctx)
        self.values = {}
        self.box = None
        self.regions = []
        self.error = False
        self.hint = "Point at the model or UV map"
        self.subject = interface.subject(ctx)
        self.time = 0.
        try:
            self.gray = sample.gray_source(ctx,mat)
            self.enabled = set(sample.KEYS) if self.all_channels else sample.defaults(mat)
            self.probe = sample.Probe()
        except (RuntimeError,ValueError,TypeError) as exc:
            self.report({"WARNING"},str(exc)[:180])
            return {"CANCELLED"}
        host = ctx.area if ctx.area.type in brush_panel.CANVAS else interaction.main(ctx)
        if not host:
            return {"CANCELLED"}
        self.host = host.as_pointer()
        self.window_id = ctx.window.as_pointer()
        _active[self.window_id] = self
        if ctx.region:
            interaction.hover(ctx,interaction.region(ctx),None)
        brush_panel.close(ctx)
        self.paint = ctx.tool_settings.image_paint
        self.guide = self.paint.show_brush
        self.paint.show_brush = False
        ctx.window.cursor_modal_set("EYEDROPPER")
        ctx.workspace.status_text_set("Click to pick   •   1–8 channels   •   A all   •   Esc cancel")
        ctx.window_manager.modal_handler_add(self)
        self.read(ctx,event)
        return {"RUNNING_MODAL"}

    def read(self,ctx,event):
        self.time = monotonic()
        self.values = {}
        self.error = False
        try:
            self.host,source,uv = surface(ctx,event,self.mat,self.gray is not None)
            self.values = self.probe.sample(source,uv,gray=self.gray)
            self.hint = source.spp_set or source.name
        except (ValueError,RuntimeError,TypeError,ReferenceError) as exc:
            self.hint = str(exc)[:120] or "Sample unavailable"
            self.error = self.hint!="Point at the model or UV map"
        deck.refresh(ctx)
        return bool(self.values)

    def toggle(self,ctx,key):
        if self.gray is not None:
            return
        if key=="ALL":
            self.enabled = (sample.defaults(self.mat) if len(self.enabled)==len(sample.KEYS)
                            else set(sample.KEYS))
        elif self.enabled=={key}:
            return
        else:
            self.enabled.symmetric_difference_update({key})
        deck.refresh(ctx)

    def close(self,ctx):
        _active.pop(self.window_id,None)
        self.probe = None
        try:
            self.paint.show_brush = self.guide
        except ReferenceError:
            pass
        ctx.window.cursor_modal_restore()
        ctx.workspace.status_text_set(None)
        deck.refresh(ctx)

    def cancel(self,ctx):
        self.close(ctx)

    def modal(self,ctx,event):
        from . import interface
        if (event.type in {"ESC","RIGHTMOUSE","WINDOW_DEACTIVATE"} or
                active(ctx) is not self or interface.subject(ctx)!=self.subject):
            self.close(ctx)
            return {"CANCELLED"}
        if event.type in {"MIDDLEMOUSE","WHEELUPMOUSE","WHEELDOWNMOUSE","TRACKPADPAN","TRACKPADZOOM"}:
            return {"PASS_THROUGH"}
        if event.type=="MOUSEMOVE" and not inside(self.box,event) and monotonic()-self.time>=.030:
            self.read(ctx,event)
        if event.value!="PRESS":
            return {"RUNNING_MODAL"}
        if event.type=="A" or event.type in NUMBERS:
            if not event.is_repeat:
                self.toggle(ctx,"ALL" if event.type=="A" else sample.KEYS[NUMBERS.index(event.type)])
        if event.type!="LEFTMOUSE":
            return {"RUNNING_MODAL"}
        if inside(self.box,event):
            for box,key in self.regions:
                if inside(box,event):
                    self.toggle(ctx,key)
                    break
            return {"RUNNING_MODAL"}
        if not self.read(ctx,event):
            return {"RUNNING_MODAL"}
        values = {k:v for k,v in self.values.items() if k in self.enabled or k==sample.GRAY}
        self.close(ctx)
        try:
            sample.apply(ctx,self.mat,values)
        except (RuntimeError,ValueError,TypeError) as exc:
            self.report({"WARNING"},str(exc)[:180])
            return {"CANCELLED"}
        return {"FINISHED"}
