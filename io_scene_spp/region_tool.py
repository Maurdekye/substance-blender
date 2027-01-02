"""Persistent Polygon Fill. Only a pressed gesture owns an operator and undo step."""
import bpy
import numpy as np
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, EnumProperty, FloatProperty, PointerProperty

from . import deck, graph, modes, region_gpu, region_mesh, region_paint, studio, symmetry

KINDS = (
    ("TRIANGLE","Triangle","Fill individual triangles"),
    ("POLYGON","Polygon","Use each original polygon, including restored source quads"),
    ("MESH","Mesh","Fill connected geometry across UV seams"),
    ("ISLAND","UV island","Stop at UV seams and disconnected geometry"),
    ("PART","Part","Use the source mesh part, or connected geometry on a new mesh"),
    ("OBJECT","Object","All faces in this object's active texture set"),
    ("FACE","Blender face","Use individual Blender faces, ignoring original polygon groups"),
)
SHAPES = (
    ("BOX","Rectangle","Click a region or drag a selection box"),
    ("LOOP","Loop","Point near a quad edge, then click for a loop or drag for a band"),
    ("PATCH","Patch","Drag between two quads. Hold Shift to stay in the first row"),
)
CANVAS = {"VIEW_3D","IMAGE_EDITOR"}
ERRORS = (RuntimeError,ValueError,ReferenceError,IndexError,AttributeError,MemoryError,TypeError)


def changed(_,ctx):
    if ctx and ctx.screen:
        deck.refresh(ctx)


class SPP_RegionOptions(bpy.types.PropertyGroup):
    kind: EnumProperty(items=KINDS,name="Fill",default="POLYGON",update=changed)
    shape: EnumProperty(items=SHAPES,name="Selection",update=changed)
    center: BoolProperty(name="Centers inside",description="Select only faces whose centers are inside the box",
                         update=changed)
    visible: BoolProperty(name="Visible only",default=True,description="Limit the 3D rectangle to visible front faces",
                          update=changed)
    outline: BoolProperty(name="Show edges",default=True,update=changed)
    antialias: BoolProperty(name="Smooth edges",default=True,description="Sample four positions per UV pixel",
                            update=changed)
    opacity: FloatProperty(name="Opacity",subtype="FACTOR",min=0.,max=1.,default=1.,update=changed)
    value: FloatProperty(name="Grayscale",subtype="FACTOR",min=0.,max=1.,default=1.,update=changed)
    reverse: BoolProperty(name="Reverse",update=changed)
    blend: EnumProperty(name="Blend",items=graph.MODES+modes.EXTRA,update=changed)


_CURSOR = "_spp_fill_hid_cursor"
_bus = object()


@persistent
def restore_cursors(*_):
    for scene in bpy.data.scenes:
        if not scene.library and scene.get(_CURSOR):
            scene.tool_settings.image_paint.show_brush = True
            del scene[_CURSOR]


@persistent
def sync_cursors(*_):
    """Hide the brush circle only while every window on this scene is filling."""
    from . import interaction
    filling,other = set(),set()
    for wm in bpy.data.window_managers:
        for win in wm.windows:
            if win.screen and win.scene:
                data = interaction._state.get((win.as_pointer(),win.screen.session_uid),{})
                collection = filling if (data.get("path") or ((data.get("polygon") or data.get("particles")) and win.workspace.get(deck.MARK))) else other
                collection.add(win.scene.session_uid)
    for scene in bpy.data.scenes:
        if scene.library:
            continue
        uid = scene.session_uid
        paint = scene.tool_settings.image_paint
        if uid in filling-other:
            if paint.show_brush:
                scene[_CURSOR] = True
                paint.show_brush = False
        elif scene.get(_CURSOR):
            paint.show_brush = True
            del scene[_CURSOR]


@persistent
def subscribe(*_):
    if not bpy.app.background:
        bpy.msgbus.clear_by_owner(_bus)
        for prop in ("workspace","scene"):
            bpy.msgbus.subscribe_rna(key=(bpy.types.Window,prop),owner=_bus,args=(),notify=sync_cursors)


def active(ctx):
    if not (ctx.window and ctx.screen and deck.active(ctx) and ctx.mode in {"OBJECT","PAINT_TEXTURE"}):
        return
    from . import interaction
    return interaction.state(ctx).get("polygon")


def stop(ctx):
    if ctx.window and ctx.screen:
        from . import interaction
        if interaction.state(ctx).pop("polygon",None):
            sync_cursors()
            deck.refresh(ctx)


def toggle(ctx):
    from . import interaction, particle_tool
    particle_tool.stop(ctx)
    if active(ctx):
        stop(ctx)
        return
    if not studio.material(ctx) or not ctx.active_object.data.uv_layers.active:
        raise ValueError("Choose a texture set with a UV map")
    session = Session()
    session.ensure(ctx)
    session.sync(ctx)
    interaction.state(ctx)["polygon"] = session
    sync_cursors()
    deck.refresh(ctx)


def identity(ctx):
    obj = ctx.active_object
    mat = studio.material(ctx)
    if not obj or not mat:
        raise ValueError("Choose a texture set first")
    return (obj.session_uid,obj.data.session_uid,obj.active_material_index,mat.session_uid,
            obj.data.uv_layers.active_index)


def coords(event):
    return event.mouse_region_x,event.mouse_region_y


def direction(opts,event,shape):
    return opts.reverse != (shape=="BOX" and bool(event.shift))


class Session:
    def __init__(self):
        self.temporary = False
        self.gray = False
        self.gesture = self.target = None
        self.reset()

    def reset(self):
        self.model = self.key = None
        self.views = {}
        self.preview = {}
        self.clear()

    def clear(self):
        self.which = None
        self.ids = region_mesh.EMPTY
        self.message = ""
        self.pointer = None
        self.reverse = False

    def ensure(self,ctx):
        key = identity(ctx)
        if self.key!=key:
            self.reset()
            mesh = ctx.active_object.evaluated_get(ctx.evaluated_depsgraph_get()).data
            self.model = region_mesh.Mesh(mesh,key[2])
            self.key = key
        return self.model

    def sync(self,ctx,preserve=False):
        mat = studio.material(ctx)
        target = region_paint.resolve(ctx,mat)
        key = (mat.session_uid,mat.spp_index,target.prop,
               target.owner.path_from_id() if target.prop=="image" else None)
        if self.target!=key and not preserve:
            opts = ctx.window_manager.spp_region
            opts.reverse = False
            if target.gray:
                opts.value = 0. if target.image and target.image.get("spp_white_mask") else 1.
        self.target = key
        self.gray = target.gray

    def subtract(self,opts):
        if self.gray:
            return (opts.value<.5) != (self.reverse if self.pointer else opts.reverse)
        return self.reverse if self.pointer else opts.reverse

    def shape(self,opts):
        return "LOOP" if self.temporary else opts.shape

    def view(self,ctx):
        model = self.ensure(ctx)
        flat = ctx.area.type=="IMAGE_EDITOR"
        r = ctx.region
        mat = region_mesh.transform(r) if flat else region_gpu.matrix(ctx,ctx.active_object,False)
        size = r.width,r.height
        view = self.views.get(flat)
        if view is None or not np.array_equal(view.size,size) or not np.array_equal(view.matrix,mat):
            view = self.views[flat] = region_mesh.View(model,mat,size,flat)
        return view

    def hover(self,ctx,event):
        self.sync(ctx)
        opts = ctx.window_manager.spp_region
        xy = coords(event)
        view = self.view(ctx)
        tri = view.single(ctx,ctx.active_object,xy)
        shape = self.shape(opts)
        self.message = ""
        self.pointer = ctx.region.as_pointer(),xy
        self.reverse = direction(opts,event,shape)
        if tri is None:
            self.ids = region_mesh.EMPTY
            self.which = None
            return
        quads = self.model.quads() if shape!="BOX" else None
        heading = quads.heading(tri,view.points,xy) if quads else None
        mirror = symmetry.active(ctx)
        key = tri,opts.kind,shape,heading,mirror
        if key!=self.which:
            self.ids = (quads.region(tri,heading,partial=shape=="PATCH") if quads
                        else self.model.expand([tri],opts.kind))
            if mirror:
                self.ids = self.model.symmetric(self.ids,"POLYGON" if quads else opts.kind,mirror)
            self.which = key


def hover(ctx,event,blocked):
    s = active(ctx)
    if not s or s.gesture:
        return
    if blocked:
        if s.pointer or s.message:
            s.clear()
            deck.refresh(ctx)
        return
    try:
        s.hover(ctx,event)
    except ERRORS as exc:
        s.clear()
        s.message = str(exc)
    deck.refresh(ctx)


def overlay(ctx):
    s = active(ctx)
    if not s or ctx.area.type not in CANVAS:
        return
    try:
        model = s.ensure(ctx)
        opts = ctx.window_manager.spp_region
        flat = ctx.area.type=="IMAGE_EDITOR"
        if flat not in s.preview:
            s.preview[flat] = region_gpu.Preview(flat)
        shape = s.gesture.shape if s.gesture else s.shape(opts)
        kind = opts.kind if shape=="BOX" else "POLYGON"
        s.preview[flat].draw(ctx,ctx.active_object,model,s.ids,kind,opts.outline,s.subtract(opts))
    except ERRORS as exc:
        s.message = str(exc)


def model_overlay():
    overlay(bpy.context)


class Gesture:
    def __init__(self,ctx,event,s):
        self.session = s
        self.view = s.view(ctx)
        self.model = s.model
        self.region = ctx.region.as_pointer()
        self.frozen = region_mesh.EMPTY
        self.depth = None
        self.shape = s.shape(ctx.window_manager.spp_region)
        self.restart(ctx,event)

    def restart(self,ctx,event):
        self.start = self.end = coords(event)
        self.drag = False
        self.triangle = self.view.single(ctx,ctx.active_object,self.start)
        if self.shape!="BOX":
            self.heading = self.model.quads().heading(self.triangle,self.view.points,self.start)
        self.update(ctx,event)

    def update(self,ctx,event):
        opts = ctx.window_manager.spp_region
        s = self.session
        obj = ctx.active_object
        self.end = coords(event)
        s.pointer = self.region,self.end
        self.drag |= max(abs(a-b) for a,b in zip(self.end,self.start))>3*ctx.preferences.system.ui_scale
        s.reverse = direction(opts,event,self.shape)
        if self.shape!="BOX":
            end = self.view.single(ctx,obj,self.end) if self.drag else None
            ids = self.model.quads().region(self.triangle,self.heading,end,
                    self.shape=="PATCH",event.shift,event.alt)
        elif self.drag:
            visible = None
            if opts.visible and not self.view.flat:
                if self.depth is None:
                    try:
                        self.depth = region_gpu.Visibility(ctx,obj,self.model)
                    except ERRORS:
                        self.depth = False
                def visible(indices):
                    if self.depth:
                        return self.depth.inside(indices,self.start,self.end)
                    return self.view.front(ctx,obj,indices)
            ids = self.view.rectangle(self.start,self.end,opts.kind,opts.center,visible)
        elif self.triangle is not None:
            ids = self.model.expand([self.triangle],opts.kind)
        else:
            ids = region_mesh.EMPTY
        if axes:=symmetry.active(ctx):
            ids = self.model.symmetric(ids,opts.kind if self.shape=="BOX" else "POLYGON",axes)
        s.ids = np.union1d(self.frozen,ids) if len(self.frozen) else ids
        s.message = "" if len(s.ids) else "Drag across faces in this texture set"


class SPP_OT_region_drag(bpy.types.Operator):
    bl_idname = "spp.region_drag"
    bl_label = "Polygon Fill"
    bl_options = {"INTERNAL","BLOCKING","UNDO"}

    @classmethod
    def poll(cls,ctx):
        return bool(active(ctx) and ctx.area and ctx.area.type in CANVAS and ctx.region.type=="WINDOW")

    def invoke(self,ctx,event):
        self.session = s = active(ctx)
        try:
            s.clear()
            s.sync(ctx)
            self.gesture = s.gesture = Gesture(ctx,event,s)
        except ERRORS as exc:
            return self.finish(ctx,False,str(exc))
        ctx.window_manager.modal_handler_add(self)
        deck.refresh(ctx)
        return {"RUNNING_MODAL"}

    def finish(self,ctx,applied=False,message=""):
        s = self.session
        s.clear()
        s.message = message
        s.gesture = None
        if ctx.window and ctx.screen:
            deck.refresh(ctx)
        return {"FINISHED"} if applied else {"CANCELLED"}

    def cancel(self,ctx):
        self.finish(ctx)

    def modal(self,ctx,event):
        s,gesture = self.session,self.gesture
        try:
            if (event.type in {"ESC","RIGHTMOUSE","WINDOW_DEACTIVATE"} or active(ctx)!=s
                    or not ctx.region or ctx.region.as_pointer()!=gesture.region
                    or identity(ctx)!=s.key or gesture.model is not s.model):
                return self.finish(ctx)
            if event.type=="A" and event.value=="PRESS" and not event.is_repeat:
                gesture.frozen = s.ids
                gesture.restart(ctx,event)
            elif event.type=="A" and event.value=="RELEASE":
                s.temporary = False
            elif event.type=="LEFTMOUSE" and event.value=="RELEASE":
                gesture.update(ctx,event)
                if not len(s.ids):
                    return self.finish(ctx,False,s.message)
                opts = ctx.window_manager.spp_region
                region_paint.apply(ctx,studio.material(ctx),s.model.uv[s.ids],opts,s.reverse)
                s.sync(ctx,preserve=True)
                return self.finish(ctx,True)
            elif event.type in {"MOUSEMOVE","LEFT_ALT","RIGHT_ALT","LEFT_SHIFT","RIGHT_SHIFT"}:
                gesture.update(ctx,event)
            deck.refresh(ctx)
        except ERRORS as exc:
            return self.finish(ctx,False,str(exc))
        return {"RUNNING_MODAL"}


class SPP_OT_region_key(bpy.types.Operator):
    bl_idname = "spp.region_key"
    bl_label = "Polygon Fill Shortcut"
    bl_options = {"INTERNAL"}

    @classmethod
    def poll(cls,ctx):
        return bool(active(ctx) and ctx.area and deck.kind(ctx.area) and ctx.region and ctx.region.type=="WINDOW")

    def invoke(self,ctx,event):
        s = active(ctx)
        if event.type=="ESC":
            stop(ctx)
        elif ctx.window_manager.spp_keys and (event.shift or s.temporary):
            s.temporary = event.value=="PRESS"
            if ctx.area.type in CANVAS:
                hover(ctx,event,False)
            deck.refresh(ctx)
        else:
            return {"PASS_THROUGH"}
        return {"FINISHED"}


@persistent
def invalidate(*_):
    from . import mirror_guide
    mirror_guide.reset()
    sync_cursors()
    from . import interaction
    for data in tuple(interaction._state.values()):
        for key in ("polygon","particles","geometry"):
            if s:=data.get(key):
                s.reset()


@persistent
def mesh_changed(_,deps):
    from . import interaction,mirror_guide
    mirror_guide.invalidate(deps)
    active_tools = [d["polygon"] for d in tuple(interaction._state.values()) if d.get("polygon")]
    emitters = [d["particles"] for d in tuple(interaction._state.values()) if d.get("particles")]
    active_tools.extend(d["geometry"] for d in tuple(interaction._state.values()) if d.get("geometry"))
    if not active_tools and not emitters:
        return
    for update in deps.updates:
        if update.is_updated_geometry and isinstance(update.id,(bpy.types.Mesh,bpy.types.Object)):
            for s in emitters:
                if s.key and update.id.original.session_uid in s.key[:2]:
                    s.reset()
            for s in active_tools:
                if s.key and update.id.original.session_uid in s.key[:2]:
                    s.reset()
                elif False in s.preview and s.preview[False].depth:
                    s.preview[False].depth = region_gpu.DepthPass()


def register():
    bpy.types.WindowManager.spp_region = PointerProperty(type=SPP_RegionOptions,options={"SKIP_SAVE"})
    subscribe()
    bpy.app.handlers.load_post.append(subscribe)
    bpy.app.handlers.load_pre.append(restore_cursors)
    bpy.app.handlers.save_pre.append(restore_cursors)
    bpy.app.handlers.save_post.append(sync_cursors)
    bpy.app.handlers.save_post_fail.append(sync_cursors)
    bpy.app.handlers.undo_post.append(invalidate)
    bpy.app.handlers.redo_post.append(invalidate)
    bpy.app.handlers.depsgraph_update_post.append(mesh_changed)


def unregister():
    bpy.msgbus.clear_by_owner(_bus)
    restore_cursors()
    bpy.app.handlers.load_post.remove(subscribe)
    bpy.app.handlers.load_pre.remove(restore_cursors)
    bpy.app.handlers.save_pre.remove(restore_cursors)
    bpy.app.handlers.save_post.remove(sync_cursors)
    bpy.app.handlers.save_post_fail.remove(sync_cursors)
    bpy.app.handlers.depsgraph_update_post.remove(mesh_changed)
    bpy.app.handlers.redo_post.remove(invalidate)
    bpy.app.handlers.undo_post.remove(invalidate)
    del bpy.types.WindowManager.spp_region


CLASSES = SPP_RegionOptions,SPP_OT_region_drag,SPP_OT_region_key
