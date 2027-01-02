"""Channel switches, stroke values and local swatches for the material brush."""
import json

import bpy
from bpy.props import EnumProperty, FloatProperty, FloatVectorProperty, IntProperty, StringProperty

from . import deck, graph, material_sample as sample, studio, unified

PINS = "_spp_brush_materials"
LIMIT = 6
DEFAULTS = {k:d for k,_,_,d,_ in graph.CHANNEL_INFO}
LABELS = {k:t for k,t,*_ in graph.CHANNEL_INFO}


def checked(record):
    if not isinstance(record,dict) or not record or len(record)>len(DEFAULTS):
        raise ValueError("Choose material channels")
    out = {}
    for k,v in record.items():
        vector = k in sample.VECTORS
        if vector and (not isinstance(v,(tuple,list)) or len(v)!=3):
            raise ValueError("Choose a three-component value")
        if not all(type(x) in {float,int} for x in (v if vector else (v,))):
            raise ValueError("Choose numeric channel values")
        out[k] = tuple(float(x) for x in v) if vector else float(v)
    sample.validate(out)
    return out


def pins(scene):
    data = scene.get(PINS)
    if not isinstance(data,str) or not data or len(data)>8192:
        return []
    try:
        bank = json.loads(data)
        if isinstance(bank,list) and len(bank)<=LIMIT:
            return [checked(row) for row in bank]
    except (OverflowError,ValueError,RecursionError,TypeError):
        pass
    return []


def pin(scene,values,index=-1):
    bank = pins(scene)
    if values is None:
        if not 0<=index<len(bank):
            raise ValueError("Choose a pinned material")
        del bank[index]
    else:
        row = checked(values)
        if 0<=index<len(bank):
            bank[index] = row
        elif row not in bank:
            if len(bank)>=LIMIT:
                raise ValueError("Shift-click a pin to replace it or right-click to remove it")
            bank.append(row)
    if bank:
        scene[PINS] = json.dumps(bank,separators=(",",":"),allow_nan=False)
    elif PINS in scene:
        del scene[PINS]


def masked(ctx,mat):
    return ctx.scene.spp_paint.quick or mat.spp_target in {"MASK","EFFECT","CHANNEL"}


def current(ctx,mat):
    layer = graph.selected(mat)
    values = dict(DEFAULTS)
    if layer and not layer.folder:
        for k in values:
            v = getattr(layer,k)
            values[k] = tuple(v) if k in sample.VECTORS else float(v)
    if layer and layer.paint and mat.spp_target=="CONTENT" and mat.spp_layer_channel=="color":
        brush = unified.owner(ctx.tool_settings.image_paint,"color")
        if brush:
            values["color"] = sample.normalize("color",brush.color)
    return values,sample.defaults(mat)


def update(ctx,mat,op,key="",value=None,index=-1):
    if masked(ctx,mat):
        raise ValueError("Choose layer content before changing brush material")
    values,enabled = current(ctx,mat)
    if op in {"PIN","REMOVE"}:
        selected = {k:v for k,v in values.items() if k in enabled}
        pin(ctx.scene,None if op=="REMOVE" else selected,index)
        deck.refresh(ctx)
        return
    if op=="USE":
        bank = pins(ctx.scene)
        if not 0<=index<len(bank):
            raise ValueError("Choose a pinned material")
        selected = bank[index]
    else:
        if op=="ALL":
            enabled = set(DEFAULTS)
        elif op=="COLOR":
            enabled = {"color"}
        elif op=="SOLO" and key in values:
            enabled = {key}
        elif op=="TOGGLE" and key in values:
            if enabled=={key}:
                raise ValueError("Keep one channel enabled")
            enabled.symmetric_difference_update({key})
        elif op=="SET" and key in values:
            values[key] = checked({key:value})[key]
            enabled.add(key)
        else:
            raise ValueError("Choose a brush channel")
        selected = {k:v for k,v in values.items() if k in enabled}
    # A paint image can also drive a fill's other channel values. In that
    # case using color alone must leave those previous values untouched.
    layer = graph.selected(mat)
    isolate = bool(layer and layer.paint and sample.defaults(mat)!={"color"})
    sample.apply(ctx,mat,selected,force_strokes=isolate,remember=values,name="Material")


def available(ctx):
    mat = studio.material(ctx)
    return bool(mat and not mat.library and ctx.scene and not masked(ctx,mat)
                and ctx.mode in {"OBJECT","PAINT_TEXTURE"})


class SPP_OT_material_ink(bpy.types.Operator):
    bl_idname = "spp.material_ink"
    bl_label = "Material Brush"
    bl_description = "Choose material channels for new strokes. Previously painted strokes keep their values"
    bl_options = {"UNDO","INTERNAL"}
    action: EnumProperty(items=[(s,s.title(),"") for s in
                          ("TOGGLE","ALL","SOLO","COLOR","PIN","USE","REMOVE","SET")],
                         options={"SKIP_SAVE"})
    key: StringProperty(options={"SKIP_SAVE"})
    index: IntProperty(default=-1,options={"SKIP_SAVE"})
    value: FloatProperty(name="Value",min=-1.,max=1.,precision=3,options={"SKIP_SAVE"})
    color: FloatVectorProperty(name="Color",size=3,min=0.,max=1.,subtype="COLOR",options={"SKIP_SAVE"})
    normal: FloatVectorProperty(name="Normal",size=3,min=0.,max=1.,default=(.5,.5,1.),
                                precision=3,options={"SKIP_SAVE"})

    @classmethod
    def poll(cls,ctx):
        return available(ctx)

    def invoke(self,ctx,event):
        if self.action!="SET":
            return self.execute(ctx)
        if self.key not in DEFAULTS:
            return {"CANCELLED"}
        values,_ = current(ctx,studio.material(ctx))
        k = self.key
        if k=="normal":
            self.normal = values[k]
        elif k in sample.VECTORS:
            self.color = values[k]
        else:
            self.value = values[k]
        return ctx.window_manager.invoke_props_dialog(self,width=258,title=LABELS[k],confirm_text="Use for strokes")

    def draw(self,ctx):
        layout = self.layout
        if self.key=="normal":
            for i,label in enumerate(("X","Y","Z")):
                layout.prop(self,"normal",index=i,text=label,slider=True)
        elif self.key in sample.VECTORS:
            layout.template_color_picker(self,"color",value_slider=True)
            layout.prop(self,"color",text="")
        else:
            layout.prop(self,"value",text=LABELS[self.key])
            layout.label(text="−1 to 1" if self.key=="height" else "0 to 1")

    def execute(self,ctx):
        value = self.normal[:] if self.key=="normal" else (
            self.color[:] if self.key in sample.VECTORS else self.value)
        try:
            update(ctx,studio.material(ctx),self.action,self.key,value,self.index)
        except (RuntimeError,TypeError,ValueError,OverflowError) as exc:
            self.report({"WARNING"},str(exc)[:175])
            return {"CANCELLED"}
        return {"FINISHED"}
