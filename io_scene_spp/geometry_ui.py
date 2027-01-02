"""Select whole named parts from a layer thumbnail, the model, or the UV canvas."""
import json
from types import SimpleNamespace

import bpy
from bpy.props import BoolProperty, CollectionProperty, EnumProperty, IntProperty, StringProperty
import numpy as np

from . import deck, geometry_masks as masks, graph, region_gpu, region_mesh, region_tool, replay, studio, targets
from .drawkit import ACCENT, ACTIVE, ALERT, FIELD, HOVER, INK, LINE, MUTED, PANEL, RAISED, SUBTLE

ACTIONS = (
    ("TOGGLE","Toggle","Include or exclude this part"),("ONLY","Only","Include just this part"),
    ("EXCEPT","Except","Exclude just this part"),("ALL","Include all","Use all parts"),
    ("NONE","Exclude all","Exclude every part"),("INVERT","Invert","Swap included and excluded parts"),
    ("ENABLE","Bypass","Disable or enable the geometry mask"),
    ("SET","Apply","Replace the geometry mask"),("REFRESH","Refresh","Recalculate after editing UVs"))


def current(ctx,index=-1):
    mat = studio.material(ctx)
    if not mat:
        raise ValueError("Choose an editable texture set")
    i = mat.spp_index if index<0 else index
    if not 0<=i<len(mat.spp_layers):
        raise ValueError("Choose a layer")
    layer = mat.spp_layers[i]
    if layer.source=="REBUILD":
        raise ValueError("Select a folder inside the reconstructed stack")
    return mat,i,layer


def geometry(ctx):
    return replay.Target(ctx.active_object,recorded=True)


def apply(ctx,index,action,part,value="",enabled=True):
    mat,i,layer = current(ctx,index)
    if action=="ENABLE":
        layer.use_geometry = not layer.use_geometry
        if ctx.scene.spp_paint.hide_excluded:
            targets.visibility(ctx,mat)
        deck.refresh(ctx)
        return
    session = active(ctx)
    if session and i==mat.spp_index and session.cached and action!="REFRESH":
        target = session.cached
    else:
        target = geometry(ctx)
    names,_ = masks.catalog(target)
    if session and session.names!=names:
        stop(ctx)
        raise ValueError("The mesh changed. Reopen the geometry mask")
    if action not in {"SET","REFRESH"}:
        value = masks.change(names,layer.geometry_rule,action,part)
    if action=="REFRESH":
        value,enabled = layer.geometry_rule,layer.use_geometry
    if action=="SET":
        _,exceptions = masks.parse(value)
        if not set(exceptions).issubset(names):
            raise ValueError("This selection refers to parts in a different mesh")
    old = layer.geometry
    size = max(old.size) if old and max(old.size)>1 else int(mat.spp_size)
    if session and target is session.cached and size!=target.mesh_raster.shape[0]:
        # Resetting to All or None drops the per-layer map. Retain a working
        # resolution for the next click instead of indexing empty triangle IDs.
        size = target.mesh_raster.shape[0]
    masks.assign(target,layer,size,value,enabled)
    if old and not old.users and not old.library:
        bpy.data.images.remove(old)
    if session and hasattr(target,"mesh_raster") and i==mat.spp_index:
        session.cached = SimpleNamespace(mesh_catalog=(names,None),mesh_raster=target.mesh_raster)
    if ctx.mode=="PAINT_TEXTURE" and targets.session(ctx,mat):
        targets.connect(ctx,mat)
    deck.refresh(ctx)


class SPP_OT_geometry(bpy.types.Operator):
    bl_idname = "spp.geometry"
    bl_label = "Change Geometry Mask"
    bl_options = {"UNDO","INTERNAL"}
    index: IntProperty(default=-1,options={"SKIP_SAVE"})
    action: EnumProperty(items=ACTIONS,options={"SKIP_SAVE"})
    part: IntProperty(default=-1,options={"SKIP_SAVE"})
    value: StringProperty(options={"SKIP_SAVE"})
    enabled: BoolProperty(default=True,options={"SKIP_SAVE"})

    def execute(self,ctx):
        try:
            apply(ctx,self.index,self.action,self.part,self.value,self.enabled)
        except (ValueError,IndexError,RuntimeError) as exc:
            self.report({"WARNING"},str(exc)[:180])
            return {"CANCELLED"}
        return {"FINISHED"}


class SPP_OT_hide_excluded(bpy.types.Operator):
    bl_idname = "spp.hide_excluded"
    bl_label = "Hide Excluded Geometry"
    bl_options = {"UNDO","INTERNAL"}

    @classmethod
    def poll(cls,ctx):
        mat = studio.material(ctx)
        return bool(mat and ctx.mode=="PAINT_TEXTURE" and targets.session(ctx,mat))

    def execute(self,ctx):
        try:
            targets.visibility(ctx,studio.material(ctx),toggle=True)
            deck.refresh(ctx)
        except (ValueError,RuntimeError,KeyError,IndexError) as exc:
            self.report({"WARNING"},str(exc)[:180])
            return {"CANCELLED"}
        return {"FINISHED"}


class SPP_Part(bpy.types.PropertyGroup):
    include: BoolProperty(name="Include",default=True)


class SPP_UL_parts(bpy.types.UIList):
    def draw_item(self,context,layout,data,item,icon,active_data,active_propname,index):
        layout.prop(item,"include",text=item.name or "(unnamed)",translate=False)


class SPP_OT_mesh_selection(bpy.types.Operator):
    bl_idname = "spp.mesh_selection"
    bl_label = "Geometry Mask"
    bl_description = "Choose the parts affected by this layer without painting over its mask"
    bl_options = {"UNDO"}
    index: IntProperty(default=-1,options={"SKIP_SAVE","HIDDEN"})
    focus: IntProperty(options={"SKIP_SAVE","HIDDEN"})
    enabled: BoolProperty(name="Use geometry mask",default=True,options={"SKIP_SAVE"})
    parts: CollectionProperty(type=SPP_Part,options={"SKIP_SAVE","HIDDEN"})

    def invoke(self,ctx,event):
        try:
            mat,self.index,layer = current(ctx,self.index)
            self.enabled = layer.use_geometry
            names,_ = masks.catalog(geometry(ctx))
            for name,on in zip(names,masks.include(names,layer.geometry_rule)):
                item = self.parts.add()
                item.name,item.include = name,on
            return ctx.window_manager.invoke_props_dialog(self,width=350)
        except (ValueError,IndexError,RuntimeError) as exc:
            self.report({"WARNING"},str(exc)[:180])
            return {"CANCELLED"}

    def draw(self,ctx):
        self.layout.prop(self,"enabled")
        self.layout.template_list("SPP_UL_parts","",self,"parts",self,"focus",rows=min(9,max(3,len(self.parts))))

    def execute(self,ctx):
        selected = [p.name for p in self.parts if p.include]
        default = len(selected)>len(self.parts)//2
        value = masks.rule(default,[p.name for p in self.parts if p.include!=default])
        try:
            apply(ctx,self.index,"SET",-1,value,self.enabled)
        except (ValueError,IndexError,RuntimeError) as exc:
            self.report({"WARNING"},str(exc)[:180])
            return {"CANCELLED"}
        return {"FINISHED"}


def active(ctx):
    if not (ctx.window and ctx.screen and deck.active(ctx)):
        return
    from . import interaction
    state = interaction.state(ctx)
    s = state.get("geometry")
    if s:
        mat = studio.material(ctx)
        if mat and graph.selected(mat) and s.identity==(region_tool.identity(ctx),mat.spp_index):
            return s
        state.pop("geometry",None)


def stop(ctx):
    from . import interaction
    if interaction.state(ctx).pop("geometry",None):
        deck.refresh(ctx)


class SPP_OT_end_geometry(bpy.types.Operator):
    bl_idname = "spp.end_geometry"
    bl_label = "Finish Geometry Mask"
    bl_options = {"INTERNAL"}

    @classmethod
    def poll(cls,ctx):
        return bool(active(ctx))

    def execute(self,ctx):
        stop(ctx)
        return {"FINISHED"}


class Editor(region_tool.Session):
    def __init__(self,ctx,mat,names):
        super().__init__()
        self.names = names
        self.identity = region_tool.identity(ctx),mat.spp_index

    def reset(self):
        super().reset()
        self.cached = self.indices = None
        self.index = -1

    def indices_for(self,ctx):
        model = self.ensure(ctx)
        if self.indices is None:
            parts = model.group("PART")
            ids,inverse = np.unique(parts,return_inverse=True)
            stored = ctx.active_object.data.get("spp_part_names")
            if stored and model.parts is not None:
                labels = json.loads(stored)
                ranks = {name:i for i,name in enumerate(self.names)}
                self.indices = np.array([ranks.get(labels[i-1],-1) if 0<i<=len(labels)
                                         else ranks.get("New faces",-1) for i in ids])[inverse]
            elif len(ids)==len(self.names):
                self.indices = inverse
            else:
                raise ValueError("Use the original mesh name list for this object")
        return self.indices

    def focus(self,ctx,index):
        indices = self.indices_for(ctx)
        if self.index!=index:
            self.index = index
            self.ids = np.flatnonzero(indices==index) if index>=0 else region_mesh.EMPTY
            self.message = ""
            deck.refresh(ctx)

    def pick(self,ctx,event):
        view = self.view(ctx)
        tri = view.single(ctx,ctx.active_object,region_tool.coords(event))
        self.focus(ctx,int(self.indices_for(ctx)[tri]) if tri is not None else -1)
        return self.index


def hover(ctx,event,hit,owned):
    s = active(ctx)
    if not s:
        return
    try:
        if hit and hit.action and hit.action[:2]==("GEOM","PART"):
            s.focus(ctx,hit.action[2])
        elif owned or hit or ctx.area.type not in region_tool.CANVAS:
            if s.index>=0:
                s.focus(ctx,-1)
        else:
            s.pick(ctx,event)
    except region_tool.ERRORS as exc:
        s.message = str(exc)
        s.index = -1
        s.ids = region_mesh.EMPTY


def overlay(ctx):
    s = active(ctx)
    if not s or not len(s.ids):
        return
    try:
        flat = ctx.area.type=="IMAGE_EDITOR"
        model = s.ensure(ctx)
        if flat not in s.preview:
            s.preview[flat] = region_gpu.Preview(flat)
        layer = graph.selected(studio.material(ctx))
        on = masks.include(s.names,layer.geometry_rule)[s.index]
        s.preview[flat].draw(ctx,ctx.active_object,model,s.ids,"PART",False,on)
    except region_tool.ERRORS as exc:
        s.message = str(exc)


def model_overlay():
    overlay(bpy.context)


def command(ctx,args,event):
    from . import interaction, particle_tool, pattern_transform
    state = interaction.state(ctx)
    action = args[0]
    s = active(ctx)
    if action=="HIDE":
        return bpy.ops.spp.hide_excluded("EXEC_DEFAULT",True)
    if action=="OPEN":
        mat,i,layer = current(ctx,args[1])
        if event.shift:
            return bpy.ops.spp.geometry("EXEC_DEFAULT",True,index=i,action="ENABLE")
        if event.type=="RIGHTMOUSE":
            return bpy.ops.spp.mesh_selection("INVOKE_DEFAULT",True,index=i)
        if s and i==mat.spp_index:
            stop(ctx)
            return
        target = geometry(ctx)
        names,_ = masks.catalog(target)
        particle_tool.stop(ctx)
        region_tool.stop(ctx)
        if pattern_transform.canvas_active(ctx):
            pattern_transform.stop(ctx)
        if i!=mat.spp_index or mat.spp_target in {"MASK","EFFECT"}:
            targets.select(ctx,mat,i,"CONTENT",paint=False)
        state["geometry"] = Editor(ctx,mat,names)
        state["parts"] = 0
        deck.refresh(ctx)
        return
    if not s:
        return
    if action=="CLOSE":
        stop(ctx)
        return
    if action=="COPY":
        _,_,layer = current(ctx)
        state["part_copy"] = layer.geometry_rule or masks.rule(True),layer.use_geometry
        s.message = "Geometry mask copied"
        return
    if action=="PASTE":
        value,on = state["part_copy"]
        return bpy.ops.spp.geometry("EXEC_DEFAULT",True,action="SET",value=value,enabled=on)
    if action=="PART":
        action = "ONLY" if event.shift else "EXCEPT" if event.ctrl else "TOGGLE"
        return bpy.ops.spp.geometry("EXEC_DEFAULT",True,action=action,part=args[1])
    if action=="LIST":
        return bpy.ops.spp.mesh_selection("INVOKE_DEFAULT",True)
    return bpy.ops.spp.geometry("EXEC_DEFAULT",True,action=action)


def click(ctx,event):
    s = active(ctx)
    if not s or event.alt or event.oskey or event.type not in {"LEFTMOUSE","RIGHTMOUSE"}:
        return False
    if event.type=="RIGHTMOUSE":
        stop(ctx)
        return True
    try:
        index = s.pick(ctx,event)
        if index>=0:
            command(ctx,("PART",index),event)
    except region_tool.ERRORS as exc:
        s.message = str(exc)
    deck.refresh(ctx)
    return True


def row_icon(p,ctx,layer,i,right,mid):
    s = active(ctx)
    editing = s is not None and s.identity[1]==i
    excluded = layer.geometry is not None
    tint = ACCENT if editing or excluded else MUTED
    if not layer.use_geometry:
        tint = SUBTLE
    elif excluded and not layer.geometry_count:
        tint = ALERT
    count = str(layer.geometry_count) if excluded else ""
    span = (39 if len(count)<3 else 52) if count else 25
    tip = "Geometry mask   •   Select parts   •   Shift to bypass   •   Right-click for list"
    p.button((right-span,mid-13,span+2,26),("GEOM","OPEN",i),tip,
             "box",count,active=editing,fg=tint,size=15,text_size=11)
    if not layer.use_geometry:
        p.rect(right-span+4,mid,span-6,1.5,ALERT)
    return right-span-3


def controls(p,ctx,mat,top,s):
    from . import interaction, interface
    state = interaction.state(ctx)
    layer = graph.selected(mat)
    flags = masks.include(s.names,layer.geometry_rule)
    w,h = p.w,p.h-top-40
    y = top+8
    p.text(15,y+14,"Geometry mask",INK,14,w-153)
    p.button((w-127,y,54,27),("GEOM","ENABLE"),"Bypass without losing this selection",
             label=f"{sum(flags)}/{len(flags)}" if layer.use_geometry else "Off",
             active=layer.use_geometry,bg=RAISED)
    p.button((w-67,y,52,27),("GEOM","CLOSE"),"Return to painting   •   Esc",label="Done",accent=True)
    y += 36
    items = [("ALL","All"),("NONE","None"),("INVERT","Invert")]
    if w>264:
        items.append(("COPY","Copy"))
        if state.get("part_copy"):
            items.append(("PASTE","Paste"))
    if h<120:
        p.button((15,y,w-30,28),("GEOM","LIST"),"Select mesh parts","box","Mesh names",bg=RAISED)
        return
    cell = (w-56)/len(items)
    for i,(action,label) in enumerate(items):
        p.button((14+cell*i,y,cell-4,26),("GEOM",action),label+" parts",label=label,bg=RAISED)
    p.button((w-41,y,26,26),("GEOM","LIST"),"Search mesh names","search",size=15,bg=RAISED)
    y += 33
    rows = max(1,int((p.h-45-y)/27))
    first,values = interface.window(state,"parts",list(range(len(flags))),rows)
    p.scroll((10,y,w-16,27*rows),"parts",first,len(flags),rows)
    for j,i in enumerate(values):
        center = y+13+j*27
        rect = (13,center-12,w-28,25)
        name = s.names[i] or "(unnamed)"
        highlight = p.hit(rect,("GEOM","PART",i),name+"   •   Shift for only this part   •   Ctrl to exclude only this part")
        if highlight or s.index==i:
            p.rect(*rect,HOVER,4)
        if flags[i]:
            p.rect(18,center-8,16,16,ACTIVE,4)
            p.icon("check",26,center,ACCENT,12)
        else:
            p.rect(18,center-8,16,16,LINE,4)
            p.rect(19,center-7,14,14,FIELD,4)
        p.text(44,center,name,INK if flags[i] else MUTED,12,w-64)
    interface.scrollbar(p,w-8,y,27*rows,len(flags),first,rows,"parts")


def strip(p,ctx,mat,s):
    if ctx.area.type=="IMAGE_EDITOR" and any(a.type=="VIEW_3D" for a in ctx.screen.areas):
        return
    if p.w<200 or p.h<115:
        return
    y = 54
    w = min(386,p.w-24)
    left = (p.w-w)*.5
    p.hit((left,y,w,36))
    p.rect(left,y,w,36,PANEL,7)
    if s.message:
        label = s.message
    elif s.index>=0:
        state = masks.include(s.names,graph.selected(mat).geometry_rule)[s.index]
        label = ("Exclude  " if state else "Include  ")+(s.names[s.index] or "(unnamed)")
    else:
        label = "Click a part   •   Shift-click to isolate" if w>300 else "Click a part"
    p.icon("box",left+19,y+18,ACCENT,16)
    p.text(left+35,y+18,label,INK,12,w-110)
    p.button((left+w-64,y+5,58,26),("GEOM","CLOSE"),"Return to painting   •   Esc",label="Done",bg=RAISED)


CLASSES = SPP_OT_geometry,SPP_OT_hide_excluded,SPP_Part,SPP_UL_parts,SPP_OT_mesh_selection,SPP_OT_end_geometry
