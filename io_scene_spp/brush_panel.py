"""Painter workspace brush popover, live sketch pad and screen stencil controls."""
import math
import bpy
from bpy.props import FloatVectorProperty, StringProperty

from . import (ink_panel, symmetry, brush_pad, brush_settings as controls, deck, drawkit, gestures,
               pattern_transform, region_tool, targets, tip_stack, tools, workspace, stencil_view)
from .drawkit import ACCENT, ACTIVE, BG, DARK, FIELD, HOVER, INK, LINE, MUTED, PANEL, RAISED, SUBTLE, fade

CANVAS = {"VIEW_3D","IMAGE_EDITOR"}
TABS = (("TIP","Brush"),("MOTION","Stroke"),("INK","Material"),("STENCIL","Stencil"))


def state(ctx):
    from . import interaction
    return interaction.state(ctx)


def eligible(ctx):
    from . import particle_tool
    if not deck.active(ctx) or particle_tool.active(ctx) or region_tool.active(ctx) or pattern_transform.active(ctx):
        return False
    b = controls.active(ctx)
    return bool(b and b.image_brush_type=="DRAW" and (b.blend!="ERASE_ALPHA" or tip_stack.ERASING in b))


def box(w,h,position=None):
    if w<330 or h<398:
        return
    width = min(296,w-78)
    pad = 80 if h>=485 else 55 if h>=448 else 0
    height = 294+pad
    left,top = position or (72,61)
    x = min(w-width-8,max(70,left))
    y = min(h-height-11,max(49,top))
    return (x,y,width,height,pad)


def area(ctx):
    data = state(ctx)
    aimed = data.get("brush_host")
    choices = [a for a in ctx.screen.areas if a.type in CANVAS]
    return next((a for a in choices if a.as_pointer()==aimed),None) or next(iter(choices),None)


def close(ctx):
    state(ctx).pop("brush_host",None)
    deck.refresh(ctx)


def toggle(ctx,tab=None):
    if not eligible(ctx):
        return False
    s = state(ctx)
    host = ctx.area if ctx.area.type in CANVAS else area(ctx)
    if host is None:
        return False
    if "brush_host" in s and (tab is None or s.get("brush_tab")==tab) and host==area(ctx):
        close(ctx)
        return True
    r = next((r for r in host.regions if r.type=="WINDOW"),None)
    scale = max(.6,ctx.preferences.system.ui_scale)
    if not r or not box(r.width/scale,r.height/scale):
        return False
    s["brush_host"] = host.as_pointer()
    if tab:
        s["brush_tab"] = tab
    deck.refresh(ctx)
    return True


def title(brush):
    if tip_stack.ERASING in brush:
        return "Erase • "+title(tip_stack.painter(brush))
    if tip_stack.screen(brush):
        brush = tip_stack.plain(brush)
    if not brush:
        return "Paint"
    return brush.name.removeprefix("Painter • ")


def stencil_title(b):
    return tip_stack.painter(b).name.removeprefix("Painter • ").removeprefix("Stencil • ")


def sample(ctx,b,path):
    from . import interface
    prefs = ctx.tool_settings.image_paint
    slot = gestures.angle_slot(b)
    base = tip_stack.plain(b)
    tag = tip_stack.tag(b)
    bitmap = b""
    if base and base.mask_texture and base.mask_texture.type=="IMAGE":
        from . import preset_import
        bitmap = preset_import.preview(base)
        if not bitmap:
            key = drawkit.raw_chip(base.mask_texture.image)
            if key:
                bitmap = key[1]
    color = tuple(max(0.,min(1.,x)) for x in interface.brush_chip(ctx)[:3])
    return brush_pad.Sample(tag,bitmap,gestures.size_parent(prefs).size,
        gestures.flow(prefs),b.spacing,controls.hardness(b),
        slot.angle,slot.use_rake,slot.random_angle if slot.use_random else 0.,
        b.jitter if b.jitter_unit=="BRUSH" else 0.,b.use_pressure_size,
        b.use_pressure_strength,b.use_accumulate,color,path)


def field(p,ctx,b,x,y,w,key,next_button=None):
    f = controls.FIELDS[key]
    val = controls.value(ctx,key,b)
    fraction = min(1,max(0,(val-f.low)/(max(val,f.high)-f.low)))
    has_pressure = key in controls.PRESSURE
    if has_pressure:
        nxt = controls.PRESSURE[key]
        next_button = (("BR_FLAG",key),"pen",getattr(b,nxt),"Pen pressure for "+f.title.lower())
    if next_button:
        action,icon,active,hint = next_button
        p.button((x+w-29,y,29,28),action,hint,icon,active=active,bg=RAISED,size=16)
        w -= 34
    hover = p.hit((x,y,w,28),("BR_VALUE",key),
                  f.title+"    •    Drag to adjust    •    Shift for precision    •    Click to type")
    p.rect(x,y,w,28,HOVER if hover else FIELD,5)
    p.rect(x+1,y+1,(w-2)*fraction,26,fade(ACCENT,.13 if hover else .075),4)
    p.rect(x+4,y+26,(w-8)*fraction,1,fade(ACCENT,.85),.5)
    p.text(x+9,y+14,f.title,MUTED,12,w-84)
    p.text(x+w-9,y+14,f.label(val),ACCENT if hover else INK,12,76,"RIGHT")


def tip(p,ctx,b,x,y,w):
    from . import interface
    for k in ("size","strength","spacing","hardness"):
        field(p,ctx,b,x,y,w,k)
        y += 33
    if b.texture or (b.mask_texture and not tip_stack.screen(b)):
        field(p,ctx,b,x,y,w,"angle",(("BR_FLAG","follow"),"follow",gestures.angle_slot(b).use_rake,
                                     "Rotate the tip to follow each stroke"))
    else:
        p.button((x,y,w,28),("TAB","BRUSH"),"Choose a shaped tip","brush","Choose a brush tip",bg=RAISED)
    y += 36
    prefs = ctx.tool_settings.image_paint
    mat = ctx.active_object.active_material
    if b.blend=="ERASE_ALPHA":
        p.text(x+2,y+13,"Erase this paint target",MUTED,12,w-91)
        p.button((x+w-86,y,86,27),("TOOL","PAINT"),"Return to drawing    1","brush","Paint",bg=RAISED)
    elif targets.current(mat)[2] or ctx.scene.spp_paint.quick:
        interface.ink(p,ctx,y,tools.mode(ctx),left=x,width=w)
    else:
        interface.swatch_button(p,(x,y,w-137,27),("POP","COLOR"),interface.paint_color(ctx),"Brush color")
        p.button((x+w-132,y,29,27),("TOOL","INVERT"),"Swap colors    X","swap",size=15)
        p.button((x+w-98,y,29,27),("PICK",),"Pick material    P","sample",size=15)
        p.button((x+w-64,y,64,27),("TOOL","MIRROR"),symmetry.tip(ctx),"mirror",symmetry.label(ctx),bg=RAISED,
                 active=bool(symmetry.active(ctx)),size=15)


def motion(p,ctx,b,x,y,w):
    col = (w-6)/2
    p.button((x,y,col,28),("BR_FLAG","lazy"),"Smooth hand movement    D","smooth",
             "Stabilizer",active=b.use_smooth_stroke,bg=RAISED,size=16)
    p.button((x+col+6,y,col,28),("BR_FLAG","accumulate"),"Build color where dabs overlap",
             "layers","Build up",active=b.use_accumulate,bg=RAISED,size=15)
    y += 33
    if b.use_smooth_stroke:
        for key in ("radius","lag"):
            field(p,ctx,b,x,y,w,key)
            y += 33
    field(p,ctx,b,x,y,w,"jitter")
    y += 33
    if b.texture or (b.mask_texture and not tip_stack.screen(b)):
        field(p,ctx,b,x,y,w,"random_angle")
        y += 33
        slot = gestures.angle_slot(b)
        p.button((x,y,w,28),("BR_FLAG","follow"),"Rotate the tip to follow each stroke",
                 "follow","Follow path",active=slot.use_rake,bg=RAISED,size=16)
    else:
        p.button((x,y,w,28),("TAB","BRUSH"),"Choose a tip for angle controls","brush",
                 "Choose a brush tip",bg=RAISED)
    if not b.use_smooth_stroke:
        p.text(x+3,y+54,"Enable Stabilizer to steady a stroke.",MUTED,12,w-8)


def stencil(p,ctx,b,x,y,w):
    if not tip_stack.screen(b):
        p.icon("stencil",x+w/2,y+30,ACCENT,29)
        p.text(x+w/2,y+65,"Paint through a shape",INK,14,w-12,"CENTER")
        p.text(x+w/2,y+89,"Drag a stencil to the model or UVs.",MUTED,12,w-8,"CENTER")
        p.button((x+12,y+116,w-24,30),("TAB","STENCIL"),"Open the stencil shelf",
                 "grid","Browse stencils",bg=RAISED)
        return
    muted = ctx.scene.spp_paint.muted_brush==b
    p.icon("stencil",x+12,y+14,MUTED if muted else ACCENT,18)
    p.text(x+29,y+14,stencil_title(b),SUBTLE if muted else INK,13,w-100)
    p.button((x+w-62,y,28,27),("TOOL","STENCIL"),"Mute or resume the stencil    •    Hold N to bypass",
             "hidden" if muted else "eye",active=not muted,bg=RAISED,size=16)
    p.button((x+w-29,y,29,27),("BR_OP","CLEAR"),"Remove the stencil and keep the brush tip","close",bg=RAISED)
    y += 33
    if muted:
        p.button((x,y,w,28),("TOOL","STENCIL"),"Resume this stencil","eye","Resume stencil",bg=RAISED)
        return
    field(p,ctx,b,x,y,w,"overlay",(("BR_FLAG","show"),"eye" if b.use_secondary_overlay else "hidden",b.use_secondary_overlay,
                                    "Show or hide the guide while keeping the stencil active"))
    field(p,ctx,b,x,y+33,w,"width")
    field(p,ctx,b,x,y+66,w,"rotation")
    y += 100
    col = (w-6)/2
    p.button((x,y,col,28),("BR_OP","FIT"),"Fit and center in this view","fit","Fit",bg=RAISED)
    p.button((x+col+6,y,col,28),("BR_OP","PIN"),"Keep this stencil when you change brush tips",
             "pin","Keep stencil",active=b.get(tip_stack.KEEP,True),bg=RAISED,size=15)
    y += 33
    repeat = stencil_view.repeat(b)
    for j,axis in enumerate(("X","Y")):
        p.button((x+j*54,y,50,28),("BR_OP","TILE_"+axis),"Repeat the stencil along "+axis,
                 label="Tile "+axis,active=bool(repeat&(1<<j)),bg=RAISED)
    p.button((x+108,y,w-108,28),("BR_OP","POSITION"),"Place stencil with handles    S",
             "move","Position",size=15,bg=RAISED)


def header(p,ctx,b,x,y,w):
    p.hit((x,y,w-112,42),("BR_DRAG","MOVE"),"Drag to move brush settings")
    p.icon("grip",x+14,y+21,SUBTLE,15)
    p.text(x+29,y+21,title(b),INK,14,w-142)
    p.button((x+w-110,y+7,36,28),("BR_OP","SAVE"),"Save a brush on this file’s shelf","save",size=16)
    p.button((x+w-73,y+7,30,28),("BR_OP","MORE"),"More brush settings","more")
    p.button((x+w-38,y+7,30,28),("BR_OP","CLOSE"),"Close brush settings    Esc","close",size=16)


def preview(p,ctx,b,x,y,w,h):
    s = state(ctx)
    points = s.get("brush_path",())
    sketch = sample(ctx,b,points)
    p.hit((x,y,w,h),("BR_DRAG","PAD"),"Draw a test stroke here    •    Right-click to reset")
    p.rect(x,y,w,h,FIELD if max(sketch.color)>.35 else drawkit.rgb("9aa3ad"),5)
    p.image(("brush_preview",sketch),x+1,y+1,w-2,h-2)
    if points:
        p.button((x+w-27,y+3,24,23),("BR_OP","RESET"),"Reset the test stroke","undo",bg=RAISED,size=14)
    elif h>65:
        p.text(x+9,y+11,"Test stroke",SUBTLE,10,w-20)


def render(p,ctx,b,dimensions):
    from . import interface
    x,y,w,h,pad = dimensions
    s = state(ctx)
    p.hit((x,y,w,h))
    p.rect(x-3,y-1,w+6,h+7,fade(BG,.44),12)
    p.rect(x-1,y-1,w+2,h+2,LINE,10)
    p.rect(x,y,w,h,PANEL,10)
    header(p,ctx,b,x,y,w)
    x,y,w = x+13,y+43,w-26
    if pad:
        if s.get("brush_tab")!="INK" or not ink_panel.preview(p,ctx,b,x,y,w,pad-7):
            preview(p,ctx,b,x,y,w,pad-7)
        y += pad
    tab = s.get("brush_tab","TIP")
    interface.segments(p,x,y,w,TABS,tab,"BR_TAB",29)
    y += 39
    {"TIP":tip,"MOTION":motion,"STENCIL":stencil,"INK":ink_panel.draw}.get(tab,tip)(p,ctx,b,x,y,w)


def status(p,ctx,mat):
    b = tip_stack.active(ctx)
    if not b or not eligible(ctx) or p.h<290 or p.w<300:
        return
    s = state(ctx)
    if "stencil_edit" in s:
        return
    if "brush_host" in s and area(ctx)==ctx.area and s.get("brush_tab")=="STENCIL":
        return
    muted = ctx.scene.spp_paint.muted_brush==b
    w = min(246,p.w-98)
    x,y = 15 if p.h>574 else 72,p.h-82
    p.rect(x,y,w,30,PANEL,6)
    p.button((x+2,y+2,w-64,26),("BR_OP","STENCIL"),"Manage this stencil","stencil",
             ("Muted   " if muted else "")+stencil_title(b),active=not muted,size=15)
    p.button((x+w-60,y+2,28,26),("TOOL","STENCIL"),"Mute or resume    •    Hold N to bypass",
             "hidden" if muted else "eye",size=15)
    p.button((x+w-30,y+2,28,26),("BR_OP","CLEAR"),"Remove stencil","close",size=15)


def draw(page,ctx,cache):
    s = state(ctx)
    if "brush_host" not in s or area(ctx)!=ctx.area:
        return
    if not eligible(ctx):
        s.pop("brush_host",None)
        return
    dimensions = box(page.w,page.h,s.get("brush_pos"))
    if not dimensions:
        return
    p = drawkit.Page(ctx.region.width,ctx.region.height,page.s,page.hover)
    render(p,ctx,controls.active(ctx),dimensions)
    p.paint(cache,(ctx.region.as_pointer(),"BRUSH"))
    page.hits.extend(p.hits)


def action(ctx,cmd,args,event,hit):
    s = state(ctx)
    if event.type=="RIGHTMOUSE":
        if cmd=="BR_DRAG" and args[0]=="PAD":
            s.pop("brush_path",None)
        elif cmd=="BR_VALUE":
            bpy.ops.spp.brush_value("INVOKE_DEFAULT",key=args[0])
        else:
            close(ctx)
    elif cmd=="BR_TAB":
        s["brush_tab"] = args[0]
    elif cmd=="BR_DRAG":
        bpy.ops.spp.brush_panel_drag("INVOKE_DEFAULT",mode=args[0],bounds=hit.box)
    elif cmd=="BR_VALUE":
        bpy.ops.spp.brush_field("INVOKE_DEFAULT",key=args[0],
                                width=hit.box[2]*max(.6,ctx.preferences.system.ui_scale))
    elif cmd=="BR_FLAG":
        controls.toggle(ctx,args[0])
    elif cmd=="BR_OP":
        op = args[0]
        if op=="SAVE":
            bpy.ops.spp.brush_save("INVOKE_DEFAULT",True)
        elif op=="CLEAR":
            tip_stack.unmount(ctx)
            s["brush_tab"] = "TIP"
        elif op=="PIN":
            b = tip_stack.active(ctx)
            if b:
                b[tip_stack.KEEP] = not b.get(tip_stack.KEEP,True)
        elif op=="FIT":
            bpy.ops.spp.brush_tip(mode="FIT")
        elif op=="POSITION":
            bpy.ops.spp.move_stencil("INVOKE_DEFAULT")
        elif op in {"TILE_X","TILE_Y"}:
            b = tip_stack.active(ctx)
            if b:
                stencil_view.toggle(b,stencil_view.X if op=="TILE_X" else stencil_view.Y)
        elif op=="MORE":
            bpy.ops.spp.brush_popup("INVOKE_DEFAULT")
        elif op=="RESET":
            s.pop("brush_path",None)
        elif op=="CLOSE":
            close(ctx)
        elif op=="STENCIL":
            if not toggle(ctx,"STENCIL"):
                bpy.ops.spp.options("INVOKE_DEFAULT",section="BRUSH")
    deck.refresh(ctx)


class SPP_OT_close_brush(bpy.types.Operator):
    bl_idname = "spp.close_brush"
    bl_label = "Close Brush Settings"
    bl_options = {"INTERNAL"}

    @classmethod
    def poll(cls,ctx):
        return bool(ctx.window and ctx.screen and deck.active(ctx) and "brush_host" in state(ctx))

    def execute(self,ctx):
        close(ctx)
        return {"FINISHED"}


class SPP_OT_brush_panel_drag(bpy.types.Operator):
    bl_idname = "spp.brush_panel_drag"
    bl_label = "Brush Settings"
    bl_options = {"INTERNAL","BLOCKING"}
    mode: StringProperty(options={"SKIP_SAVE"})
    bounds: FloatVectorProperty(size=4,options={"SKIP_SAVE"})

    def point(self,ctx,event):
        return event.mouse_region_x/self.scale,(ctx.region.height-event.mouse_region_y)/self.scale

    def invoke(self,ctx,event):
        if self.mode not in {"MOVE","PAD"} or not eligible(ctx):
            return {"CANCELLED"}
        self.scale = max(.6,ctx.preferences.system.ui_scale)
        self.origin = self.point(ctx,event)
        self.key = "brush_pos" if self.mode=="MOVE" else "brush_path"
        self.previous = state(ctx).get(self.key)
        self.path = []
        self.update(ctx,event)
        ctx.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def update(self,ctx,event):
        s = state(ctx)
        x,y = self.point(ctx,event)
        l,t,w,h = self.bounds
        if self.mode=="MOVE":
            point = (l+x-self.origin[0],t+y-self.origin[1])
            d = box(ctx.region.width/self.scale,ctx.region.height/self.scale,point)
            if d:
                s[self.key] = d[:2]
        else:
            u,v = (x-l)/w,1.-(y-t)/h
            if 0<=u<=1 and 0<=v<=1 and len(self.path)<384:
                if not self.path or math.hypot((self.path[-1][0]-u)*w,(self.path[-1][1]-v)*h)>1.5:
                    self.path.append((u,v))
                    s[self.key] = tuple(self.path)
        ctx.area.tag_redraw()

    def cancel(self,ctx):
        if hasattr(self,"key"):
            s = state(ctx)
            if self.previous is None:
                s.pop(self.key,None)
            else:
                s[self.key] = self.previous
            deck.refresh(ctx)

    def modal(self,ctx,event):
        if event.type in {"ESC","RIGHTMOUSE","WINDOW_DEACTIVATE"} or not eligible(ctx):
            self.cancel(ctx)
            return {"CANCELLED"}
        if event.type=="LEFTMOUSE" and event.value=="RELEASE":
            self.update(ctx,event)
            return {"FINISHED"}
        if event.type=="MOUSEMOVE":
            self.update(ctx,event)
        return {"RUNNING_MODAL"}


CLASSES = (*controls.CLASSES,*ink_panel.CLASSES,SPP_OT_close_brush,SPP_OT_brush_panel_drag)
