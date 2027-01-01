"""Hold S to transform a stencil, or open persistent handles from the inspector."""
from math import cos, sin, degrees, remainder, tau
import bpy
from bpy.props import BoolProperty

from . import brush_assets, deck, drawkit, stencil_view as view, tip_stack
from .drawkit import ACCENT, BG, DARK, INK, MUTED, PANEL, RAISED, fade

CANVAS = {"VIEW_3D","IMAGE_EDITOR"}


def state(ctx):
    from . import interaction
    return interaction.state(ctx)


def active(ctx):
    s = state(ctx).get("stencil_edit")
    if s and s["area"]==ctx.area.as_pointer():
        return s


def allowed(ctx):
    from . import brush_panel
    b = tip_stack.active(ctx)
    return bool(b and b.mask_texture and b.mask_texture.type=="IMAGE" and b.mask_texture.image and
                ctx.area.type in CANVAS and brush_panel.eligible(ctx))


def action_at(ctx,event):
    from . import interaction
    data = interaction.region(ctx)
    x,y = interaction.local(ctx,event,data)
    hit = drawkit.pick(data.get("hits",()),x,y)
    if hit and hit.action and hit.action[0]=="TRACE":
        return hit.action[1]
    return None


def frame(p,b,s):
    # The same pixel-space transform feeds Blender, the GPU guide and the handles.
    (cx,cy),(w,h),angle,tile = view.read(b)
    cx,cy,w,h = cx/p.s,(p.pixels-cy)/p.s,w/p.s,h/p.s
    sa,ca = sin(angle),cos(angle)
    def point(x,y):
        return cx+ca*x-sa*y,cy-sa*x-ca*y
    def stroke(points):
        path = tuple(k for xy in points for k in xy)
        for dx,dy in ((0,-1),(0,1),(-1,0),(1,0)):
            p.lines.append((dx,p.pixels-dy,p.s,[path],fade(BG,.62)))
        p.lines.append((0,p.pixels,p.s,[path],fade(ACCENT,.95)))
    def knob(name,xy,icon=""):
        x,y = xy
        if x<10 or x>p.w-10 or y<52 or y>p.h-12:
            return
        over = p.hit((x-11,y-11,22,22),("TRACE",name))
        col = ACCENT if over or s.get("drag")==name or name=="MOVE" else INK
        if icon:
            p.dot(x,y,13,BG)
            p.dot(x,y,11.5,col)
            p.icon(icon,x,y,DARK,15)
        else:
            p.rect(x-6,y-6,12,12,BG,2)
            p.rect(x-4.5,y-4.5,9,9,col,1.5)
    corners = [point(x,y) for x,y in ((-w,-h),(w,-h),(w,h),(-w,h))]
    if min(w,h)>11:
        for side in (-1,1):
            stroke((point(-w+6,side*h),point(w-6,side*h)))
            stroke((point(side*w,-h+6),point(side*w,h-6)))
        for pt in corners:
            knob("SIZE",pt)
    else:
        stroke((*corners,corners[0]))
    if min(w,h)>27:
        stroke((point(0,h),point(0,h+18)))
        knob("TURN",point(0,h+31),"turn")
    knob("MOVE",(cx,cy),"move")


def draw(page,ctx,cache):
    s = active(ctx)
    b = tip_stack.active(ctx)
    if not s or not b or not b.mask_texture:
        return
    p = drawkit.Page(ctx.region.width,ctx.region.height,page.s,s.get("hover"))
    frame(p,b,s)
    _,half,angle,tile = view.read(b)
    w = min(526,p.w-20)
    x = p.w-10-w
    y = 53
    p.rect(x-2,y+1,w+4,42,fade(BG,.45),9)
    p.rect(x,y,w,39,PANEL,8)
    if w>=410:
        p.icon("stencil",x+21,y+19,ACCENT,18)
        p.text(x+38,y+19,"Stencil",INK,13,w-348)
    if w>=519:
        p.text(x+97,y+19,f"{2*half[0]:.0f} px    {degrees(remainder(angle,tau)):.0f}°",
               MUTED,12,w-407)
    x += w
    if w>=312:
        for i,key in enumerate(("X","Y")):
            p.button((x-302+57*i,y+6,54,27),("TRACE",key),"Tile "+key,
                     label="Tile "+key,active=bool(tile&(1<<i)),bg=RAISED)
    if w>=205:
        p.button((x-183,y+6,75,27),("TRACE","RESET"),"Fit this stencil in the current view",
                 "fit","Reset",bg=RAISED,size=14)
    p.button((x-103,y+6,61,27),("TRACE","DONE"),"Apply changes",label="Done",accent=True)
    p.button((x-38,y+6,31,27),("TRACE","CANCEL"),"Cancel changes","close",size=16)
    if p.w>378 and p.h>300:
        caption = ("Left  Rotate     Middle  Move     Right  Zoom     Shift  Snap" if s["hold"]
                   else "Drag  Move     Corner  Scale     Circle  Rotate     Esc  Cancel")
        w = min(397,p.w-28)
        p.rect((p.w-w)*.5,p.h-86,w,29,fade(PANEL,.97),6)
        p.text(p.w*.5,p.h-72,caption,MUTED,12,w-16,"CENTER")
    p.paint(cache,(ctx.region.as_pointer(),"STENCIL"))
    page.hits.extend(p.hits)


class SPP_OT_move_stencil(bpy.types.Operator):
    bl_idname = "spp.move_stencil"
    bl_label = "Position Stencil"
    bl_description = "Move and rotate a screen stencil without painting on the model"
    bl_options = {"INTERNAL","BLOCKING","MODAL_PRIORITY"}
    hold: BoolProperty(default=False,options={"SKIP_SAVE"})

    @classmethod
    def poll(cls,ctx):
        return bool(ctx.area and ctx.region and deck.active(ctx) and allowed(ctx))

    def invoke(self,ctx,event):
        b = self.brush = tip_stack.active(ctx)
        self.session = d = state(ctx)
        if d.get("stencil_edit"):
            return {"CANCELLED"}
        view.manage(b)
        self.original = view.read(b)
        self.area = ctx.area.as_pointer()
        self.settings = ctx.tool_settings.image_paint
        self.cursor = self.settings.show_brush
        self.settings.show_brush = False
        self.pane = d.pop("brush_host",None)
        self.snapshot = d["stencil_edit"] = {"area":self.area,"hold":self.hold}
        d["stencil_host"] = self.area
        self.button = ""
        self.down = self.hold
        ctx.window_manager.modal_handler_add(self)
        deck.refresh(ctx)
        return {"RUNNING_MODAL"}

    def end(self,ctx,cancel=False):
        try:
            if cancel and self.brush and self.brush.mask_texture:
                view.write(self.brush,self.original)
        finally:
            self.session.pop("stencil_edit",None)
            if self.pane and self.hold:
                self.session["brush_host"] = self.pane
            try:
                self.settings.show_brush = self.cursor
                deck.refresh(ctx)
            except (ReferenceError,AttributeError):
                pass
        return {"CANCELLED"} if cancel else {"FINISHED"}

    def cancel(self,ctx):
        if hasattr(self,"snapshot"):
            self.end(ctx,True)

    def move(self,ctx,event):
        xy = (event.mouse_region_x,event.mouse_region_y)
        factor = .1 if event.ctrl else 1.
        self.effective = tuple(a+(b-c)*factor for a,b,c in zip(self.effective,xy,self.previous))
        self.previous = xy
        view.write(self.brush,view.change(self.initial,self.snapshot["drag"],self.start,
                                           self.effective,event.shift))

    def modal(self,ctx,event):
        try:
            return self.handle(ctx,event)
        except (AttributeError,ValueError,TypeError,ReferenceError,RuntimeError,OverflowError) as exc:
            self.report({"WARNING"},str(exc)[:140])
            return self.end(ctx,True)

    def handle(self,ctx,event):
        key = event.type
        press = event.value=="PRESS"
        if (key in {"ESC","WINDOW_DEACTIVATE"} or not allowed(ctx) or
                ctx.area.as_pointer()!=self.area or self.brush!=tip_stack.active(ctx)):
            return self.end(ctx,True)
        if key=="S":
            self.down = press
            if self.hold and event.value=="RELEASE":
                return self.end(ctx)
            return {"RUNNING_MODAL"}
        if self.button:
            if key==self.button and event.value=="RELEASE":
                self.move(ctx,event)
                self.button = ""
                self.snapshot.pop("drag",None)
            elif key in {"MOUSEMOVE","LEFT_SHIFT","RIGHT_SHIFT"}:
                self.move(ctx,event)
            elif key=="RIGHTMOUSE" and press:
                return self.end(ctx,True)
            else:
                return {"RUNNING_MODAL"}
        elif key=="MOUSEMOVE":
            from . import interaction
            data = interaction.region(ctx)
            hit = drawkit.pick(data.get("hits",()),*interaction.local(ctx,event,data))
            self.snapshot["hover"] = hit if hit and hit.action and hit.action[0]=="TRACE" else None
        elif press:
            target = action_at(ctx,event) if key=="LEFTMOUSE" else None
            if key in {"RET","NUMPAD_ENTER"} or target=="DONE":
                return self.end(ctx)
            if target=="CANCEL" or (key=="RIGHTMOUSE" and not self.down):
                return self.end(ctx,True)
            if target=="RESET" or key=="HOME":
                brush_assets.fit(ctx,self.brush)
            elif target in {"X","Y"}:
                view.toggle(self.brush,view.X if target=="X" else view.Y)
            elif key in {"LEFTMOUSE","MIDDLEMOUSE","RIGHTMOUSE"}:
                if target in {"MOVE","SIZE","TURN"}:
                    op = target
                elif key=="MIDDLEMOUSE":
                    op = "MOVE"
                elif key=="RIGHTMOUSE":
                    op = "ZOOM"
                else:
                    op = "TURN" if self.down else "MOVE"
                self.snapshot["drag"] = op
                self.button = key
                self.start = self.effective = self.previous = (event.mouse_region_x,event.mouse_region_y)
                self.initial = view.read(self.brush)
            elif key in {"WHEELUPMOUSE","WHEELDOWNMOUSE"}:
                ratio = 1.02 if event.ctrl else 1.12
                view.write(self.brush,view.scale(view.read(self.brush),ratio if key=="WHEELUPMOUSE" else 1/ratio))
            elif key in {"UP_ARROW","DOWN_ARROW","LEFT_ARROW","RIGHT_ARROW"}:
                step = 10 if event.shift else 1
                dx = step*((key=="RIGHT_ARROW")-(key=="LEFT_ARROW"))
                dy = step*((key=="UP_ARROW")-(key=="DOWN_ARROW"))
                view.write(self.brush,view.change(view.read(self.brush),"MOVE",(0,0),(dx,dy)))
        deck.refresh(ctx)
        return {"RUNNING_MODAL"}
