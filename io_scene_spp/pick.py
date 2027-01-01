"""One-click polygon, island and part masks. Cross-set replay is always explicit."""
import bpy
import numpy as np
from bpy.props import EnumProperty, IntProperty
from .workspace import viewport
from . import graph, mask_tools, patterns, replay, color_pick, hits, workspace
from .projection import fragments


KINDS=[("FACE","Face","The clicked polygon"),("ISLAND","UV island","Connected UV edges"),
       ("MESH","Connected part","Triangles sharing edges by position"),
       ("OBJECT","Object","Active material on this object"),
       ("COLOR","Image color","Pick matching image pixels at the clicked UV"),
       ("POLYGON","Polygon","Original polygon from the project or the current Blender face"),
       ("PART","Mesh part","Recorded mesh part in the active set, or connected geometry")]


def mask_for_face(obj,face,size,kind):
    mesh=obj.data
    if not 0<=face<len(mesh.polygons) or mesh.polygons[face].material_index!=obj.active_material_index:
        raise ValueError("Choose a face on the active material")
    target=replay.Target(obj)
    ids=np.empty(len(mesh.loop_triangles),np.int32)
    mesh.loop_triangles.foreach_get("polygon_index",ids)
    slots=np.empty(len(mesh.polygons),np.int32)
    mesh.polygons.foreach_get("material_index",slots)
    faces=ids[slots[ids]==obj.active_material_index]
    group=np.flatnonzero(faces==face)
    if not len(group):
        raise ValueError("This face has no triangles")
    if kind=="OBJECT":
        group=range(len(faces))
    elif kind in {"MESH","ISLAND","POLYGON","PART"}:
        group=target.connected(group[0],{"MESH":2,"ISLAND":3,"POLYGON":0,"PART":4}[kind])
    out=np.zeros((size,size),np.float32)
    for idx in group:
        for y,x,w in fragments(target.uv[idx],size):
            out[y,x]=1
    if not out.any():
        raise ValueError("No matching pixels in the first UV tile. Try a higher mask resolution")
    return out


def fill(obj,face,kind,action,mat=None):
    if mat is None:
        mat=obj.active_material
    layer=graph.selected(mat)
    size=layer.mask.size[0] if layer and layer.mask else int(mat.spp_size)
    if size>4096 or (layer and layer.mask and size!=layer.mask.size[1]):
        raise ValueError("Use a square mask up to 4096 px")
    a=mask_for_face(obj,face,size,kind)
    title=next(name for key,name,_ in KINDS if key==kind)
    if action=="SUBTRACT" and not (layer and layer.mask):
        a=1-a
    im=graph.packed(title+" • Mask",patterns.mask_pixels(a))
    if not layer:
        return graph.add_layer(mat,title,mask=im)
    mask_tools.add_mask(mat,layer,im,title,action)
    return layer


class SPP_OT_pick(bpy.types.Operator):
    bl_idname="spp.pick_mask"
    bl_label="Pick Mask on Model"
    bl_description="Click the active material to add a paintable region mask. Shift-click subtracts"
    bl_options={"UNDO","BLOCKING"}
    action: EnumProperty(items=[("ADD","Add",""),("SUBTRACT","Subtract",""),("MIX","Replace",""),
                               ("NEW","Recolor","Create a fill using the sampled color range")])

    @classmethod
    def poll(cls,context):
        ob=context.active_object
        return bool(ob and ob.type=="MESH" and ob.active_material and ob.active_material.spp_ready
                    and viewport(context) is not None and context.mode in {"OBJECT","PAINT_TEXTURE"})

    def invoke(self,context,event):
        self.area=viewport(context)
        self.region=next(r for r in self.area.regions if r.type=="WINDOW")
        self.view=self.area.spaces.active.region_3d
        self.object=context.active_object
        self.slot=self.object.active_material_index
        self.kind=self.object.active_material.spp_pick_mode
        prompt="Pick a color on " if self.kind=="COLOR" else "Pick a face on "
        hint="" if self.action=="NEW" else "   •   Shift subtracts"
        self.area.header_text_set(prompt+self.object.active_material.spp_set+hint+"   •   Esc cancels")
        context.window.cursor_modal_set("EYEDROPPER")
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def cancel(self,context):
        context.window.cursor_modal_restore()
        self.area.header_text_set(None)
        self.area.tag_redraw()

    def modal(self,context,event):
        if event.type in {"ESC","RIGHTMOUSE","WINDOW_DEACTIVATE"}:
            self.cancel(context)
            return {"CANCELLED"}
        if context.active_object!=self.object or self.object.active_material_index!=self.slot:
            self.cancel(context)
            return {"CANCELLED"}
        if event.type!="LEFTMOUSE" or event.value!="PRESS":
            return {"RUNNING_MODAL"}
        mouse=(event.mouse_x-self.region.x,event.mouse_y-self.region.y)
        if not (0<=mouse[0]<self.region.width and 0<=mouse[1]<self.region.height):
            return {"RUNNING_MODAL"}
        try:
            from . import interaction
            if interaction.blocked(context,self.region,*mouse):
                return {"RUNNING_MODAL"}
            with workspace.override(context,self.area):
                hit=hits.surface(context,mouse)
            if not hit or hit.obj!=self.object or hit.slot!=self.slot:
                self.report({"WARNING"},"Pick a visible face of the active material")
                return {"RUNNING_MODAL"}
            obj=self.object.evaluated_get(context.evaluated_depsgraph_get())
            face,point=hit.face,hit.point
            action="SUBTRACT" if event.shift and self.action!="NEW" else self.action
            if self.kind=="COLOR":
                color_pick.fill(obj,self.object.active_material,face,point,action)
            else:
                fill(obj,face,self.kind,action,self.object.active_material)
            if context.mode=="PAINT_TEXTURE":
                from .ui import end_paint
                end_paint(context)
            workspace.sync(context)
            self.cancel(context)
            return {"FINISHED"}
        except Exception as exc:
            self.cancel(context)
            self.report({"ERROR"},str(exc)[:180])
            return {"CANCELLED"}


class SPP_OT_transfer(bpy.types.Operator):
    bl_idname="spp.transfer_marks"
    bl_label="Replay Marks on Another Material"
    bl_description="Try this row on the chosen set and create an independent copy if the marks hit"
    bl_options={"UNDO"}
    slot: IntProperty(min=0)

    @classmethod
    def poll(cls,context):
        obj=context.active_object
        return bool(context.mode=="OBJECT" and obj and obj.type=="MESH" and
                    obj.active_material and obj.active_material.spp_ready and obj.active_material.spp_source)

    def execute(self,context):
        obj=context.active_object
        old=obj.active_material_index
        if self.slot>=len(obj.material_slots) or self.slot==old:
            return {"CANCELLED"}
        src=obj.active_material
        row=src.spp_source[src.spp_source_index]
        dst=obj.material_slots[self.slot].material
        if not dst or dst==src or not dst.spp_ready:
            return {"CANCELLED"}
        try:
            obj.active_material_index=self.slot
            layer=replay.recover(obj,row)
            layer.note="Replayed from "+src.spp_set+" • Check placement"
            self.report({"INFO"},"Recovered an approximate copy on "+dst.spp_set)
            return {"FINISHED"}
        except Exception as exc:
            obj.active_material_index=old
            self.report({"WARNING"},str(exc)[:160])
            return {"CANCELLED"}


def pick_ui(layout,mat):
    layout.prop(mat,"spp_pick_mode",text="Pick region")
    if mat.spp_pick_mode=="COLOR":
        color_pick.draw(layout,mat)
        if not color_pick.source(mat):
            return
    row=layout.row(align=True)
    row.operator("spp.pick_mask",text="Add mask").action="ADD"
    row.operator("spp.pick_mask",text="Subtract").action="SUBTRACT"
    row.operator("spp.pick_mask",text="Replace").action="MIX"


def transfer_ui(layout,obj,mat):
    targets=[(i,s.material) for i,s in enumerate(obj.material_slots)
             if s.material and s.material!=mat and s.material.spp_ready]
    if not targets:
        return
    layout.prop(mat,"spp_show_targets",toggle=True)
    if mat.spp_show_targets:
        layout.label(text="Choose where to replay a copy")
        for i,dst in targets:
            layout.operator("spp.transfer_marks",text=dst.spp_set,icon="MATERIAL").slot=i
