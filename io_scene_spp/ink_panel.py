"""Material controls in the right-click brush settings and the layer dock."""
import bpy
import numpy as np
from bpy.props import FloatProperty, StringProperty

from . import deck, graph, material_ink as ink, material_sample as sample, studio
from .drawkit import ACCENT, ACTIVE, BG, FIELD, HOVER, INK, LINE, MUTED, RAISED, SUBTLE, fade


def settings(ctx):
    from . import interaction
    return interaction.state(ctx)


def payload(values):
    return tuple((k,values[k]) for k in sample.KEYS if k in values)


def swatch(data,side=80):
    """Lit preview only. Actual strokes keep the original linear values."""
    from . import finishes
    row = dict(data)
    props = dict(color=np.asarray(row.get("color",(.22,.25,.28)),np.float32)*row.get("ao",1.),
                 rough=row.get("rough",.5),metal=row.get("metal",0.))
    tex = np.zeros((side,side,4),np.float32)
    tex[:,:,:2] = .5
    normal = row.get("normal",(.5,.5,1.))
    y,x = np.mgrid[:side,:side].astype(np.float32)/side-.5
    tex[:,:,0] += (normal[0]-.5)*x+(normal[1]-.5)*y
    if "height" in row:
        tex[:,:,0] += row["height"]*.25*np.clip(2.-10.*np.abs(y-x*.32),0.,1.)
    result = finishes.preview("CANVAS",side,props,tile=tex)
    if "glow" in row:
        light = np.asarray(row["glow"],np.float32)**(1./2.2)
        result[:,:,:3] = np.minimum(result[:,:,3:],result[:,:,:3]+result[:,:,3:]*light)
    return result*(.25+.75*row.get("alpha",1.))


def fields(ctx,mat):
    values,enabled = ink.current(ctx,mat)
    draft = settings(ctx).get("ink_drag")
    if draft:
        k,value = draft
        enabled.add(k)
        values[k] = value
    return values,enabled


def preview(p,ctx,b,x,y,w,h):
    from . import brush_panel, drawkit, material_picker
    mat = studio.material(ctx)
    if not mat or ink.masked(ctx,mat):
        return False
    values,enabled = fields(ctx,mat)
    selected = {key:values[key] for key in enabled}
    s = settings(ctx)
    points = s.get("brush_path",())
    sketch = brush_panel.sample(ctx,b,points)
    col = material_picker.chip("color",selected.get("color",(.27,.31,.34)))[:3]
    sketch = sketch._replace(color=col)
    w -= h+5
    p.hit((x,y,w,h),("BR_DRAG","PAD"),"Try the tip with this base color   •   Right-click clears")
    p.rect(x,y,w,h,FIELD if max(col)>.35 else drawkit.rgb("9aa3ad"),5)
    p.image(("brush_preview",sketch),x+1,y+1,w-2,h-2)
    p.rect(x+w+5,y,h,h,FIELD,5)
    p.image(("ink_ball",payload(selected)),x+w+6,y+1,h-2,h-2)
    p.hit((x+w+5,y,h,h),("BR_INK","PIN"),"Pin this material to the scene")
    return True


def field(p,key,value,on,x,y,w):
    from . import material_picker
    label = ink.LABELS[key]
    name = {"glow":"Glow","alpha":"Opacity"}.get(key,studio.SHORT[key])
    click = p.hit((x,y,25,28),("BR_INK","TOGGLE",key),label+"   •   Shift-click for this channel alone")
    accent = ACCENT if on else MUTED
    p.rect(x,y,25,28,HOVER if click else ACTIVE if on else FIELD,5)
    p.dot(x+12.5,y+14,7,ACCENT if on else SUBTLE)
    if on:
        p.icon("check",x+12.5,y+14,BG,12)
    else:
        p.dot(x+12.5,y+14,5,FIELD)
    x += 28
    w -= 28
    tip = label+"   •   "+("Click to edit" if key in sample.VECTORS else "Drag to adjust or right-click to type")
    over = p.hit((x,y,w,28),("BR_INK","SET",key),tip)
    p.rect(x,y,w,28,HOVER if over else RAISED if on else FIELD,5)
    if key in sample.VECTORS:
        p.rect(x+w-37,y+5,30,18,LINE if not over else ACCENT,4)
        p.rect(x+w-36,y+6,28,16,material_picker.chip(key,value),3)
        space = w-47
    else:
        amount = .5+.5*value if key=="height" else value
        p.rect(x+2,y+2,max(0,(w-4)*amount),24,fade(ACCENT,.19 if on else .065),4)
        text = f"{value:+.2f}" if key=="height" else f"{value:.2f}"
        p.text(x+w-6,y+14,text,INK if on else MUTED,11,36,"RIGHT")
        space = w-50
    p.text(x+7,y+14,name,accent if on else MUTED,11,space)


def draw(p,ctx,b,x,y,w):
    mat = studio.material(ctx)
    if not mat:
        return
    if ink.masked(ctx,mat):
        p.text(x+2,y+14,"Painting grayscale",INK,13,w-4)
        p.text(x+2,y+39,"Pick a shade or switch to layer content.",MUTED,12,w-4)
        p.button((x,y+61,w,29),("PICK",),"Pick a mask value    P","sample","Pick mask value",bg=RAISED)
        p.button((x,y+97,w,29),("BR_INK","CONTENT"),"Select the layer or leave the quick mask",
                 "layers","Return to material",bg=RAISED)
        return
    values,enabled = fields(ctx,mat)
    col = (w-6)*.5
    for index,key in enumerate(sample.KEYS):
        field(p,key,values[key],key in enabled,x+(index%2)*(col+6),y+33*(index//2),col)
    y += 135
    p.button((x,y,83,27),("PICK",),"Sample the visible material    P","sample","Pick",bg=RAISED,size=15)
    p.button((x+88,y,79,27),("BR_INK","ALL"),"Paint all eight channels","layers","All",
             active=len(enabled)==8,bg=RAISED,size=15)
    p.button((x+172,y,w-172,27),("BR_INK","COLOR"),"Use Base Color alone",label="Color only",
             active=enabled=={"color"},bg=RAISED)
    y += 35
    p.button((x,y,61,29),("BR_INK","PIN"),"Keep this brush material in the .blend","pin","Pin",size=14,bg=RAISED)
    rows = ink.pins(ctx.scene)
    pitch = (w-65)/ink.LIMIT
    for i in range(ink.LIMIT):
        left = x+67+pitch*i
        if i<len(rows):
            row = rows[i]
            tip = "Use material   •   Shift replace   •   Right-click remove"
            hover = p.hit((left,y,pitch-3,29),("BR_INK","USE",i),tip)
            p.rect(left,y,pitch-3,29,HOVER if hover else FIELD,5)
            p.image(("ink_ball",payload(row)),left+(pitch-30)/2,y+1,27,27)
        else:
            hover = p.hit((left,y,pitch-3,29),("BR_INK","PIN"),"Pin this brush material")
            p.rect(left,y,pitch-3,29,HOVER if hover else FIELD,5)
            p.icon("plus",left+(pitch-3)*.5,y+14,MUTED if hover else SUBTLE,12)


def command(ctx,args,event,hit):
    from . import brush_panel, targets, tools
    action = args[0]
    if action=="CHIP" and event.type=="RIGHTMOUSE":
        return bpy.ops.spp.options("INVOKE_DEFAULT",section="COLOR")
    if action in {"OPEN","CHIP"}:
        if not brush_panel.toggle(ctx,"INK"):
            bpy.ops.spp.options("INVOKE_DEFAULT",section="LAYER")
        return
    if action=="CONTENT":
        mat = studio.material(ctx)
        if ctx.scene.spp_paint.quick:
            bpy.ops.spp.quick_mask("EXEC_DEFAULT",True,action="EDIT")
        else:
            targets.select(ctx,mat,mat.spp_index,"CONTENT",paint=True)
            if not graph.selected(mat).folder:
                tools.ensure_canvas(ctx,mat)
        deck.refresh(ctx)
        return
    if not ink.available(ctx):
        return
    if action=="USE":
        method = "REMOVE" if event.type=="RIGHTMOUSE" else "PIN" if event.shift else "USE"
        bpy.ops.spp.material_ink("EXEC_DEFAULT",True,action=method,index=args[1])
    elif action=="SET":
        k = args[1]
        if k in sample.VECTORS or event.type=="RIGHTMOUSE":
            bpy.ops.spp.material_ink("INVOKE_DEFAULT",True,key=k,action="SET")
        else:
            bpy.ops.spp.drag_ink("INVOKE_DEFAULT",True,key=k,
                                 width=hit.box[2]*max(.6,ctx.preferences.system.ui_scale))
    else:
        if action=="TOGGLE" and event.shift:
            action = "SOLO"
        bpy.ops.spp.material_ink("EXEC_DEFAULT",True,action=action,key=args[1] if len(args)>1 else "")


class SPP_OT_drag_ink(bpy.types.Operator):
    bl_idname = "spp.drag_ink"
    bl_label = "Brush channel value"
    bl_description = "Drag to set the next material stroke, Shift for precision and Esc to cancel"
    bl_options = {"INTERNAL","UNDO","BLOCKING"}
    key: StringProperty(options={"SKIP_SAVE"})
    width: FloatProperty(options={"SKIP_SAVE"},default=96.,min=1.)

    @classmethod
    def poll(cls,ctx):
        return ink.available(ctx)

    def invoke(self,ctx,event):
        from . import interface
        if self.key not in ink.DEFAULTS or self.key in sample.VECTORS:
            return {"CANCELLED"}
        self.subject = interface.subject(ctx)
        mat = studio.material(ctx)
        self.value = ink.current(ctx,mat)[0][self.key]
        self.last = event.mouse_x
        self.low = -1. if self.key=="height" else 0.
        self.update(ctx,event)
        ctx.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def update(self,ctx,event):
        rate = .1 if event.shift else 1.
        self.value += (event.mouse_x-self.last)*(1.-self.low)*rate/self.width
        self.value = min(1.,max(self.low,self.value))
        self.last = event.mouse_x
        settings(ctx)["ink_drag"] = self.key,self.value
        ctx.area.tag_redraw()

    def cancel(self,ctx):
        settings(ctx).pop("ink_drag",None)
        deck.refresh(ctx)

    def modal(self,ctx,event):
        from . import interface
        if (event.type in {"ESC","RIGHTMOUSE","WINDOW_DEACTIVATE"} or
                not ink.available(ctx) or interface.subject(ctx)!=self.subject):
            self.cancel(ctx)
            return {"CANCELLED"}
        if event.type=="MOUSEMOVE":
            self.update(ctx,event)
        if event.type=="LEFTMOUSE" and event.value=="RELEASE":
            self.update(ctx,event)
            self.cancel(ctx)
            try:
                ink.update(ctx,studio.material(ctx),"SET",self.key,self.value)
            except (RuntimeError,ValueError,TypeError) as exc:
                self.report({"WARNING"},str(exc)[:175])
                return {"CANCELLED"}
            return {"FINISHED"}
        return {"RUNNING_MODAL"}


CLASSES = (ink.SPP_OT_material_ink,SPP_OT_drag_ink)
