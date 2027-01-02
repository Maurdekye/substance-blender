"""Carry an asset across studio regions. Commit one undoable action on release."""
import math

import bpy

from . import deck, drawkit, drop, palette, projection, stamp_preview, studio, uv_stamps, workspace


def region_at(ctx,event):
    for area in ctx.screen.areas:
        if not deck.kind(area):
            continue
        for r in area.regions:
            if (r.type=="WINDOW" and r.x<=event.mouse_x<r.x+r.width and
                    r.y<=event.mouse_y<r.y+r.height):
                return area,r,(event.mouse_x-r.x,event.mouse_y-r.y)
    return None,None,None


def dock_target(data,r,xy):
    scale = data.get("scale",1.)
    hit = drawkit.pick(data.get("hits",()),xy[0]/scale,(r.height-xy[1])/scale)
    if hit and hit.action:
        key,*args = hit.action
        if key=="SET" and args[0]=="SELECT":
            return {"slot":args[1]}
        if key=="EFFECT":
            return {"effect":args[0]}
        if key=="ROW":
            return {"row":args[0]}
        if key=="TARGET":
            return {"row":args[0],"part":args[1]}
    raise ValueError("Drop on a texture set or a layer")


class Carry:
    def __init__(self,ctx,event,hit):
        from . import interaction,interface
        self.state = interaction.state(ctx)
        self.origin = event.mouse_x,event.mouse_y
        self.subject = interface.subject(ctx)
        self.button = hit
        self.active = False
        self.dest = self.area = self.canvas = self.region = self.box = None
        self.image = self.preview = self.flat = self.model = self.split = None
        self.xy = (0,0)
        self.error = ""
        self.factor = 1.
        card = next(((name,chip) for name,chip,action,*_ in
            palette.entries(ctx,self.state,self.state.get("tab","SURFACE")) if action==hit.action),None)
        if not card:
            raise ValueError("This card has changed. Choose it again")
        self.title,self.chip = card
        if hit.action[0]=="ASSET":
            self.tab,self.key = hit.action[1:]
        else:
            self.key = hit.action[1]
            self.tab = "SMART_SURFACE" if self.key.startswith("smart:") else "SURFACE"
        mat = studio.material(ctx)
        self.width,self.depth,self.angle = mat.spp_width,mat.spp_depth,mat.spp_angle

    def finish(self,ctx):
        if self.active and ctx.window:
            ctx.window.cursor_modal_restore()
        self.state.pop("carry",None)
        self.preview = self.image = self.flat = self.split = self.dest = self.canvas = None
        self.active = False
        deck.refresh(ctx)

    def update(self,ctx,event):
        from . import interaction
        self.dest = self.box = self.canvas = None
        self.error = ""
        self.area,self.region,self.xy = region_at(ctx,event)
        area,r,xy = self.area,self.region,self.xy
        if not area:
            return
        try:
            role = deck.kind(area)
            if role==deck.SHELF:
                if self.tab.startswith("IMAGE"):
                    raise ValueError("Drag to the model or UVs")
                raise ValueError("Drag to the model, a set or a layer")
            if role==deck.DOCK:
                with workspace.override(ctx,area):
                    data = interaction.region(ctx)
                    if data.get("subject")!=self.subject:
                        raise ValueError("Choose a visible layer")
                    kwargs = dock_target(data,r,xy)
                self.canvas = interaction.main(ctx)
            else:
                if interaction.blocked(ctx,r,*xy):
                    raise ValueError("Move off the controls")
                self.canvas = area
                kwargs = {"xy":xy}
            if self.canvas is None:
                raise ValueError("Open the model or UVs first")
            with workspace.override(ctx,self.canvas):
                dest = drop.resolve(ctx,self.tab,masked=event.ctrl,**kwargs)
                if self.tab.startswith("IMAGE"):
                    if self.image is None:
                        self.image = drop.graphic(studio.material(ctx),self.tab,self.key,256)
                    self.box = drop.frame(ctx,dest,self.image,self.width*self.factor,self.depth,self.angle)
                    identity = (dest.obj.session_uid,dest.slot,dest.mode)
                    if identity!=self.model:
                        self.model,self.split = identity,stamp_preview.Preview()
                        self.preview = stamp_preview.Preview()
                    if dest.mode=="UV_DECAL" and not self.flat:
                        self.flat = uv_stamps.Preview()
                self.dest = dest
        except ValueError as exc:
            self.error = str(exc)

    def drop(self,ctx):
        dest,area = self.dest,self.canvas
        self.finish(ctx)
        if dest and area:
            with workspace.override(ctx,area):
                result = bpy.ops.spp.drop("EXEC_DEFAULT",True,tab=self.tab,key=self.key,part=dest.part,
                    xy=dest.xy if dest.xy is not None else (-1,-1),slot=dest.slot,row=dest.row,
                    masked=dest.mode in {"MASKED","MASK_REPLACE"},effect=dest.effect,
                    uid=str(dest.mat.session_uid),width=self.width*self.factor,
                    depth=self.depth,angle=self.angle)
                if result=={"FINISHED"}:
                    from . import favorites
                    favorites.remember(self.state,self.button.action)
        deck.refresh(ctx)

    def modal(self,ctx,event):
        from . import interaction,interface
        if (event.type in {"ESC","WINDOW_DEACTIVATE","RIGHTMOUSE"} or not interaction.supported(ctx)
                or self.subject!=interface.subject(ctx)):
            self.finish(ctx)
            return {"CANCELLED"}
        release = event.type=="LEFTMOUSE" and event.value=="RELEASE"
        if not self.active and (event.type=="MOUSEMOVE" or release):
            dx,dy = event.mouse_x-self.origin[0],event.mouse_y-self.origin[1]
            if dx*dx+dy*dy > (5*ctx.preferences.system.ui_scale)**2:
                self.active = True
                self.state["carry"] = self
                ctx.window.cursor_modal_set("CROSSHAIR" if self.tab.startswith("IMAGE") else "HAND")
        wheel = event.type in {"WHEELUPMOUSE","WHEELDOWNMOUSE"}
        modifier = self.tab in {"SURFACE","SMART_SURFACE","MASK"} and event.type in {"LEFT_CTRL","RIGHT_CTRL"}
        if self.active and (event.type=="MOUSEMOVE" or wheel or release or modifier):
            if wheel and self.tab.startswith("IMAGE"):
                self.factor,self.depth,self.angle = projection.wheel(event,self.factor,self.depth,self.angle)
            self.update(ctx,event)
            deck.refresh(ctx)
        if release:
            if self.active:
                self.drop(ctx)
            else:
                self.finish(ctx)
                interaction.command(ctx,self.button.action,event,self.button)
                deck.refresh(ctx)
            return {"FINISHED"}
        return {"RUNNING_MODAL"}


def begin(op,ctx,event,hit):
    if (deck.kind(ctx.area)!=deck.SHELF or event.type!="LEFTMOUSE" or event.value!="PRESS" or
            event.shift or event.alt or (event.ctrl and hit.action[0]!="FINISH" and hit.action[:2]!=("ASSET","MASK"))
            or event.oskey or hit.action[0] not in {"FINISH","ASSET"}
            or not studio.material(ctx) or ctx.mode not in {"OBJECT","PAINT_TEXTURE"}):
        return False
    op.carry = Carry(ctx,event,hit)
    ctx.window_manager.modal_handler_add(op)
    return True


def model():
    from . import interaction
    ctx = bpy.context
    if not deck.active(ctx):
        return
    item = interaction.state(ctx).get("carry")
    if item and item.dest and item.box:
        d = item.dest
        if item.area==ctx.area and d.mode=="DECAL":
            item.preview.draw(ctx,d.obj,item.image,item.box,"DECAL",d.mat.spp_project_faces,slot=d.slot)
        elif d.mode=="UV_DECAL":
            item.split.draw(ctx,d.obj,item.image,item.box,"UV_DECAL","BOTH",slot=d.slot)


def uv(ctx,item):
    if not item or not item.dest or not item.box or ctx.area.type!="IMAGE_EDITOR":
        return
    d = item.dest
    if d.mode=="UV_DECAL" and item.area==ctx.area:
        item.flat.draw(ctx.region,item.image,item.box)
    elif d.mode=="DECAL" and d.obj==ctx.active_object and d.slot==d.obj.active_material_index:
        from . import sheet
        if sheet.enabled(ctx):
            item.split.draw(ctx,d.obj,item.image,item.box,"DECAL",d.mat.spp_project_faces,slot=d.slot)


def badge(ctx,item,cache):
    """Draw a floating thumbnail and the exact destination without covering the pointer."""
    if not item or item.region!=ctx.region:
        return
    r = ctx.region
    p = drawkit.Page(r.width,r.height,ctx.preferences.system.ui_scale)
    x,y = item.xy[0]/p.s,(r.height-item.xy[1])/p.s
    if p.w<140 or p.h<70:
        return
    target = item.dest
    message = target.label if target else item.error
    image = item.tab.startswith("IMAGE") and target
    title = item.title
    if image:
        title += f"   {item.factor*item.width:.0%}   {round(math.degrees(item.angle))}°"
    width = min(294,p.w-16,max(204,62+max(drawkit.measure(t[:128],round(12*p.s))/p.s
                    for t in (title,message))))
    high = 52
    left = min(p.w-8-width,max(8,x+23 if x+width+33<=p.w else x-width-23))
    top = min(p.h-8-high,max(8,y+20 if y+high+28<p.h else y-high-20))
    if image:
        top = 53 if y>p.h/2 else p.h-114
        left = (p.w-width)*.5 if p.w<800 else p.w-width-55
    color = drawkit.ACCENT if target else drawkit.MUTED if deck.kind(ctx.area)==deck.SHELF else drawkit.ALERT
    p.rect(left-2,top,width+4,high+4,(0,0,0,.27),10)
    p.rect(left,top,width,high,drawkit.ACTIVE if target else drawkit.LINE,8)
    p.rect(left+1,top+1,width-2,high-2,drawkit.BG,7)
    if item.chip:
        p.image(item.chip,left+8,top+8,36,36)
    else:
        p.icon("image",left+26,top+26,drawkit.MUTED,22)
    p.text(left+52,top+16,title,drawkit.INK,13,width-60)
    p.text(left+52,top+35,message,color,12,width-60)
    if image and p.w>312 and p.h>200:
        help_text = "Wheel size   •   Shift wheel rotate   •   Esc cancel"
        y = top+high+4 if top<p.h/2 else top-28
        center = left+width*.5
        p.rect(center-151,y,302,24,drawkit.FIELD,5)
        p.text(center,y+12,help_text,drawkit.MUTED,12,288,"CENTER")
    p.paint(cache,-r.as_pointer())
