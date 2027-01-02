"""Persistent particle tool. Each press and release commits one undoable stroke."""
import time
import traceback

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, FloatVectorProperty, IntProperty
import numpy as np

from . import (deck, drawkit, graph, modes, symmetry, particle_gpu, particle_render, particle_shelf,
               particle_sim as sim, particle_styles as styles, path_surface, region_paint,
               region_tool, studio)

CANVAS = region_tool.CANVAS
ERRORS = region_tool.ERRORS
RUN = {"RUNNING_MODAL"}


def changed(_,ctx):
    if ctx and ctx.screen:
        deck.refresh(ctx)


def choose(options,cfg):
    for key in styles.RANGE:
        setattr(options,key,cfg[key])


def reset(self,ctx):
    choose(self,styles.settings(self.kind))
    changed(self,ctx)


class SPP_ParticleOptions(bpy.types.PropertyGroup):
    kind: EnumProperty(name="Physics",items=[(k,v,"Surface particles") for k,v in styles.NAMES.items()],
                       default="DRIP",update=reset)
    scale: FloatProperty(name="Size",default=1.,min=.04,max=4.,soft_max=2.,update=changed)
    count: IntProperty(name="Density",default=10,min=1,max=96,update=changed)
    width: FloatProperty(name="Trail width",min=.0001,max=.09,precision=4,step=.1,default=.008,update=changed)
    spread: FloatProperty(name="Spread",min=0,max=.7,precision=3,default=.06,update=changed)
    travel: FloatProperty(name="Travel",min=.003,max=1.,default=.2,update=changed)
    gravity: FloatProperty(name="Gravity",min=-3.,max=3.,default=1.,update=changed)
    turbulence: FloatProperty(name="Turbulence",min=0.,max=4.,default=.22,update=changed)
    wind_x: FloatProperty(name="Wind X",min=-3.,max=3.,update=changed)
    wind_y: FloatProperty(name="Wind Y",min=-3.,max=3.,update=changed)
    softness: FloatProperty(name="Softness",min=0.,max=1.,default=.24,subtype="FACTOR",update=changed)
    fade: FloatProperty(name="Taper",min=0.,max=1.,default=.85,subtype="FACTOR",update=changed)
    flow: FloatProperty(name="Flow",min=0.,max=1.,default=1.,subtype="FACTOR",update=changed)
    speed: FloatProperty(name="Preview speed",min=.1,max=5.,default=1.,update=changed)
    seed: IntProperty(name="Seed",min=0,max=1073741823,update=changed)
    vary: BoolProperty(name="Vary each stroke",default=True,update=changed)
    pen: BoolProperty(name="Use pen pressure",default=True,update=changed)
    color: FloatVectorProperty(name="Color",subtype="COLOR",size=3,min=0.,max=1.,
                               default=(.48,.74,1.),update=changed)
    value: FloatProperty(name="Grayscale",min=0.,max=1.,default=1.,subtype="FACTOR",update=changed)
    erase: BoolProperty(name="Erase",default=False,update=changed)
    blend: EnumProperty(name="Blend",items=graph.MODES+modes.EXTRA,update=changed)


def values(options):
    return styles.settings(options.kind,**{key:getattr(options,key) for key in styles.RANGE})


def active(ctx):
    if ctx.window and ctx.screen and ctx.mode in {"OBJECT","PAINT_TEXTURE"} and deck.active(ctx):
        from . import interaction
        return interaction.state(ctx).get("particles")


def stop(ctx):
    if ctx.window and ctx.screen:
        from . import interaction
        s = interaction.state(ctx).pop("particles",None)
        if s:
            wm = ctx.window_manager
            if wm.spp_brush_category=="PHYSICS" and s.filter and not wm.spp_brush_search:
                wm.spp_brush_category,wm.spp_brush_search = s.filter
            region_tool.sync_cursors()
            deck.refresh(ctx)


def begin(ctx,kind="",brush=None,show=True):
    from . import interaction, pattern_transform, brush_panel
    if not deck.active(ctx):
        raise ValueError("Open the Painter workspace to use particle physics")
    mat = studio.material(ctx)
    if not mat or not ctx.active_object.data.uv_layers.active:
        raise ValueError("Choose a texture set with a UV map")
    target = region_paint.resolve(ctx,mat)
    opt = ctx.window_manager.spp_particles
    if brush:
        cfg = particle_shelf.local(brush)
        opt.kind = cfg["kind"]
        choose(opt,cfg)
    elif kind:
        if kind not in styles.NAMES:
            raise ValueError("Choose a particle effect")
        opt.kind = kind
    if not opt.is_property_set("color") and ctx.mode=="PAINT_TEXTURE" and not target.gray:
        opt.color = tuple(region_paint.brush(ctx).color)
    if target.gray and not active(ctx):
        opt.value = 0. if target.image and target.image.get("spp_white_mask",False) else 1.
    region_tool.stop(ctx)
    pattern_transform.stop(ctx)
    brush_panel.close(ctx)
    data = interaction.state(ctx)
    prior = active(ctx)
    session = prior or Session()
    session.brush = brush.session_uid if brush else None
    session.message = ""
    session.serial = 0
    data["particles"] = session
    if show:
        session.open_shelf(ctx)
    region_tool.sync_cursors()
    deck.refresh(ctx)
    return session


def invert(ctx):
    opt = ctx.window_manager.spp_particles
    target = region_paint.resolve(ctx,studio.material(ctx))
    if target.gray:
        opt.value = 1.-opt.value
    elif target.alpha:
        opt.erase = not opt.erase
    else:
        opt.color = tuple(1.-v for v in opt.color)


class Session:
    def __init__(self):
        self.gesture = self.key = self.domain = self.pointer = self.brush = self.filter = None
        self.message = ""
        self.serial = 0

    def reset(self):
        self.key = self.pointer = self.domain = None

    def ensure(self,ctx):
        key = region_tool.identity(ctx)
        if self.key!=key:
            self.domain = sim.Domain(path_surface.capture(ctx))
            self.key = key
        return self.domain

    def open_shelf(self,ctx):
        from . import interaction
        data = interaction.state(ctx)
        data["tab"] = "BRUSH"
        data.pop(("view","BRUSH"),None)
        data.pop("finder",None)
        if ctx.window_manager.spp_brush_category!="PHYSICS":
            self.filter = ctx.window_manager.spp_brush_category,ctx.window_manager.spp_brush_search
        ctx.window_manager.spp_brush_search = ""
        ctx.window_manager.spp_brush_category = "PHYSICS"
        data["shelf_BRUSH"] = 0


def current_target(ctx,mat):
    target = region_paint.resolve(ctx,mat)
    return (mat.spp_index,mat.spp_target,mat.spp_layer_channel,target.node,
            target.image.session_uid if target.image else 0,target.size(mat))


class Stroke:
    def __init__(self,ctx,session,event):
        self.region = ctx.region.as_pointer()
        self.key = region_tool.identity(ctx)
        self.target = current_target(ctx,studio.material(ctx))
        self.domain = session.ensure(ctx)
        opt = ctx.window_manager.spp_particles
        target = region_paint.resolve(ctx,studio.material(ctx))
        self.cfg = values(opt)
        self.seed = opt.seed+(session.serial if opt.vary else 0)*421
        self.scale = opt.scale
        self.mirror = symmetry.active(ctx)
        self.pen = opt.pen
        self.blend = opt.blend
        self.value = opt.value if not event.shift else 1.-opt.value
        self.color = (self.value,)*3 if target.gray else tuple(opt.color)
        self.erase = bool(not target.gray and target.alpha and (opt.erase!=event.shift))
        self.flow = opt.flow
        if self.flow<=0:
            raise ValueError("Raise Flow to paint")
        rgb = (1.,.23,.09) if self.erase else drawkit.srgb(self.color)[:3]
        self.tint = (*rgb,.94*self.flow)
        self.last = self.last_xy = self.last_part = self.last_pressure = None
        self.step = self.scale*max(.008,.64*self.cfg["spread"],self.cfg["travel"]*.25)
        self.shader = None
        self.accelerate = not bpy.app.background
        self.marks,self.pending = [],[]
        self.preview = particle_gpu.Preview()
        self.count = self.version = 0
        w,h = self.target[-1]
        fac = min(1.,960./max(w,h))
        self.size = max(1,round(w*fac)),max(1,round(h*fac))
        self.mask = np.zeros(self.size[::-1],np.float32)
        self.limit = np.ones_like(self.mask)
        region_paint.restrict(ctx,studio.material(ctx),target,self.limit)
        self.last_preview = 0.
        self.span = .46/opt.speed
        self.deposit(ctx,event)

    def deposit(self,ctx,event):
        mesh = self.domain.mesh
        xy = np.asarray(region_tool.coords(event),dtype=float)
        pressure = event.pressure if self.pen and event.is_tablet else 1.
        pt = mesh.pick(ctx,tuple(xy))
        if pt is None:
            if not self.marks:
                raise ValueError("Click on this texture set in the active UV tile")
            self.last = None
            return
        if self.last is not None and mesh.part[pt.face]==self.last_part:
            distance = np.linalg.norm(mesh.position(pt)-self.last)
            if distance<self.step:
                return
            # Fast drags may yield only the endpoints of a long sweep. Pick
            # visible intermediate positions instead of painting through gaps.
            steps = min(6,int(distance/self.step))
            if steps>1:
                previous,p0 = self.last_xy,self.last_pressure
                for j in range(1,steps):
                    pct = j/steps
                    sample = previous+(xy-previous)*pct
                    spot = mesh.pick(ctx,tuple(sample),self.last_part)
                    if spot is None:
                        self.last = None
                        break
                    if np.linalg.norm(mesh.position(spot)-self.last)>=self.step*.9:
                        self.emit(spot,sample,p0+(pressure-p0)*pct)
        self.emit(pt,xy,pressure)

    def emit(self,pt,xy,pressure):
        mesh = self.domain.mesh
        co = mesh.position(pt)
        part = mesh.part[pt.face]
        direction = co-self.last if self.last is not None and part==self.last_part else None
        simbrush = sim.Simulation(self.domain,self.cfg,self.scale,self.seed+len(self.marks)*1009,pressure)
        values = simbrush.launch(pt,direction)
        if self.mirror:
            values = sim.mirrored(self.domain,values,self.mirror)
        if self.count+len(values)>sim.MAX_SEGMENTS or len(self.marks)>=128:
            raise ValueError("This stroke is full. Release and continue with a new stroke")
        self.count += len(values)
        self.marks.append(values)
        self.pending.append((time.monotonic(),values))
        self.last,self.last_xy,self.last_part,self.last_pressure = co,xy,part,pressure

    def advance(self):
        now = time.monotonic()
        if now-self.last_preview<.021:
            return False
        self.last_preview = now
        added,next_parts = [],[]
        for start,marks in self.pending:
            draw = marks.time<=min(1.,.11+(now-start)/self.span)
            if draw.any():
                added.append(marks.select(draw))
            if not draw.all():
                next_parts.append((start,marks.select(~draw)))
        self.pending = next_parts
        if added:
            marks = sim.merge(added)
            ink = None
            if self.accelerate:
                try:
                    if self.shader is None:
                        self.shader = particle_gpu.make_shader()
                    ink = particle_gpu.bake(self.domain,marks,self.size,self.cfg["softness"],
                                            self.shader,partial=True)
                except (AttributeError,ImportError,RuntimeError,TypeError,ValueError,MemoryError):
                    self.accelerate = False
            if ink is None:
                ink = particle_render.cpu(self.domain,marks,self.size,self.cfg["softness"])
            np.maximum(self.mask,ink*self.limit,out=self.mask)
            self.version += 1
            return True

    def commit(self,ctx):
        mat = studio.material(ctx)
        if region_tool.identity(ctx)!=self.key or current_target(ctx,mat)!=self.target:
            raise ValueError("The selected surface or paint target changed")
        target = region_paint.resolve(ctx,mat)
        mask = particle_render.coverage(self.domain,sim.merge(self.marks),
                                        target.size(mat),self.cfg["softness"])
        return region_paint.deposit(ctx,mat,target,mask,self.color,self.flow,self.blend,self.erase,
                                    styles.NAMES[self.cfg["kind"]])


def overlay(ctx):
    s = active(ctx)
    g = s and s.gesture
    if g and g.version:
        g.preview.draw(ctx,g.domain.mesh,g.mask,g.version,g.tint)


def hover(ctx,event,blocked):
    s = active(ctx)
    if not s or s.gesture:
        return
    s.pointer = None
    if not blocked and ctx.area.type in CANVAS:
        s.pointer = ctx.region.as_pointer(),region_tool.coords(event)
    if ctx.area.type in CANVAS:
        ctx.area.tag_redraw()


class SPP_OT_particle_stroke(bpy.types.Operator):
    bl_idname = "spp.particle_stroke"
    bl_label = "Paint particles"
    bl_options = {"INTERNAL","BLOCKING","UNDO"}

    @classmethod
    def poll(cls,ctx):
        return bool(active(ctx) and ctx.area and ctx.area.type in CANVAS and ctx.region.type=="WINDOW")

    def invoke(self,ctx,event):
        self.session = s = active(ctx)
        self.timer = None
        s.message = ""
        try:
            s.gesture = Stroke(ctx,s,event)
            s.gesture.advance()
            self.timer = ctx.window_manager.event_timer_add(.035,window=ctx.window)
            ctx.window_manager.modal_handler_add(self)
            deck.refresh(ctx)
            return RUN
        except ERRORS as exc:
            return self.finish(ctx,False,str(exc))

    def finish(self,ctx,applied=False,message=""):
        if self.timer is not None:
            ctx.window_manager.event_timer_remove(self.timer)
            self.timer = None
        s = self.session
        s.gesture = None
        if applied:
            s.serial += 1
        s.message = message
        if ctx.window and ctx.screen:
            deck.refresh(ctx)
        return {"FINISHED"} if applied else {"CANCELLED"}

    def cancel(self,ctx):
        self.finish(ctx)

    def modal(self,ctx,event):
        s,g = self.session,self.session.gesture
        try:
            if (event.type in {"ESC","RIGHTMOUSE","WINDOW_DEACTIVATE"} or not g or active(ctx)!=s
                    or not ctx.region or ctx.region.as_pointer()!=g.region or not s.key):
                return self.finish(ctx)
            if event.type=="LEFTMOUSE" and event.value=="RELEASE":
                g.commit(ctx)
                return self.finish(ctx,True,s.message)
            if event.type=="MOUSEMOVE":
                if g.count<sim.MAX_SEGMENTS:
                    try:
                        g.deposit(ctx,event)
                    except ValueError as exc:
                        s.message = str(exc)
                        g.count = sim.MAX_SEGMENTS
                s.pointer = g.region,region_tool.coords(event)
                ctx.area.tag_redraw()
            elif event.type=="TIMER" and g.advance():
                deck.refresh(ctx)
            return RUN
        except ERRORS as exc:
            return self.finish(ctx,False,str(exc))
        except Exception as exc:
            traceback.print_exc()
            return self.finish(ctx,False,str(exc)[:140])
