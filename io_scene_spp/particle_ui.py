"""Interaction and compact controls for the physical brush mode."""
import bpy
from bpy.props import FloatProperty, StringProperty

from . import (deck, drawkit, particle_styles as styles, particle_tool as tool,
               region_paint, studio)
from .drawkit import ACCENT, ALERT, FIELD, HOVER, INK, LINE, MUTED, PANEL, RAISED, fade

SLIDERS = {
    "scale": ("Size",.04,2.2,lambda v:f"{round(v*100)}%"),
    "flow": ("Flow",0,1.,lambda v:f"{round(v*100)}%"),
    "travel": ("Travel",.003,.55,lambda v:f"{100*v:.1f}%"),
    "count": ("Density",1,96,lambda v:str(int(v))),
    "gravity": ("Gravity",-2.,2.,lambda v:f"{v:.2f}"),
    "turbulence": ("Turbulence",0.,4.,lambda v:f"{v:.2f}"),
    "spread": ("Spread",0.,.45,lambda v:f"{100*v:.1f}%"),
}


def current(ctx):
    try:
        return region_paint.resolve(ctx,studio.material(ctx))
    except tool.ERRORS:
        return None


def command(ctx,args,event,hit):
    opt = ctx.window_manager.spp_particles
    s = tool.active(ctx)
    key = args[0]
    if key=="PICK":
        tool.begin(ctx,args[1],show=False)
    elif key=="TOGGLE" and event.type!="RIGHTMOUSE":
        if s:
            tool.stop(ctx)
        else:
            tool.begin(ctx)
    elif key=="OPTIONS" or event.type=="RIGHTMOUSE":
        bpy.ops.spp.physics_settings("INVOKE_DEFAULT")
    elif not s:
        return
    elif key=="TUNE":
        return bpy.ops.spp.physics_adjust("INVOKE_DEFAULT",key=args[1],width=hit.box[2])
    elif key=="SHELF":
        s.open_shelf(ctx)
    elif key=="NEXT":
        keys = list(styles.NAMES)
        tool.begin(ctx,keys[(keys.index(opt.kind)+args[1])%len(keys)],show=False)
    elif key=="INVERT":
        tool.invert(ctx)
    elif key=="MIRROR":
        paint = ctx.tool_settings.image_paint
        paint.use_symmetry_x = not paint.use_symmetry_x
    elif key=="SEED":
        opt.seed = (opt.seed+1)%1073741824
        s.serial = 0
    elif key=="EXIT":
        tool.stop(ctx)
    deck.refresh(ctx)


def slider(p,x,y,w,opt,key):
    label,lo,hi,fmt = SLIDERS[key]
    v = getattr(opt,key)
    amount = max(0.,min(1.,(v-lo)/(hi-lo)))
    over = p.hit((x,y,w,28),("PHYSICS","TUNE",key),"Drag to adjust "+label.lower()+"   •   Shift for fine control")
    p.rect(x,y,w,28,HOVER if over else FIELD,4)
    stop = max(1.,(w-2)*amount)
    p.rect(x+1,y+1,stop,26,fade(ACCENT,.095),3)
    p.rect(x+1,y+26,stop,1.4,ACCENT,.5)
    if w>92:
        p.text(x+8,y+14,label,MUTED,12,w-56)
    p.text(x+w-7,y+14,fmt(v),INK,12,min(55,w-14),"RIGHT")


def brush_color(p,ctx,opt,t,x,y):
    gray = bool(t and t.gray)
    erase = bool(t and t.alpha and opt.erase and not gray)
    color = (opt.value,)*3 if gray else opt.color
    p.button((x,y,34,28),("PHYSICS","INVERT" if gray else "OPTIONS"),
             "Reverse ink    X" if gray else "Choose particle color","erase" if erase else "",bg=RAISED)
    if not erase:
        p.rect(x+5,y+5,24,18,drawkit.srgb(color),4)


def strip(p,ctx,start,right):
    opt = ctx.window_manager.spp_particles
    t = current(ctx)
    x = start
    if right-x<44:
        return
    size = min(151,right-x-5)
    p.button((x,8,size,28),("PHYSICS","OPTIONS"),"Particle settings    Right-click","particles",
             styles.NAMES[opt.kind] if size>66 else "",bg=RAISED,fg=ACCENT)
    x += size+7
    if right-x>=42:
        brush_color(p,ctx,opt,t,x,8)
        x += 42
    for key in ("scale","flow","count"):
        if right-x<85:
            return
        w = min(125,right-x-4)
        slider(p,x,8,w,opt,key)
        x += w+8
    if right-x>=32:
        p.button((x,8,31,28),("PHYSICS","MIRROR"),"Mirror X    L","mirror",
                 active=ctx.tool_settings.image_paint.use_symmetry_x)


def dock(p,ctx,top):
    t = current(ctx)
    opt = ctx.window_manager.spp_particles
    w = p.w
    h = p.h-top-40
    if h<40:
        return
    y = top+7
    p.icon("particles",23,y+14,ACCENT,19)
    p.text(40,y+14,"Particles",INK,15,w-145)
    p.button((w-91,y,42,28),("PHYSICS","OPTIONS"),"Particle settings","adjust",bg=RAISED)
    p.button((w-44,y,32,28),("PHYSICS","EXIT"),"Back to the previous tool    Esc","close")
    if h<83:
        return
    y += 35
    p.button((13,y,26,28),("PHYSICS","NEXT",-1),"Previous effect","left",bg=RAISED)
    p.button((41,y,w-82,28),("PHYSICS","SHELF"),"Show particle brushes","grid",styles.NAMES[opt.kind],bg=RAISED)
    p.button((w-39,y,26,28),("PHYSICS","NEXT",1),"Next effect","right",bg=RAISED)
    y += 36
    if h<120:
        return
    brush_color(p,ctx,opt,t,14,y)
    p.text(56,y+14,t.label if t else "Choose a paint target",MUTED,12,w-150)
    p.button((w-89,y,36,28),("PHYSICS","INVERT"),"Reverse ink    X",
             "swap" if not t or t.gray else "erase",active=bool(t and not t.gray and t.alpha and opt.erase),bg=FIELD)
    p.button((w-49,y,36,28),("PHYSICS","MIRROR"),"Mirror X    L","mirror",
             active=ctx.tool_settings.image_paint.use_symmetry_x,bg=FIELD)
    y += 36
    for left,right in (("scale","flow"),("count","travel"),("gravity","spread")):
        if y+29>top+h:
            return
        half = (w-34)*.5
        slider(p,13,y,half,opt,left)
        slider(p,21+half,y,half,opt,right)
        y += 35
    if y+28<=top+h:
        slider(p,13,y,w-126,opt,"turbulence")
        p.button((w-105,y,92,28),("PHYSICS","SEED"),"Change the particle seed","reroll","New seed",bg=RAISED)


def status(p,ctx,s,room):
    if s.pointer and s.pointer[0]==ctx.region.as_pointer():
        x,y = s.pointer[1]
        x,y = x/p.s,(p.pixels-y)/p.s
        if 50<y<p.h-12:
            p.dot(x,y,4,(0.,0.,0.,.42))
            p.dot(x,y,2,ACCENT)
            p.icon("particle_ring",x,y,ACCENT,26)
    if p.h>218 and room>=100:
        msg = s.message or ("Release to paint   •   Esc cancels" if s.gesture else
                            "Press or drag   •   Right-click settings   •   Esc exits")
        w = min(room,drawkit.measure(msg,12)+28)
        p.rect(15,p.h-43,w,28,fade(PANEL,.95),6)
        p.text(27,p.h-29,msg,ALERT if s.message else INK,12,w-23)


class SPP_OT_physics_settings(bpy.types.Operator):
    bl_idname = "spp.physics_settings"
    bl_label = "Particle Brush"
    bl_description = "Adjust motion, force, trail and ink for the surface simulation"
    bl_options = {"INTERNAL"}

    def invoke(self,ctx,event):
        return ctx.window_manager.invoke_popup(self,width=346)

    def draw(self,ctx):
        layout = self.layout
        opt = ctx.window_manager.spp_particles
        t = current(ctx)
        layout.use_property_split = True
        layout.use_property_decorate = False
        layout.prop(opt,"kind")
        if t and t.gray:
            layout.prop(opt,"value",slider=True)
        else:
            layout.prop(opt,"color")
            if t and t.alpha:
                layout.prop(opt,"erase")
        for key in ("scale","flow","blend","count","width","spread","travel","fade","softness"):
            layout.prop(opt,key,slider=key!="blend")
        layout.separator()
        for key in ("turbulence","gravity","wind_x","wind_y","speed"):
            layout.prop(opt,key,slider=True)
        layout.prop(opt,"seed")
        layout.prop(opt,"vary")
        layout.prop(opt,"pen")
        layout.prop(ctx.tool_settings.image_paint,"use_symmetry_x",text="Mirror X")

    def execute(self,ctx):
        return {"FINISHED"}


class SPP_OT_physics_adjust(bpy.types.Operator):
    bl_idname = "spp.physics_adjust"
    bl_label = "Adjust Particle Brush"
    bl_options = {"INTERNAL","BLOCKING"}
    key: StringProperty(options={"SKIP_SAVE"})
    width: FloatProperty(default=120,min=1.,options={"SKIP_SAVE"})

    def invoke(self,ctx,event):
        if self.key not in SLIDERS:
            return {"CANCELLED"}
        self.start = event.mouse_x
        self.value = getattr(ctx.window_manager.spp_particles,self.key)
        ctx.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def modal(self,ctx,event):
        opt = ctx.window_manager.spp_particles
        if event.type in {"ESC","RIGHTMOUSE","WINDOW_DEACTIVATE"}:
            setattr(opt,self.key,self.value)
            return {"CANCELLED"}
        if event.type=="MOUSEMOVE":
            _,lo,hi,_ = SLIDERS[self.key]
            dx = (event.mouse_x-self.start)/max(40.,self.width*ctx.preferences.system.ui_scale)
            value = self.value+dx*(hi-lo)*(.1 if event.shift else 1.)
            setattr(opt,self.key,round(value) if self.key=="count" else value)
        if event.type=="LEFTMOUSE" and event.value=="RELEASE":
            return {"FINISHED"}
        return {"RUNNING_MODAL"}


class SPP_OT_particle_exit(bpy.types.Operator):
    bl_idname = "spp.particle_exit"
    bl_label = "Finish particle painting"
    bl_options = {"INTERNAL"}

    @classmethod
    def poll(cls,ctx):
        return bool(tool.active(ctx))

    def execute(self,ctx):
        tool.stop(ctx)
        return {"FINISHED"}


CLASSES = (tool.SPP_ParticleOptions,tool.SPP_OT_particle_stroke,SPP_OT_physics_settings,
           SPP_OT_physics_adjust,SPP_OT_particle_exit)
