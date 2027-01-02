"""Color Selection in the mask stack, shared by the model and UV view."""
import bpy
import numpy as np
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty

from . import (color_pick, deck, graph, hits, id_maps, id_select, mask_stack, mesh_maps,
               projection, studio, workspace)
from .drawkit import ACCENT, INK, LINE, MUTED, PANEL, RAISED, rgb


_active = {}


def active(ctx):
    return _active.get(ctx.window.as_pointer()) if ctx.window else None


def reset():
    _active.clear()
    id_select._CACHE.clear()


def swatch(code):
    return rgb(bytes(code).hex())


def properties(layout,item):
    colors = id_select.swatches(item.id_colors)
    layout.label(text=item.id_image.name,icon="IMAGE_DATA")
    layout.operator("spp.pick_id",text="Pick colors",icon="EYEDROPPER").edit = True
    if colors:
        grid = layout.grid_flow(columns=2,even_columns=True,align=True)
        for i,code in enumerate(colors):
            op = grid.operator("spp.id_edit",text="#"+bytes(code).hex().upper(),icon="X")
            op.index = i
    for prop in ("id_tolerance","id_hardness","id_value"):
        layout.prop(item,prop,slider=True)
    layout.prop(item,"id_background")


def controls(p,item,y,end):
    from . import interface
    if y+27>end:
        return
    w = p.w
    colors = id_select.swatches(item.id_colors)
    right = min(len(colors),max(0,int((w-151)//25)))
    width = w-30-25*right
    if right<len(colors):
        width -= 30
    p.button((15,y,width,27),("ID","EDIT"),"Pick more colors   •   Ctrl-click to remove","sample",
             "Pick colors",bg=RAISED,size=15)
    x = 15+width
    for i,code in enumerate(colors[:right]):
        x += 5
        tip = "Remove #"+bytes(code).hex().upper()
        hot = p.hit((x,y,20,27),("ID","REMOVE",i),tip)
        p.rect(x-1,y+2,22,23,INK if hot else LINE,5)
        p.rect(x,y+3,20,21,swatch(code),4)
        if hot:
            p.icon("close",x+10,y+13,INK if sum(code)<360 else PANEL,12)
        x += 20
    if right<len(colors):
        p.button((x+3,y,27,27),("POP","FX_VALUES"),"All colors",label="+"+str(len(colors)-right))
    col = (w-37)/2
    y += 32
    if y+27>end:
        return
    interface.bar(p,15,y,col,"Tolerance",item.id_tolerance,"fx_id_tolerance")
    interface.bar(p,22+col,y,col,"Hardness",item.id_hardness,"fx_id_hardness")
    y += 32
    if y+27>end:
        return
    interface.bar(p,15,y,col,"Output",item.id_value,"fx_id_value")
    label = item.bl_rna.properties["id_background"].enum_items[item.id_background].name
    interface.select(p,22+col,y,col,("ID","BACKGROUND"),label,"Background outside the selection")
    y += 32
    if y+27<=end:
        p.button((15,y,col,27),("TOGGLE","spp_preview"),"Solo combined mask",label="Solo mask",
                 active=item.id_data.spp_preview,bg=RAISED)
        p.button((22+col,y,col,27),("FX","FREEZE"),"Replace color selection with a paintable image",
                 "brush","Make paintable",bg=RAISED,size=14)


def overlay(p,session):
    if p.w<168 or p.h<160:
        return
    count = len(session.colors)
    w = min(440,p.w-24)
    x,y = (p.w-w)*.5,p.h-117
    p.rect(x,y,w,60,PANEL,9)
    p.icon("sample",x+20,y+18,ACCENT,16)
    p.text(x+36,y+18,session.label,INK,13,w-128)
    for j,code in enumerate(reversed(session.colors[-4:])):
        p.rect(x+w-29-j*17,y+10,16,16,swatch(code),4)
    if count>4:
        p.text(x+w-105,y+18,"+"+str(count-4),MUTED,11,26)
    tip = "Click to apply   •   Shift add   •   Ctrl remove   •   Enter done   •   Esc cancel"
    if w<398:
        tip = "Shift add   •   Ctrl remove   •   Enter done   •   Esc cancel"
    p.text(x+14,y+42,tip,MUTED,11,w-24)


def command(args):
    if args[0]=="BACKGROUND":
        return bpy.ops.wm.call_menu(name="SPP_MT_id_background")
    if args[0]=="REMOVE":
        return bpy.ops.spp.id_edit("EXEC_DEFAULT",True,index=args[1])
    return bpy.ops.spp.pick_id("INVOKE_DEFAULT",True,edit=args[0]=="EDIT")


class SPP_MT_id_background(bpy.types.Menu):
    bl_label = "Selection background"

    def draw(self,context):
        item = mask_stack.active(graph.selected(studio.material(context)))
        if item and item.id_image:
            self.layout.prop(item,"id_background",expand=True)


class SPP_OT_id_edit(bpy.types.Operator):
    bl_idname = "spp.id_edit"
    bl_label = "Remove ID Color"
    bl_description = "Remove this color from the selection"
    bl_options = {"UNDO"}
    index: IntProperty(min=0,options={"SKIP_SAVE"})

    def execute(self,ctx):
        mat = studio.material(ctx)
        item = mask_stack.active(graph.selected(mat)) if mat else None
        if not item or not item.id_image:
            return {"CANCELLED"}
        colors = id_select.swatches(item.id_colors)
        if not 0<=self.index<len(colors):
            return {"CANCELLED"}
        colors.pop(self.index)
        item.id_colors = id_select.encode(colors)
        deck.refresh(ctx)
        return {"FINISHED"}


def uv_at(ctx,event,mat,image):
    """Use raw image coordinates even if color management changes the display."""
    for area in ctx.screen.areas:
        if area.type not in {"VIEW_3D","IMAGE_EDITOR"}:
            continue
        with workspace.override(ctx,area):
            r = ctx.region
            x,y = event.mouse_x-r.x,event.mouse_y-r.y
            if not (0<=x<r.width and 0<=y<r.height):
                continue
            if area.type=="IMAGE_EDITOR":
                if ctx.space_data.image!=image:
                    raise ValueError("Pick in the model or unpin the ID map view")
                return r.view2d.region_to_view(x,y)
            hit = hits.surface(ctx,(x,y))
            if not hit or hit.material()!=mat:
                raise ValueError("Click on "+mat.spp_set)
            obj = hit.obj.evaluated_get(ctx.evaluated_depsgraph_get())
            return color_pick.lookup(obj.data,hit.face,np.asarray(hit.point))
    raise ValueError("Click the model or UV map")


class SPP_OT_pick_id(bpy.types.Operator):
    bl_idname = "spp.pick_id"
    bl_label = "Color Selection"
    bl_description = ("Pick directly on the model or UV. Shift adds colors, Ctrl removes. "
                      "An ID map is automatically baked when missing")
    bl_options = {"UNDO","BLOCKING","INTERNAL"}
    edit: BoolProperty(default=False,options={"SKIP_SAVE"})
    codes: StringProperty(options={"SKIP_SAVE","HIDDEN"})
    source: EnumProperty(items=[("CURRENT","Current","Use the current ID map or bake one if missing"),
                               *id_maps.SOURCES],default="CURRENT",options={"SKIP_SAVE"})

    @classmethod
    def poll(cls,ctx):
        mat = studio.material(ctx)
        return bool(mat and graph.selected(mat) and not mat.library and ctx.mode in {"OBJECT","PAINT_TEXTURE"}
                    and not ctx.scene.spp_paint.quick and not active(ctx))

    def prepare(self,ctx):
        mat = self.mat = studio.material(ctx)
        self.before = (mat.spp_mesh_index,mat.spp_display_channel,mat.spp_preview)
        self.added = self.created = False
        self.index = -1
        self.colors = []
        if self.edit:
            item = mask_stack.active(graph.selected(mat))
            if not item or not item.id_image:
                raise ValueError("Select a Color Selection effect")
            self.colors = id_select.swatches(item.id_colors)
            self.index = next((i for i,m in enumerate(mat.spp_mesh_maps)
                               if m.usage==0 and m.image==item.id_image),-1)
            if self.index<0:
                entry = mat.spp_mesh_maps.add()
                entry.name,entry.image,entry.usage,entry.origin = "Color ID",item.id_image,0,"Selection"
                self.index = len(mat.spp_mesh_maps)-1
                self.added = True
        elif self.source=="CURRENT":
            self.index = id_maps.find(mat)
        if self.index<0:
            ob = ctx.active_object.evaluated_get(ctx.evaluated_depsgraph_get())
            mode = "AUTO" if self.source=="CURRENT" else self.source
            px,name = id_maps.bake(ob,ctx.active_object.active_material_index,int(mat.spp_size),mode)
            mesh_maps.add(mat,0,px,name)
            self.index = len(mat.spp_mesh_maps)-1
            self.added = self.created = True
        entry = mat.spp_mesh_maps[self.index]
        self.image = entry.image
        if min(self.image.size)<1 or max(self.image.size)>4096:
            raise ValueError("Choose a Color ID map up to 4096 px per side")
        self.label = "Pick colors   /   "+(entry.origin or entry.name)

    def restore(self,ctx,keep=False):
        mat = self.mat
        discard = None
        try:
            if self.added and (not keep or not self.created):
                image = mat.spp_mesh_maps[self.index].image
                mat.spp_mesh_maps.remove(self.index)
                if self.created:
                    discard = image
                self.added = False
            mat.spp_mesh_index,mat.spp_display_channel,mat.spp_preview = self.before
            graph.mask_preview(mat,ctx)
        except ReferenceError:
            pass
        workspace.sync(ctx)
        if discard and not discard.users:
            bpy.data.images.remove(discard)
        deck.refresh(ctx)

    def commit(self,ctx):
        layer = graph.selected(self.mat)
        i = id_select.apply(layer,self.image,self.codes,edit=self.edit)
        self.restore(ctx,True)
        mask_stack.select(ctx,layer,i,paint=False)
        deck.refresh(ctx)
        return {"FINISHED"}

    def execute(self,ctx):
        try:
            self.prepare(ctx)
            return self.commit(ctx)
        except (RuntimeError,ValueError) as exc:
            self.restore(ctx)
            self.report({"ERROR"},str(exc)[:180])
            return {"CANCELLED"}

    def invoke(self,ctx,event):
        from . import interface
        try:
            self.prepare(ctx)
            self.data = projection.rgba(self.image)
        except (RuntimeError,ValueError) as exc:
            self.restore(ctx)
            self.report({"WARNING"},str(exc)[:180])
            return {"CANCELLED"}
        self.subject = interface.subject(ctx)
        self.window_id = ctx.window.as_pointer()
        _active[self.window_id] = self
        self.mat.spp_mesh_index = self.index
        self.mat.spp_preview = False
        self.mat.spp_display_channel = "MESH"
        graph.mask_preview(self.mat,ctx)
        workspace.sync(ctx)
        deck.refresh(ctx)
        ctx.window.cursor_modal_set("EYEDROPPER")
        ctx.workspace.status_text_set("Click to select   •   Shift add   •   Ctrl remove   •   Enter apply   •   Esc cancel")
        ctx.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def close(self,ctx):
        _active.pop(self.window_id,None)
        self.data = None
        ctx.window.cursor_modal_restore()
        ctx.workspace.status_text_set(None)

    def cancel(self,ctx):
        self.close(ctx)
        self.restore(ctx)

    def modal(self,ctx,event):
        from . import interface
        if (event.type in {"ESC","RIGHTMOUSE","WINDOW_DEACTIVATE"} or
                interface.subject(ctx)!=self.subject or active(ctx) is not self):
            self.cancel(ctx)
            return {"CANCELLED"}
        if event.type in {"MIDDLEMOUSE","WHEELUPMOUSE","WHEELDOWNMOUSE","TRACKPADPAN","TRACKPADZOOM"}:
            return {"PASS_THROUGH"}
        if event.value!="PRESS" or event.type not in {"LEFTMOUSE","RET","NUMPAD_ENTER","BACK_SPACE"}:
            return {"RUNNING_MODAL"}
        try:
            if event.type=="BACK_SPACE":
                if self.colors:
                    self.colors.pop()
                deck.refresh(ctx)
                return {"RUNNING_MODAL"}
            if event.type=="LEFTMOUSE":
                uv = uv_at(ctx,event,self.mat,self.image)
                value = id_select.sample(self.data,uv)
                if event.ctrl:
                    if value in self.colors:
                        self.colors.remove(value)
                elif value not in self.colors:
                    if len(self.colors)>=id_select.LIMIT:
                        raise ValueError("Choose up to 32 colors")
                    self.colors.append(value)
                if event.shift or event.ctrl:
                    self.label = f"{len(self.colors)} selected   /   #"+bytes(value).hex().upper()
                    deck.refresh(ctx)
                    return {"RUNNING_MODAL"}
            if not self.colors and not self.edit:
                raise ValueError("Pick at least one color")
            self.codes = id_select.encode(self.colors)
        except ValueError as exc:
            self.label = str(exc)
            deck.refresh(ctx)
            return {"RUNNING_MODAL"}
        self.close(ctx)
        try:
            return self.commit(ctx)
        except (RuntimeError,ValueError) as exc:
            self.restore(ctx)
            self.report({"WARNING"},str(exc)[:180])
            return {"CANCELLED"}


CLASSES = (SPP_MT_id_background,SPP_OT_id_edit,SPP_OT_pick_id)
