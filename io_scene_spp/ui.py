import traceback
import bpy
from bpy.props import (FloatProperty, BoolProperty, CollectionProperty, EnumProperty, FloatVectorProperty,
                       IntProperty, PointerProperty, StringProperty)
from bpy_extras.io_utils import ImportHelper
from bpy.app.handlers import persistent

from . import graph, importer, projection, replay
from .graph import selected

SIZES = [(str(1<<n),str(1<<n)+" px","") for n in range(8,13)]


def material(context):
    obj = context.active_object
    if obj and obj.type=="MESH" and obj.active_material and obj.active_material.spp_ready:
        return obj.active_material


class SPP_Source(bpy.types.PropertyGroup):
    depth: IntProperty()
    folder: BoolProperty()
    enabled: BoolProperty()
    masked: BoolProperty()
    fill: BoolProperty()
    initial: BoolProperty()
    paint_ops: StringProperty(options={'HIDDEN'})
    mask_ops: StringProperty(options={'HIDDEN'})


class SPP_OT_import(bpy.types.Operator,ImportHelper):
    bl_idname = "import_scene.painter_spp"
    bl_label = "Import Painter Project"
    bl_options = {"UNDO"}
    filename_ext = ".spp"
    filter_glob: StringProperty(default="*.spp", options={"HIDDEN"})
    target: EnumProperty(name="Destination", items=[
        ("NEW","New mesh","Create Painter's triangulated model without rigging"),
        ("PARTS","Separate objects","Group the original mesh parts by object name"),
        ("MATCH","Active mesh • matching slots","Use object-level materials for exact names with cached maps only")])
    size: EnumProperty(name="Maximum map size",items=SIZES+[("8192","8192 px","High memory usage")],default="2048")
    normals: EnumProperty(name="Normal format",items=[
        ("AUTO","Infer from project","Interpret normalMapSyscoord 0 as DirectX and 1 as OpenGL"),
        ("DX","DirectX","Invert green for Blender"),("GL","OpenGL","Use green as stored")])

    @classmethod
    def poll(cls,context):
        return context.mode=='OBJECT'

    def execute(self,context):
        try:
            obj,n,count,missing = importer.apply(context,self.filepath,int(self.size),self.target,self.normals)
        except Exception as exc:
            traceback.print_exc()
            self.report({"ERROR"},f"Cannot read project: {str(exc)[:230]}")
            return {"CANCELLED"}
        result=f"{obj.name} • {n} materials, {count} packed maps"
        if missing:
            self.report({"WARNING"},result+f", {len(missing)} uncached sets. See Painter panel.")
        else:
            self.report({"INFO"},result)
        return {"FINISHED"}


def end_paint(context):
    if context.mode=='PAINT_TEXTURE':
        bpy.ops.object.mode_set(mode="OBJECT")
    obj=context.active_object
    if obj and obj.type=="MESH":
        mesh=obj.data
        attr=mesh.attributes.get(".spp_restore_selection")
        if attr and "_spp_old_face_mask" in mesh:
            import numpy as np
            values=np.empty(len(mesh.polygons),bool)
            attr.data.foreach_get("value",values)
            mesh.use_paint_mask=bool(mesh["_spp_old_face_mask"])
            mesh.polygons.foreach_set("select",values)
            mesh.attributes.remove(attr)
            del mesh["_spp_old_face_mask"]
            mesh.update()


def start_paint(context, mat, mask):
    layer=selected(mat)
    image=layer.mask if mask else layer.paint
    if not image:
        raise ValueError("No paint target")
    nodes=mat.node_tree.nodes
    n=nodes[f"SPP {mat.spp_index} "+("mask" if mask else "paint")]
    for other in nodes:
        other.select=False
    nodes.active=n
    n.select=True
    # Material mode uses each slot's active texture. Use a single canvas and
    # the material's UV faces only to avoid painting onto other avatar sets.
    obj=context.active_object
    end_paint(context)
    if len(obj.material_slots)>1:
        if obj.data.users>1:
            raise ValueError("Make this mesh single-user before applying a face paint selection")
        faces=obj.data.polygons
        import numpy as np
        ids=np.empty(len(faces),dtype=np.int32)
        faces.foreach_get("material_index",ids)
        selection=np.empty(len(faces),dtype=np.bool_)
        faces.foreach_get("select",selection)
        attr=obj.data.attributes.new(".spp_restore_selection","BOOLEAN","FACE")
        attr.data.foreach_set("value",selection)
        obj.data["_spp_old_face_mask"]=obj.data.use_paint_mask
        obj.data.use_paint_mask=True
        faces.foreach_set("select",ids==obj.active_material_index)
        obj.data.update()
    settings=context.tool_settings.image_paint
    settings.mode="IMAGE"
    settings.canvas=image
    bpy.ops.object.mode_set(mode="TEXTURE_PAINT")
    if context.area and context.area.type=='VIEW_3D':
        context.space_data.shading.type="MATERIAL"


ACTIONS = [
    ("PAINT","Paint layer"),("FILL","Fill layer"),("MASK_BLACK","Black mask"),
    ("MASK_WHITE","White mask"),("UP","Move up"),("DOWN","Move down"),("DELETE","Delete layer"),
    ("BRUSH","Paint color"),("MASK","Paint mask"),("SAVE","Pack edits"),
    ("RECOVER","Reconstruct paint or mask in an editable layer"),
    ("REUSE","Copy original fill settings"),("EXIT","Exit painting")]


@persistent
def pack_edits(_path=None):
    count=0
    for m in bpy.data.materials:
        if m.library or not m.spp_ready:
            continue
        for layer in m.spp_layers:
            for im in (layer.paint,layer.mask):
                if im and im.is_dirty and im.packed_file and not im.library:
                    im.pack()
                    count+=1
    return count


class SPP_OT_edit(bpy.types.Operator):
    bl_idname = "spp.edit"
    bl_label = "Edit Painter Layers"
    bl_options = {"UNDO"}
    action: EnumProperty(items=[(k,n,n) for k,n in ACTIONS])

    @classmethod
    def poll(cls,context):
        return material(context) is not None and context.mode in {"OBJECT","PAINT_TEXTURE"}

    @classmethod
    def description(cls,context,props):
        return dict(ACTIONS).get(props.action,"Edit layer")

    def execute(self,context):
        mat=material(context)
        layer=selected(mat)
        action=self.action
        size=int(mat.spp_size)
        try:
            if action=="EXIT":
                end_paint(context)
            elif action=="SAVE":
                count=pack_edits()
                self.report({"INFO"},f"Packed {count} edited images. Save the .blend to keep changes.")
            elif action in {"BRUSH","MASK"} and layer:
                start_paint(context,mat,action=="MASK")
            else:
                end_paint(context)
                if action=="PAINT":
                    image=graph.make_image(mat.spp_set+" • Paint",size)
                    graph.add_layer(mat,"Paint",paint=image)
                elif action=="FILL":
                    graph.add_layer(mat,"Fill")
                elif action=="RECOVER":
                    row=mat.spp_source[mat.spp_source_index]
                    layer=replay.recover(context.active_object,row)
                    what="color + mask" if layer.mask and layer.paint else "mask" if layer.mask else "color"
                    self.report({"INFO"},"Approximate "+what+" above snapshot. Check mask and brush edges.")
                elif action=="REUSE":
                    row=mat.spp_source[mat.spp_source_index]
                    if not row.fill:
                        raise ValueError("This entry has no supported solid fill")
                    layer=graph.add_layer(mat,row.name.split("  [")[0])
                    replay.apply_values(mat,row,layer)
                    self.report({"INFO"},"Copied solid values only. Original masks and effects are not applied.")
                elif not layer:
                    return {"CANCELLED"}
                elif action in {"MASK_WHITE","MASK_BLACK"} and not layer.mask:
                    layer.mask=graph.make_image(layer.name+" • Mask",size,float(action=="MASK_WHITE"))
                elif action in {"UP","DOWN","DELETE"}:
                    i=mat.spp_index
                    if action=="DELETE":
                        mat.spp_layers.remove(i)
                        mat.spp_index=max(0,min(i,len(mat.spp_layers)-1))
                    else:
                        j=min(len(mat.spp_layers)-1,max(0,i+(1 if action=="DOWN" else -1)))
                        mat.spp_layers.move(i,j)
                        mat.spp_index=j
                    graph.build(mat)
        except Exception as exc:
            traceback.print_exc()
            self.report({"ERROR"},str(exc)[:220])
            return {"CANCELLED"}
        return {"FINISHED"}


class SPP_UL_layers(bpy.types.UIList):
    def draw_item(self,context,layout,data,item,icon,active_data,active_propname,index):
        layout.prop(item,"visible",text="",icon="HIDE_OFF" if item.visible else "HIDE_ON",emboss=False)
        layout.prop(item,"name",text="",emboss=False,icon="BRUSH_DATA" if item.paint else "COLOR")
        if item.mask:
            layout.label(text="",icon="MOD_MASK")


class SPP_UL_source(bpy.types.UIList):
    def draw_item(self,context,layout,data,item,icon,active_data,active_propname,index):
        layout.active=item.enabled
        layout.label(text="   "*min(item.depth,10)+item.name,
                     icon="FILE_FOLDER" if item.folder else ("COLOR" if item.fill else "DOT"))


def button(row,action,text,icon="NONE"):
    row.operator("spp.edit",text=text,icon=icon).action=action


class SPP_PT_layers(bpy.types.Panel):
    bl_idname="SPP_PT_layers"
    bl_label="Avatar Layers"
    bl_space_type="VIEW_3D"
    bl_region_type="UI"
    bl_category="Painter"

    def draw(self,context):
        layout=self.layout
        layout.operator("import_scene.painter_spp",text="Import .spp",icon="IMPORT")
        m=material(context)
        ob=context.active_object
        if ob and ob.type=="MESH" and len(ob.material_slots)>1:
            layout.template_list("MATERIAL_UL_matslots","spp",ob,"material_slots",ob,"active_material_index",rows=3)
        if not m:
            layout.label(text="Select an imported material.")
            return
        layout.label(text=m.spp_set,icon="MATERIAL")
        if not graph.get_image(m,1):
            layout.label(text="No saved Base Color",icon="INFO")
        if context.mode=="PAINT_TEXTURE":
            settings=context.tool_settings.image_paint
            if settings.canvas:
                layout.label(text="Painting • "+settings.canvas.name,icon="BRUSH_DATA")
            prefs=settings.unified_paint_settings
            if settings.brush:
                layout.prop(prefs if prefs.use_unified_color else settings.brush,"color",text="Brush")
                layout.prop(prefs if prefs.use_unified_size else settings.brush,"size",text="Radius")
                layout.prop(prefs if prefs.use_unified_strength else settings.brush,"strength",slider=True)
            button(layout,"EXIT","Exit painting","BACK")
        layout.prop(m,"spp_size")
        row=layout.row(align=True)
        button(row,"PAINT","Paint layer","BRUSH_DATA")
        button(row,"FILL","Fill layer","COLOR")
        if m.spp_layers:
            row=layout.row()
            row.template_list("SPP_UL_layers","",m,"spp_layers",m,"spp_index",rows=4)
            col=row.column(align=True)
            button(col,"UP","","TRIA_UP")
            button(col,"DOWN","","TRIA_DOWN")
            button(col,"DELETE","","X")
        layer=selected(m)
        if layer:
            box=layout.box()
            if m.spp_preview and not layer.mask:
                box.prop(m,"spp_preview",text="Turn off mask preview",toggle=True)
            box.prop(layer,"opacity",slider=True)
            if layer.use_color:
                box.prop(layer,"blend",text="")
            for key,label,*_ in graph.CHANNEL_INFO:
                row=box.row(align=True)
                row.prop(layer,"use_"+key,text=label)
                if getattr(layer,"use_"+key):
                    if key=="color" and layer.paint:
                        button(row,"BRUSH","Paint","BRUSH_DATA")
                    else:
                        row.prop(layer,key,text="")
            if layer.mask:
                row=box.row(align=True)
                row.prop(layer,"use_mask")
                row.prop(layer,"invert")
                box.prop(m,"spp_preview",toggle=True)
                button(box,"MASK","Paint mask","MOD_MASK")
            else:
                row=box.row(align=True)
                button(row,"MASK_WHITE","+ White mask")
                button(row,"MASK_BLACK","+ Black mask")
                box.operator("spp.mask_selection",icon="FACESEL")
        layout.label(text="Saved composite",icon="IMAGE_DATA")
        base=graph.get_image(m,1)
        summary=f"{base.size[0]} px • " if base else ""
        layout.label(text=summary+str(sum(bool(graph.get_image(m,f)) for f in graph.CHANNELS))+" maps")
        button(layout,"SAVE","Pack edits now","PACKAGE")


class SPP_PT_stamps(bpy.types.Panel):
    bl_label="Decals & Stencils"
    bl_idname="SPP_PT_stamps"
    bl_parent_id="SPP_PT_layers"
    bl_space_type="VIEW_3D"
    bl_region_type="UI"
    bl_category="Painter"

    @classmethod
    def poll(cls,context):
        return material(context) is not None

    def draw(self,context):
        m=material(context)
        layout=self.layout
        row=layout.row(align=True)
        row.prop(m,"spp_stamp",text="")
        row.operator("spp.load_image",text="",icon="FILE_FOLDER")
        if not m.spp_stamp:
            layout.label(text="Choose an image to project")
            return
        layout.prop(m,"spp_width",slider=True)
        layout.prop(m,"spp_angle")
        layout.prop(m,"spp_depth")
        if context.mode!="OBJECT":
            layout.label(text="Return to Object Mode to place")
        layout.operator("spp.project",text="Place color decal",icon="IMAGE_DATA").mode="DECAL"
        layout.label(text="Paint through a new stencil")
        row=layout.row(align=True)
        row.operator("spp.project",text="Brightness").mode="LUMA"
        row.operator("spp.project",text="Alpha").mode="ALPHA"
        layout.label(text="Wheel size • Shift + wheel rotate")
        layout.label(text="Click to place • Esc to cancel")


class SPP_PT_reference(bpy.types.Panel):
    bl_label="Original Painter Stack"
    bl_idname="SPP_PT_reference"
    bl_parent_id="SPP_PT_layers"
    bl_space_type="VIEW_3D"
    bl_region_type="UI"
    bl_category="Painter"
    bl_options={"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls,context):
        return material(context) is not None

    def draw(self,context):
        m=material(context)
        layout=self.layout
        layout.label(text="Reference • saved result is combined")
        layout.template_list("SPP_UL_source","",m,"spp_source",m,"spp_source_index",rows=7)
        if m.spp_source:
            row=m.spp_source[m.spp_source_index]
            if row.paint_ops or row.mask_ops:
                button(layout,"RECOVER","Recover marks as new layer","BRUSH_DATA")
                layout.label(text="Approximate • omits effects")
        if m.spp_source and m.spp_source[m.spp_source_index].fill:
            button(layout,"REUSE","Copy solid values to new fill","DUPLICATE")
            layout.label(text="Excludes masks and effects")
        if m.spp_report:
            layout.label(text="Text Editor • "+m.spp_report.name,icon="TEXT")


def menu(self,context):
    self.layout.operator("import_scene.painter_spp",text="Substance Painter Project (.spp)")


CLASSES=(graph.SPP_Layer,SPP_Source,SPP_OT_import,SPP_OT_edit,SPP_UL_layers,SPP_UL_source,
         projection.SPP_OT_image,projection.SPP_OT_project,projection.SPP_OT_selection,
         SPP_PT_layers,SPP_PT_stamps,SPP_PT_reference)
PROPS={
    "spp_layers":CollectionProperty(type=graph.SPP_Layer),
    "spp_preview":BoolProperty(name="Preview mask only",update=graph.mask_preview),
    "spp_index":IntProperty(default=0,update=graph.mask_preview),
    "spp_source":CollectionProperty(type=SPP_Source),
    "spp_source_index":IntProperty(default=0),
    "spp_stamp":PointerProperty(name="Projection source",type=bpy.types.Image),
    "spp_width":FloatProperty(name="Width / model",default=.15,min=.001,max=2,subtype="FACTOR"),
    "spp_depth":FloatProperty(name="Depth / width",default=.4,min=.001,max=4),
    "spp_angle":FloatProperty(name="Angle",default=0,subtype="ANGLE"),
    "spp_ready":BoolProperty(default=False),
    "spp_set":StringProperty(),
    "spp_uid":StringProperty(),
    "spp_size":EnumProperty(name="New layer size",items=SIZES,default="2048"),
    "spp_diffuse":FloatVectorProperty(size=3,subtype="COLOR"),
    "spp_report":PointerProperty(type=bpy.types.Text),
}


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    for name,prop in PROPS.items():
        setattr(bpy.types.Material,name,prop)
    bpy.types.TOPBAR_MT_file_import.append(menu)
    bpy.app.handlers.save_pre.append(pack_edits)


def unregister():
    bpy.app.handlers.save_pre.remove(pack_edits)
    bpy.types.TOPBAR_MT_file_import.remove(menu)
    for name in PROPS:
        delattr(bpy.types.Material,name)
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
