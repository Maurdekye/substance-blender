"""Interactive pattern and filter edits on the mask base or an individual image step."""
from dataclasses import dataclass
from functools import lru_cache
import json
import math

import bpy
from bpy.app.handlers import persistent
from bpy.props import FloatProperty, StringProperty
import numpy as np

from . import (deck, graph, mask_file, mask_presets, mask_stack, mask_tools, patterns,
               smart_masks, targets, thumbs)

_FILTERS = dict(mask_tools.FILTERS)
_current = None


@dataclass(frozen=True)
class Dial:
    label: str
    lo: float
    hi: float
    units: str = "%"
    log: bool = False
    places: int = 2

    def display(self,value):
        if self.units=="°":
            return math.degrees(value)
        return value*100 if self.units=="%" else value

    def parse(self,value):
        if self.units=="°":
            return math.radians(value)
        return value/100 if self.units=="%" else value

    def text(self,value):
        x = self.display(value)
        places = 0 if self.units=="%" else self.places
        return f"{x:.{places}f}"+self.units

    def fraction(self,value):
        value = min(self.hi,max(self.lo,value))
        if self.log:
            return math.log(value/self.lo)/math.log(self.hi/self.lo)
        return (value-self.lo)/(self.hi-self.lo)

    def slide(self,value,delta):
        if self.log:
            delta = min(2,max(-2,delta))
            return max(self.lo,min(self.hi,value*(self.hi/self.lo)**delta))
        return min(self.hi,max(self.lo,value+(self.hi-self.lo)*delta))


DIALS = {
    "inset":Dial("Inset",.1,256," px",True,1),
    "radius":Dial("Radius",.1,256," px",True,1),
    "tri_blend":Dial("Sharpness",0,1),
    "dashes":Dial("Dashes",1,2048,"",True,0),
    "thread":Dial("Thread",.01,1),
    "width":Dial("Width",.01,1),
    "size":Dial("Repeat",.01,2048,"×",True),
    "scale":Dial("Repeat U",.01,2048,"×",True),
    "scale_y":Dial("Repeat V",.01,2048,"×",True),
    "angle":Dial("Angle",-math.pi,math.pi,"°",False,1),
    "offset_x":Dial("Offset U",-1,1),
    "offset_y":Dial("Offset V",-1,1),
    "balance":Dial("Balance",0,1),
    "contrast":Dial("Contrast",-1,1),
    "seed":Dial("Seed",0,2147483647,"",False,0),
}
FIELDS = {"inset":"radius","dashes":"scale","thread":"width","size":"scale"}


def fields(kind,page="SHAPE"):
    if page=="TRI":
        return "scale","scale_y","angle","tri_blend"
    if page=="UV" and transformable(kind):
        return "scale","scale_y","offset_x","offset_y"
    if page=="TONE" or kind in {"X","Y","Z","TILE_HEIGHT","BLACK","WHITE","LEVELS"}:
        return "balance","contrast"
    from . import smart_fields
    if kind in smart_fields.MESH:
        return "radius","balance","contrast"
    if kind in smart_fields.NOISE:
        return "size","width","seed","contrast"
    if kind=="STITCH":
        return "inset","thread","dashes","contrast"
    if kind=="WEAR":
        return "radius","seed","balance","contrast"
    if kind=="BORDER":
        return "radius","balance","contrast"
    if kind in _FILTERS:
        return ("radius",) if kind!="INVERT" else ()
    if kind in {"NOISE","FOLDS"}:
        return "size","angle","seed","contrast"
    if kind in {"DOTS","TILES","STRIPES","STAR"}:
        return "size","angle","width","contrast"
    return "size","angle","balance","contrast"


def transformable(kind):
    return kind not in mask_tools.MESH and kind not in _FILTERS and kind not in {"WHITE","BLACK"}


def read(d,key):
    return d[FIELDS.get(key,key)]


def assign(d,key,value):
    spec = DIALS[key]
    if not math.isfinite(value):
        raise ValueError("Choose a finite value")
    if key=="angle":
        value = math.remainder(value,math.tau)
    value = max(spec.lo,min(spec.hi,value))
    if key=="size":
        d["scale_y"] = min(2048,max(.01,d["scale_y"]*value/d["scale"]))
    if key in {"seed","dashes"}:
        value = int(round(value))
    d[FIELDS.get(key,key)] = value


@lru_cache(maxsize=192)
def decode(text):
    """A cache entry is read-only. A drag session copies the map before writing."""
    d = smart_masks.recipe(text)
    if d:
        return d
    try:
        d = json.loads(text)
        if not isinstance(d,dict) or d.get("kind") not in _FILTERS or d["kind"]=="INVERT":
            return None
        data = {"kind":d["kind"]}
        for k,default in (("radius",3),("balance",.5),("contrast",0)):
            value = d.get(k,default)
            lo,hi = mask_file.RANGES[k]
            if not (type(value) in (int,float) and math.isfinite(value)):
                return None
            data[k] = min(hi,max(lo,value))
        return data
    except (TypeError,ValueError,RecursionError):
        return None


def owner(mat):
    layer = graph.selected(mat)
    if not layer or not layer.mask:
        return None
    if mat.spp_target=="MASK":
        return layer
    if mat.spp_target=="EFFECT":
        return mask_stack.active(layer)


def config(item):
    if not item:
        return None
    src = item.recipe if hasattr(item,"image") else item.mask_recipe
    if not src or len(src)>4096:
        return None
    d = decode(src)
    if d and d["kind"] in _FILTERS and not hasattr(item,"image"):
        return None
    return d


def display(item):
    if _current and item and _current.pointer==item.as_pointer():
        return _current.data
    return config(item)


def preview(item,image):
    if _current and image and _current.pointer==item.as_pointer() and _current.proxy:
        return _current.proxy
    return image


def target_preview(ctx,mat):
    """Preview in 0..1 UV space without changing Blender's zoom or paint target."""
    plan = _current
    space = ctx.space_data
    if (plan and plan.proxy and plan.mat==mat and not space.use_image_pin and
            space.image==plan.image):
        return plan.proxy


def stamp(image,record):
    """A packed-file fingerprint only lets us recycle our own untouched results."""
    from hashlib import sha256
    if image.is_dirty or not image.packed_file or image.library or image.use_fake_user:
        return ""
    data = sha256(record.encode("utf-8"))
    data.update(image.packed_file.data)
    return data.hexdigest()


class Adjustment:
    """Use a temporary shader image during a drag, without changing the paint target."""
    def __init__(self,ctx):
        from . import interface
        mat = ctx.active_object.active_material
        item = owner(mat)
        d = config(item)
        if not d or not mat.is_editable:
            raise ValueError("Select a generated image or filter")
        self.identity = interface.subject(ctx)
        self.obj,self.mat = ctx.active_object,mat
        self.layer = layer = graph.selected(mat)
        self.item = item
        self.pointer = item.as_pointer()
        self.index = layer.mask_index if mat.spp_target=="EFFECT" else -1
        self.image = item.image if self.index>=0 else item.mask
        self.record = item.recipe if self.index>=0 else item.mask_recipe
        self.before = d.copy()
        self.data = d.copy()
        self.node = mat.node_tree.nodes.get(f"SPP {mat.spp_index} "+
            (f"item {self.index} image" if self.index>=0 else "mask"))
        if not self.node or not self.image or self.node.image!=self.image:
            raise ValueError("The image for this pattern is missing")
        w,h = mask_stack.dimensions(layer)
        if w!=h or tuple(self.image.size)!=(w,h):
            raise ValueError("Choose matching square masks up to 4096 px")
        self.size = w
        self.preview_size = min(w,320 if d["kind"] in {"NOISE","FOLDS","WEAR"} else 512)
        self.proxy = self.mesh = self.input = self.small_input = None
        self.closed = False

    def valid(self,ctx):
        from . import interface
        try:
            if self.closed or self.identity!=interface.subject(ctx):
                return False
            it = owner(self.mat)
            return bool(it and it.as_pointer()==self.pointer and self.image==(
                it.image if self.index>=0 else it.mask) and self.node.image==(self.proxy or self.image))
        except (AttributeError,ReferenceError):
            return False

    def render(self,size):
        d = self.data
        kind = d["kind"]
        if kind in _FILTERS:
            if self.input is None:
                self.input = mask_tools.coverage(self.layer,stop=self.index)
            value = self.input
            if size!=self.size:
                if self.small_input is None:
                    self.small_input = mask_presets.resize(value[:,:,None],size)[:,:,0]
                value = self.small_input
            return patterns.filtered(value,kind,d["radius"]*size/self.size,d["balance"],d["contrast"])
        if mask_tools.needs_mesh(d) and self.mesh is None:
            self.mesh = smart_masks.target(self.obj,self.obj.active_material_index)
        return mask_presets.generate(mask_presets.scaled(d,self.size,size),size,self.mesh)

    def update(self,ctx):
        global _current
        if _current and _current is not self:
            raise ValueError("Finish the other pattern edit first")
        if not self.valid(ctx):
            raise ValueError("The selected effect changed")
        size = self.preview_size
        rgba = patterns.mask_pixels(self.render(size))
        _current = self
        if self.proxy is None:
            self.proxy = bpy.data.images.new("Mask preview",width=size,height=size,alpha=False)
            self.proxy.colorspace_settings.name = "Non-Color"
            self.node.image = self.proxy
        self.proxy.pixels.foreach_set(rgba.ravel())
        self.proxy.update()
        thumbs.record(self.proxy,rgba)
        deck.refresh(ctx)

    def close(self):
        global _current
        if _current is self:
            _current = None
        self.closed = True
        if self.proxy is None:
            return
        try:
            if self.node.image==self.proxy:
                self.node.image = self.image
        except ReferenceError:
            pass
        try:
            bpy.data.images.remove(self.proxy)
        except ReferenceError:
            pass
        self.proxy = None

    def commit(self,ctx):
        valid = self.valid(ctx)
        self.close()
        if not valid:
            raise ValueError("The selected effect changed")
        if self.data==self.before:
            deck.refresh(ctx)
            return False
        layer = self.layer
        mat = self.mat
        from . import pattern_transform, workspace
        view = workspace.new_image_view(ctx,self.image)
        placed = deck.active(ctx) and pattern_transform.active(ctx)
        token = self.image.get("_spp_tuned")
        backup = not (token and token==stamp(self.image,self.record))
        value = self.render(self.size)
        record = json.dumps(self.data)
        name = layer.name+" • "+(self.item.name if self.index>=0 else "Base")
        result = graph.packed(name,patterns.mask_pixels(value))
        try:
            result["_spp_tuned"] = stamp(result,record)
            self.install(result,record,backup)
        except Exception:
            if not result.users:
                bpy.data.images.remove(result)
            raise
        targets.changed(mat,ctx)
        workspace.apply_new_view(ctx,view,result)
        if placed:
            pattern_transform.begin(ctx,mat)
        if not backup and not self.image.users and not self.image.use_fake_user:
            bpy.data.images.remove(self.image)
        deck.refresh(ctx)
        return backup

    def install(self,result,record,backup):
        layer,mat = self.layer,self.mat
        if not backup:
            mat.spp_ready = False
            try:
                self.node.image = result
                if self.index>=0:
                    self.item.image,self.item.recipe = result,record
                else:
                    layer.mask,layer.mask_recipe = result,record
            finally:
                mat.spp_ready = True
            return
        # Unknown sources and hand-painted pixels get a recoverable copy.
        items = layer.masks
        if self.index>=0:
            old = smart_masks.props(self.item)
            old["name"] = "Before • "+old["name"]
        else:
            old = dict(name="Earlier base",image=self.image,recipe=self.record,blend="MIX")
        old["visible"] = False
        old_index = layer.mask_index
        count = len(items)
        at = max(0,self.index)
        moved = False
        try:
            with mask_stack.editing(layer):
                smart_masks.append(layer,[old])
                items.move(count,at)
                moved = True
                if self.index>=0:
                    current = items[self.index+1]
                    current.image,current.recipe = result,record
                    layer.mask_index = self.index+1
                else:
                    layer.mask,layer.mask_recipe = result,record
                    layer.mask_index = old_index+1 if count else 0
        except Exception:
            with mask_stack.editing(layer):
                if len(items)>count:
                    items.remove(at if moved else count)
                if self.index>=0:
                    items[self.index].image,items[self.index].recipe = self.image,self.record
                else:
                    layer.mask,layer.mask_recipe = self.image,self.record
                layer.mask_index = old_index
            raise


@persistent
def restore(*_):
    if _current:
        _current.close()


def register():
    for event in ("undo_pre","redo_pre","load_pre","exit_pre","save_pre"):
        getattr(bpy.app.handlers,event).append(restore)


def unregister():
    restore()
    decode.cache_clear()
    for event in ("undo_pre","redo_pre","load_pre","exit_pre","save_pre"):
        handlers = getattr(bpy.app.handlers,event)
        if restore in handlers:
            handlers.remove(restore)


KNOWN_ERRORS = (ValueError,RuntimeError,IndexError,TypeError,ReferenceError,MemoryError,
                FloatingPointError,OverflowError,AttributeError)


def message(op,exc):
    op.report({"WARNING"},str(exc)[:180] or "Not enough memory to adjust this mask")
    return {"CANCELLED"}


def current_config(ctx):
    mat = ctx.active_object.active_material if ctx.active_object else None
    return config(owner(mat)) if mat and mat.spp_ready else None


class SPP_OT_pattern_wrap(bpy.types.Operator):
    bl_idname = "spp.pattern_wrap"
    bl_label = "Switch Mask Projection"
    bl_description = "Switch between UV and triplanar projection. Keep hand-painted pixels as a hidden backup"
    bl_options = {"UNDO","INTERNAL"}

    def execute(self,ctx):
        from . import pattern_transform, smart_fields
        d = current_config(ctx)
        if not d or d["kind"] not in smart_fields.WRAP or _current:
            return {"CANCELLED"}
        if pattern_transform.active(ctx):
            pattern_transform.stop(ctx)
        try:
            plan = Adjustment(ctx)
            if "tri_blend" in plan.data:
                del plan.data["tri_blend"]
            else:
                plan.data["tri_blend"] = .5
            backup = plan.commit(ctx)
            if backup:
                self.report({"INFO"},"Previous pixels kept as a hidden step")
        except KNOWN_ERRORS as exc:
            return message(self,exc)
        return {"FINISHED"}


class SPP_OT_pattern_value(bpy.types.Operator):
    bl_idname = "spp.pattern_value"
    bl_label = "Set Mask Parameter"
    bl_options = {"UNDO","INTERNAL"}
    key: StringProperty(options={"HIDDEN","SKIP_SAVE"})
    value: FloatProperty(name="Value",precision=3,options={"SKIP_SAVE"})

    def invoke(self,ctx,event):
        d = current_config(ctx)
        if not d or self.key not in DIALS or FIELDS.get(self.key,self.key) not in d:
            return {"CANCELLED"}
        dial = DIALS[self.key]
        self.value = dial.display(read(d,self.key))
        return ctx.window_manager.invoke_props_dialog(self,width=245,title=dial.label,confirm_text="Apply")

    def draw(self,ctx):
        dial = DIALS[self.key]
        self.layout.prop(self,"value",text=dial.units.strip() or "Value")
        self.layout.label(text=f"{dial.text(dial.lo)}  –  {dial.text(dial.hi)}")

    def execute(self,ctx):
        if self.key not in DIALS or _current:
            return {"CANCELLED"}
        try:
            plan = Adjustment(ctx)
            if FIELDS.get(self.key,self.key) not in plan.data:
                return {"CANCELLED"}
            assign(plan.data,self.key,DIALS[self.key].parse(self.value))
            plan.commit(ctx)
        except KNOWN_ERRORS as exc:
            return message(self,exc)
        return {"FINISHED"}


class SPP_OT_pattern_drag(bpy.types.Operator):
    bl_idname = "spp.pattern_drag"
    bl_label = "Adjust Mask Pattern"
    bl_options = {"UNDO","BLOCKING","INTERNAL"}
    key: StringProperty(options={"SKIP_SAVE"})
    width: FloatProperty(min=1,default=135,options={"SKIP_SAVE"})

    def invoke(self,ctx,event):
        if self.key not in DIALS or _current:
            return {"CANCELLED"}
        try:
            self.plan = Adjustment(ctx)
        except KNOWN_ERRORS as exc:
            return message(self,exc)
        if FIELDS.get(self.key,self.key) not in self.plan.data:
            return {"CANCELLED"}
        self.plan.key = self.key
        self.base = read(self.plan.data,self.key)
        self.origin = event.mouse_x
        self.precise = event.shift
        self.dragging = False
        ctx.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def cancel(self,ctx):
        if hasattr(self,"plan"):
            self.plan.close()
        deck.refresh(ctx)

    def change(self,ctx,event):
        d = self.plan.data
        dx = event.mouse_x-self.origin
        if self.precise!=event.shift:
            self.precise = event.shift
            self.base = read(d,self.key)
            self.origin = event.mouse_x
            return
        if not self.dragging and abs(dx)<3*ctx.preferences.system.ui_scale:
            return
        self.dragging = True
        delta = dx/self.width*(.1 if self.precise else 1.)
        dial = DIALS[self.key]
        if self.key=="seed":
            value = self.base+delta*64
        elif self.key=="angle":
            value = self.base+delta*math.tau
        elif self.key in {"offset_x","offset_y"}:
            value = self.base+delta
        else:
            value = dial.slide(self.base,delta*.6 if dial.log else delta)
        previous = read(d,self.key)
        assign(d,self.key,value)
        if previous!=read(d,self.key):
            self.plan.update(ctx)

    def modal(self,ctx,event):
        if not self.plan.valid(ctx) or event.type in {"ESC","RIGHTMOUSE","WINDOW_DEACTIVATE"}:
            self.cancel(ctx)
            return {"CANCELLED"}
        try:
            if event.type=="LEFTMOUSE" and event.value=="RELEASE":
                self.change(ctx,event)
                if self.dragging:
                    self.plan.commit(ctx)
                    return {"FINISHED"}
                self.cancel(ctx)
                bpy.ops.spp.pattern_value("INVOKE_DEFAULT",True,key=self.key)
                return {"CANCELLED"}
            if event.type=="MOUSEMOVE":
                self.change(ctx,event)
        except KNOWN_ERRORS as exc:
            self.cancel(ctx)
            return message(self,exc)
        return {"RUNNING_MODAL"}


CLASSES = (SPP_OT_pattern_drag,SPP_OT_pattern_value,SPP_OT_pattern_wrap)
