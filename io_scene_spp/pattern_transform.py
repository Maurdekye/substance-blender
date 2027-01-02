"""Move, rotate and resize a generated mask on its UV canvas."""
from dataclasses import dataclass
from math import atan2, cos, hypot, pi, remainder, sin, tau

import bpy
from bpy.props import StringProperty

from . import deck, graph, pattern_edit as edit, region_tool, studio, workspace
from .drawkit import ACCENT, BG, DARK, INK, PANEL, RAISED, fade

MODES = {
    "MOVE":"Move the pattern",
    "ROTATE":"Rotate around the center",
    "SIZE":"Resize proportionally",
    "U":"Stretch along U",
    "V":"Stretch along V",
}


def rotated(x,y,angle):
    c,s = cos(angle),sin(angle)
    return x*c-y*s,y*c+x*s


def anchor(d,pivot):
    """Pattern coordinates at an arbitrary UV, relative to its center."""
    x,y = rotated(pivot[0]-.5-d["offset_x"],pivot[1]-.5-d["offset_y"],-d["angle"])
    return x*d["scale"],y*d["scale_y"]


def move(d,x,y):
    d["offset_x"] = max(-1000.,min(1000.,x))
    d["offset_y"] = max(-1000.,min(1000.,y))


def reposition(d,point,pivot):
    """Keep the same feature under the handle, even when zoomed away from the origin."""
    x,y = rotated(point[0]/d["scale"],point[1]/d["scale_y"],d["angle"])
    move(d,pivot[0]-.5-x,pivot[1]-.5-y)


def repeat(value,snap):
    if snap:
        value = max(.25,round(value*4)/4) if value<4 else round(value)
    return max(.01,min(2048,value))


def change(src,kind,pivot,start,end,snap=False):
    """Return the new recipe. All points here are UV pairs in the same view."""
    d = src.copy()
    if start==end:
        return d
    if kind=="MOVE":
        x = src["offset_x"]+end[0]-start[0]
        y = src["offset_y"]+end[1]-start[1]
        if snap:
            x,y = round(x*16)/16,round(y*16)/16
        move(d,x,y)
        return d
    ax,ay = rotated(start[0]-pivot[0],start[1]-pivot[1],-src["angle"])
    bx,by = rotated(end[0]-pivot[0],end[1]-pivot[1],-src["angle"])
    if kind=="ROTATE":
        if hypot(bx,by)<1e-9:
            return d
        angle = src["angle"]+atan2(by,bx)-atan2(ay,ax)
        if snap:
            angle = round(angle*12/pi)*pi/12
        edit.assign(d,"angle",angle)
    elif kind=="SIZE":
        factor = hypot(ax,ay)/max(hypot(bx,by),1e-9)
        edit.assign(d,"size",repeat(d["scale"]*factor,snap))
    elif kind in {"U","V"}:
        a,b,key = (ax,bx,"scale") if kind=="U" else (ay,by,"scale_y")
        factor = max(1e-9,abs(a))/max(1e-9,abs(b))
        edit.assign(d,key,repeat(d[key]*factor,snap))
    else:
        raise ValueError("Unknown pattern handle")
    reposition(d,anchor(src,pivot),pivot)
    return d


@dataclass(frozen=True)
class View:
    x: float
    y: float
    width: float
    height: float

    @classmethod
    def read(cls,r,scale):
        a,b = r.view2d.region_to_view(0,0)
        c,d = r.view2d.region_to_view(r.width,r.height)
        if c-a<=1e-10 or d-b<=1e-10:
            raise ValueError("Frame the UV tile first")
        w,h = r.width/(scale*(c-a)),r.height/(scale*(d-b))
        return cls(-a*w,d*h,w,h)

    def point(self,uv):
        return self.x+self.width*uv[0],self.y-self.height*uv[1]

    def coord(self,point):
        return (point[0]-self.x)/self.width,(self.y-point[1])/self.height

    def gizmo(self,w,h,d,left):
        margin = min(150.,(w-left-14)*.48,(h-155)*.46)
        extent = max(21,min(94,(margin-24)*.707))
        x,y = self.point((.5+d["offset_x"],.5+d["offset_y"]))
        x = max(left+margin,min(w-10-margin,x))
        y = max(94+margin,min(h-55-margin,y))
        return self.coord((x,y)),extent


def binding(ctx,mat):
    if not mat or not mat.is_editable or ctx.scene.spp_paint.quick or region_tool.active(ctx):
        return
    item = edit.owner(mat)
    d = edit.config(item)
    if d and "tri_blend" not in d and edit.transformable(d["kind"]):
        image = item.mask if mat.spp_target=="MASK" else item.image
        if image:
            return (ctx.active_object.session_uid,mat.session_uid,mat.spp_index,mat.spp_target,
                    graph.selected(mat).mask_index,image.session_uid)


def active(ctx):
    from . import interaction
    state = interaction.state(ctx)
    if not state.get("transform"):
        return False
    if state["transform"]!=binding(ctx,studio.material(ctx)):
        state.pop("transform",None)
        return False
    return True


def stop(ctx):
    from . import interaction
    interaction.state(ctx).pop("transform",None)
    deck.refresh(ctx)


def begin(ctx,mat):
    from . import interaction
    token = binding(ctx,mat)
    if not token:
        return
    if not any(a.type=="IMAGE_EDITOR" for a in ctx.screen.areas):
        if bpy.ops.spp.workspace(view="SPLIT")!={"FINISHED"}:
            return
    state = interaction.state(ctx)
    state["transform"] = token
    kind = edit.config(edit.owner(mat))["kind"]
    state[("pattern_page",mat.session_uid,mat.spp_index,kind)] = "UV"
    deck.refresh(ctx)


def toggle(ctx,mat):
    if active(ctx):
        stop(ctx)
    else:
        begin(ctx,mat)


def canvas_active(ctx):
    if (ctx.area.type!="IMAGE_EDITOR" or not active(ctx) or ctx.space_data.use_image_pin):
        return False
    scale = max(.6,ctx.preferences.system.ui_scale)
    return ctx.region.width>=194*scale and ctx.region.height>=250*scale


def left_margin(ctx):
    return 10 if workspace.viewport(ctx) else 60


def bar(p,ctx,mat):
    if not binding(ctx,mat) or ctx.space_data.use_image_pin or p.h<250 or p.w<194:
        return
    if not active(ctx):
        if p.w>439:
            p.button(((p.w-110)/2-16,p.h-48,110,28),("POSITION",),
                     "Move, stretch or rotate the pattern on the UV canvas","fit","Transform",bg=PANEL)
        return
    left = left_margin(ctx)
    w = min(p.w-left-20,386)
    x = left+(p.w-left-12-w)*.5
    y = 55
    p.hit((x,y,w,34))
    p.rect(x,y,w,34,PANEL,7)
    if w>210:
        p.icon("fit",x+19,y+17,ACCENT,16)
        plan = edit._current
        label = "Transform pattern"
        if plan and getattr(plan,"handle",None):
            label = summary(plan.data,plan.handle)
        p.text(x+36,y+17,label,INK,12,w-190)
    if w>154:
        p.button((x+w-151,y+4,72,26),("POSITION_CENTER",),"Set both offsets to zero",
                 label="Center",bg=RAISED)
    p.button((x+w-74,y+4,70,26),("POSITION",),"Return to the UV brush    Esc",
             "check","Done",accent=True,size=14)


def summary(d,kind):
    if kind=="ROTATE":
        return edit.DIALS["angle"].text(d["angle"])
    if kind=="MOVE":
        return "U {:+.1%}    V {:+.1%}".format(d["offset_x"],d["offset_y"])
    return "{:.2f} × {:.2f}    repeats".format(d["scale"],d["scale_y"])


def handles(p,ctx,mat):
    if not canvas_active(ctx):
        return
    try:
        view = View.read(ctx.region,p.s)
    except ValueError:
        return
    d = edit.display(edit.owner(mat))
    plan = edit._current
    left = left_margin(ctx)
    selected = getattr(plan,"handle",None)
    if selected:
        pivot,r = plan.pivot,plan.radius
        if selected=="MOVE":
            pivot = (pivot[0]+d["offset_x"]-plan.before["offset_x"],
                     pivot[1]+d["offset_y"]-plan.before["offset_y"])
        w = min(p.w*2,r*plan.before["scale"]/d["scale"])
        h = min(p.h*2,r*plan.before["scale_y"]/d["scale_y"])
    else:
        pivot,r = view.gizmo(p.w,p.h,d,left)
        w = h = r
    cx,cy = view.point(pivot)
    if not (-p.w<cx<2*p.w and -p.h<cy<2*p.h):
        return
    def at(u,v):
        x,y = rotated(u,v,d["angle"])
        return cx+x,cy-y
    def stroke(points,color):
        path = tuple(x for pt in points for x in pt)
        p.lines.append((0,p.pixels,p.s,[path],color))
    def line(a,b,pad=6):
        x,y = a
        u,v = b
        length = hypot(u-x,v-y)
        if length<=2*pad:
            return
        tx,ty = (u-x)/length,(v-y)/length
        for s,col in ((-1,fade(BG,.78)),(1,fade(BG,.78)),(0,fade(ACCENT,.92))):
            a = (x+tx*pad-s*ty,y+ty*pad+s*tx)
            b = (u-tx*pad-s*ty,v-ty*pad+s*tx)
            stroke((a,b),col)

    def knob(mode,point,name):
        x,y = point
        size = 29 if mode=="MOVE" else 23 if mode=="ROTATE" else 18
        if (x<10 or x>p.w-10 or y<45 or y>p.h-10):
            return
        tip = MODES[mode]+"    •    Shift for precision    •    Ctrl to snap"
        hover = p.hit((x-size*.5,y-size*.5,size,size),("HANDLE",mode,name),tip)
        bright = hover or selected==mode
        face = ACCENT if bright or mode=="MOVE" else INK
        if mode=="MOVE":
            p.dot(x,y,14,BG)
            p.dot(x,y,12.5,face)
            p.icon("move",x,y,DARK,17)
        elif mode=="ROTATE":
            p.dot(x,y,11,BG)
            p.dot(x,y,9,face)
            p.icon("turn",x,y,DARK,15)
        else:
            r = 6 if mode=="SIZE" else 5
            p.rect(x-r,y-r,r*2,r*2,BG,1.8)
            p.rect(x-r+1.5,y-r+1.5,r*2-3,r*2-3,face,1)

    for j in (-1,1):
        for i in (-1,1):
            corner = at(i*w,j*h)
            line(at(i*w,0),corner)
            line(at(0,j*h),corner)
            knob("SIZE",corner,("L" if i<0 else "R")+("B" if j<0 else "T"))
        knob("U",at(j*w,0),"L" if j<0 else "R")
        knob("V",at(0,j*h),"B" if j<0 else "T")
    if r>33:
        line(at(0,h),at(0,h+29),9)
        knob("ROTATE",at(0,h+29),"R")
    knob("MOVE",(cx,cy),"P")


class SPP_OT_end_transform(bpy.types.Operator):
    bl_idname = "spp.end_transform"
    bl_label = "Exit Pattern Transform"
    bl_options = {"INTERNAL"}

    @classmethod
    def poll(cls,ctx):
        return bool(ctx.window and ctx.screen and deck.active(ctx) and active(ctx))

    def execute(self,ctx):
        stop(ctx)
        return {"FINISHED"}


class SPP_OT_center_pattern(bpy.types.Operator):
    bl_idname = "spp.center_pattern"
    bl_label = "Center Mask Pattern"
    bl_options = {"UNDO","INTERNAL"}

    def execute(self,ctx):
        if edit._current or not active(ctx):
            return {"CANCELLED"}
        try:
            plan = edit.Adjustment(ctx)
            move(plan.data,0.,0.)
            plan.commit(ctx)
            return {"FINISHED"}
        except edit.KNOWN_ERRORS as exc:
            return edit.message(self,exc)


class SPP_OT_transform_pattern(bpy.types.Operator):
    bl_idname = "spp.transform_pattern"
    bl_label = "Transform Mask Pattern"
    bl_options = {"UNDO","BLOCKING","INTERNAL"}
    handle: StringProperty(options={"SKIP_SAVE"})

    def invoke(self,ctx,event):
        if self.handle not in MODES or edit._current or not canvas_active(ctx):
            return {"CANCELLED"}
        try:
            self.plan = plan = edit.Adjustment(ctx)
            plan.handle = self.handle
            self.scale = s = max(.6,ctx.preferences.system.ui_scale)
            r = ctx.region
            self.view = View.read(r,s)
            plan.pivot,plan.radius = self.view.gizmo(r.width/s,r.height/s,plan.before,left_margin(ctx))
            self.previous = self.origin = self.effective = self.point(ctx,event)
            self.dragging = False
        except edit.KNOWN_ERRORS as exc:
            return edit.message(self,exc)
        ctx.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def point(self,ctx,event):
        return event.mouse_region_x/self.scale,(ctx.region.height-event.mouse_region_y)/self.scale

    def cancel(self,ctx):
        if hasattr(self,"plan"):
            self.plan.close()
        deck.refresh(ctx)

    def change(self,ctx,event):
        point = self.point(ctx,event)
        diff = .1 if event.shift else 1.
        self.effective = tuple(start+(v-old)*diff for start,v,old in zip(self.effective,point,self.previous))
        self.previous = point
        if not self.dragging and hypot(point[0]-self.origin[0],point[1]-self.origin[1])<2:
            return
        self.dragging = True
        plan = self.plan
        d = change(plan.before,self.handle,plan.pivot,self.view.coord(self.origin),
                   self.view.coord(self.effective),event.ctrl)
        if d!=plan.data:
            plan.data = d
            plan.update(ctx)

    def modal(self,ctx,event):
        if event.type in {"ESC","RIGHTMOUSE","WINDOW_DEACTIVATE"} or not self.plan.valid(ctx):
            self.cancel(ctx)
            return {"CANCELLED"}
        try:
            if event.type=="LEFTMOUSE" and event.value=="RELEASE":
                self.change(ctx,event)
                if not self.dragging:
                    self.cancel(ctx)
                    return {"CANCELLED"}
                self.plan.commit(ctx)
                return {"FINISHED"}
            if event.type in {"MOUSEMOVE","LEFT_CTRL","RIGHT_CTRL"}:
                self.change(ctx,event)
        except edit.KNOWN_ERRORS as exc:
            self.cancel(ctx)
            return edit.message(self,exc)
        return {"RUNNING_MODAL"}


CLASSES = (SPP_OT_transform_pattern,SPP_OT_center_pattern,SPP_OT_end_transform)
