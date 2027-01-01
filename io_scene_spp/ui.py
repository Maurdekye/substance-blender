import traceback
import bpy
from bpy.props import (FloatProperty, BoolProperty, CollectionProperty, EnumProperty, FloatVectorProperty,
                       IntProperty, PointerProperty, StringProperty)
from bpy_extras.io_utils import ImportHelper
from bpy.app.handlers import persistent

from . import graph, importer, projection, replay, library, folders, rebuild, mask_tools, channels, exporter, mesh_maps, projectors, stencils, pick, anchors, brush_assets, mask_history, fills, paint_history, slot_tools, snapshot
from .graph import selected

SIZES = [(str(1<<n),str(1<<n)+" px","") for n in range(8,13)]


def material(context):
    obj = context.active_object
    if obj and obj.type=="MESH" and obj.active_material and obj.active_material.spp_ready:
        return obj.active_material


class SPP_Swatch(bpy.types.PropertyGroup):
    color: FloatVectorProperty(name="Recorded color",size=3,subtype="COLOR",min=0,max=1)


class SPP_OT_swatch(bpy.types.Operator):
    bl_idname="spp.source_color"
    bl_label="Use Recorded Color"
    bl_description="Make a fill with this stroke color and a black mask. Paint the mask white to reveal it"
    bl_options={"UNDO"}
    index: IntProperty(min=0)

    @classmethod
    def poll(cls,context):
        return bool(material(context) and context.mode=="OBJECT")

    def execute(self,context):
        mat=material(context)
        row=mat.spp_source[mat.spp_source_index]
        if self.index>=len(row.swatches):
            return {"CANCELLED"}
        name=row.name.split("  [")[0]+" • Repaint"
        image=graph.make_image(name+" • Mask",int(mat.spp_size),0)
        layer=graph.add_layer(mat,name,mask=image)
        layer.color=row.swatches[self.index].color
        return {"FINISHED"}


class SPP_Source(bpy.types.PropertyGroup):
    swatches: CollectionProperty(type=SPP_Swatch)
    inputs: CollectionProperty(type=library.SPP_Input)
    depth: IntProperty()
    folder: BoolProperty()
    enabled: BoolProperty()
    masked: BoolProperty()
    mask_enabled: BoolProperty(default=True)
    has_effect: BoolProperty()
    opacity: FloatProperty(min=0,max=1,default=1)
    fill: BoolProperty()
    initial: BoolProperty()
    tip_settings: StringProperty(options={'HIDDEN'})
    paint_ops: StringProperty(options={'HIDDEN'})
    paint_breaks: StringProperty(options={'HIDDEN'})
    mask_breaks: StringProperty(options={'HIDDEN'})
    mask_ops: StringProperty(options={'HIDDEN'})
    mask_plan: StringProperty(options={'HIDDEN'})
    blank: BoolProperty()
    height_pattern: StringProperty(options={"HIDDEN"})


class SPP_Unassigned(bpy.types.PropertyGroup):
    uid: StringProperty()
    spp_source: CollectionProperty(type=SPP_Source)
    spp_source_index: IntProperty(min=0)


class SPP_UL_unassigned(bpy.types.UIList):
    def draw_item(self,context,layout,data,item,icon,active_data,active_propname,index):
        layout.label(text=item.name,icon="MATERIAL")
        layout.label(text=f"{len(item.spp_source)} rows")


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
    inputs: BoolProperty(name="Pack original layer images",default=True,
                         description="Keep embedded bitmaps, masks and brush images alongside saved maps")
    unassigned: BoolProperty(name="Read unassigned sets",default=True,
        description="List source stacks without matching material IDs separately. No slots are assigned")
    maps: EnumProperty(name="Mesh map cap",items=[("0","Skip mesh maps","Load later in the Mesh Maps panel")]+mesh_maps.SIZES,
                       default="0")
    normals: EnumProperty(name="Normal format",items=[
        ("AUTO","Infer from project","Interpret normalMapSyscoord 0 as DirectX and 1 as OpenGL"),
        ("DX","DirectX","Invert green for Blender"),("GL","OpenGL","Use green as stored")])

    @classmethod
    def poll(cls,context):
        return context.mode=='OBJECT'

    def execute(self,context):
        try:
            obj,n,count,missing = importer.apply(context,self.filepath,int(self.size),self.target,self.normals,self.inputs,int(self.maps),self.unassigned)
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
    paint_history.restore_colors(context.scene)
    stencils.clear(context.scene)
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


def start_paint(context, mat, mask, item=None,channel="color"):
    layer=selected(mat)
    image=layer.masks[item].image if item is not None else layer.mask if mask else layer.paint
    if channel=="coverage":
        image=layer.coverage
    elif channel!="color":
        image=getattr(layer,"map_"+channel)
    if not image:
        raise ValueError("No paint target")
    nodes=mat.node_tree.nodes
    key=f"item {item} image" if item is not None else "mask" if mask else "paint"
    if channel=="coverage":
        key="coverage"
    elif channel!="color":
        key="map "+channel
    n=nodes[f"SPP {mat.spp_index} "+key]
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
    if channel=="coverage":
        paint_history.stroke_color(context.scene,True)
    if context.area and context.area.type=='VIEW_3D':
        context.space_data.shading.type="MATERIAL"


ACTIONS = [
    ("DUPLICATE","Duplicate layer or folder"),("FOLDER","New folder"),("INDENT","Move inside the folder above"),("OUTDENT","Move out of folder"),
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
            for im in (layer.paint,layer.mask,layer.coverage,*channels.channel_images(layer),*(item.image for item in layer.masks)):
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
                if action=="FOLDER":
                    graph.add_layer(mat,"Folder",folder=True)
                elif action=="PAINT":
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
                elif action=="DUPLICATE":
                    channels.duplicate(mat)
                elif action in {"MASK_WHITE","MASK_BLACK"} and not layer.mask:
                    layer.mask=graph.make_image(layer.name+" • Mask",size,float(action=="MASK_WHITE"))
                elif action in {"UP","DOWN","DELETE","INDENT","OUTDENT"}:
                    if layer.source=="REBUILD" and action=="DELETE":
                        raise ValueError("Hide the rebuilt folder to compare. Delete individual rows to remove them.")
                    if action=="DELETE":
                        anchors.release(layer)
                    folders.move(mat,action)
                    graph.build(mat)
        except Exception as exc:
            traceback.print_exc()
            self.report({"ERROR"},str(exc)[:220])
            return {"CANCELLED"}
        return {"FINISHED"}


class SPP_UL_layers(bpy.types.UIList):
    def filter_items(self,context,data,propname):
        show=self.bitflag_filter_item
        return [show if flag else 0 for flag in folders.visibility(getattr(data,propname))],[]

    def draw_item(self,context,layout,data,item,icon,active_data,active_propname,index):
        layout.prop(item,"visible",text="",icon="HIDE_OFF" if item.visible else "HIDE_ON",emboss=False)
        if item.depth:
            layout.separator(factor=min(item.depth,6)*1.5)
        if item.folder:
            layout.prop(item,"folded",text="",emboss=False,icon="TRIA_RIGHT" if item.folded else "TRIA_DOWN")
        icon="FILE_FOLDER" if item.folder else ("BRUSH_DATA" if item.paint else "COLOR")
        layout.prop(item,"name",text="",emboss=False,icon=icon)
        if item.note and item.source!="REBUILD":
            layout.label(text="",icon="INFO")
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
        if projectors.find(context.active_object):
            projectors.draw(layout,context.active_object)
            return
        layout.operator("import_scene.painter_spp",text="Import .spp",icon="IMPORT")
        m=material(context)
        ob=context.active_object
        if ob and ob.type=="MESH" and len(ob.material_slots)>1:
            layout.template_list("MATERIAL_UL_matslots","spp",ob,"material_slots",ob,"active_material_index",rows=3)
        slot_tools.draw(layout,context,ob)
        if not m:
            if context.scene.spp_clip.active:
                layout.operator("spp.clip_strokes",text="Restore prior stencil").mode="OFF"
            layout.label(text="Choose a UV mesh or import a project.")
            layout.operator("spp.new_material",icon="MATERIAL")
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
            paint_history.color_ui(layout,m,settings)
            stencils.paint_ui(layout,context,m)
            button(layout,"EXIT","Exit painting","BACK")
        elif context.scene.spp_clip.active:
            button(layout,"EXIT","Restore prior stencil","BACK")
        layout.prop(m,"spp_size")
        row=layout.row(align=True)
        button(row,"PAINT","Paint layer","BRUSH_DATA")
        button(row,"FILL","Fill layer","COLOR")
        button(row,"FOLDER","","NEWFOLDER")
        if context.mode=="OBJECT":
            layout.operator("spp.material_strokes",text="New material brush layer",icon="BRUSH_DATA").mode="NEW"
        if m.spp_layers:
            row=layout.row()
            row.template_list("SPP_UL_layers","",m,"spp_layers",m,"spp_index",rows=6,maxrows=12)
            col=row.column(align=True)
            button(col,"UP","","TRIA_UP")
            button(col,"DOWN","","TRIA_DOWN")
            button(col,"INDENT","","TRIA_RIGHT")
            button(col,"OUTDENT","","TRIA_LEFT")
            button(col,"DUPLICATE","","DUPLICATE")
            button(col,"DELETE","","X")
        layer=selected(m)
        if layer:
            box=layout.box()
            box.label(text=layer.name,icon="FILE_FOLDER" if layer.folder else "BRUSH_DATA")
            if m.spp_preview and not layer.mask:
                box.prop(m,"spp_preview",text="Turn off mask preview",toggle=True)
            if layer.fill_image and layer.fill_settings:
                box.operator("spp.image_fill",text="Edit mapping as copy",icon="IMAGE_DATA").edit=True
            if layer.stamp:
                box.operator("spp.projector",text="Edit placement",icon="EMPTY_DATA").action="EDIT"
            paint_history.draw(box,layer,context.mode)
            box.prop(layer,"opacity",slider=True)
            if layer.note:
                for note in layer.note.split(" • "):
                    box.label(text=note,icon="INFO")
            if layer.source in {"REBUILD","OTHER"}:
                box.operator("spp.discard_folder",icon="TRASH")
            if layer.source=="REBUILD" and graph.get_image(m,1):
                if layer.reference:
                    box.prop(layer,"match",slider=True)
                    box.label(text="Retains some original detail",icon="INFO")
                else:
                    box.operator("spp.match_color",icon="IMAGE_DATA")
                    box.label(text="Use before editing this folder")
            if layer.use_color or layer.folder:
                box.prop(layer,"blend",text="")
            for key,label,*_ in (() if layer.folder else graph.CHANNEL_INFO):
                row=box.row(align=True)
                row.prop(layer,"use_"+key,text=label)
                if getattr(layer,"use_"+key):
                    image=layer.paint if key=="color" else getattr(layer,"map_"+key)
                    if not image:
                        row.prop(layer,key,text="")
                    op=row.operator("spp.channel",text="Paint" if image else "",icon="BRUSH_DATA")
                    op.channel=key
                    if image:
                        op=row.operator("spp.channel",text="",icon="X")
                        op.channel=key
                        op.action="CLEAR"
            if not layer.folder and layer.use_color:
                box.prop(layer,"adjust")
                if layer.adjust:
                    for key in ("hue","saturation","value"):
                        box.prop(layer,key,slider=True)
            box.prop(layer,"show_controls",toggle=True)
            if layer.show_controls:
                for key,label,*_ in graph.CHANNEL_INFO:
                    if layer.folder or getattr(layer,"use_"+key):
                        box.prop(layer,"opacity_"+key,text=label,slider=True)
                        if not layer.folder and key!="color":
                            box.prop(layer,"blend_"+key,text="")
            if layer.mask:
                row=box.row(align=True)
                row.prop(layer,"use_mask")
                row.prop(layer,"invert")
                box.prop(m,"spp_preview",toggle=True)
                button(box,"MASK","Paint base mask" if layer.masks else "Paint mask","MOD_MASK")
            else:
                row=box.row(align=True)
                button(row,"MASK_WHITE","+ White mask")
                button(row,"MASK_BLACK","+ Black mask")
                box.operator("spp.mask_selection",icon="FACESEL")
        if context.mode=="OBJECT":
            pick.pick_ui(layout,m)
        layout.prop(m,"spp_display_channel",text="View")
        if m.spp_display_channel=="STROKES" and (not layer or not layer.coverage):
            layout.label(text="Select a stroke layer for this view",icon="INFO")
        if m.spp_display_channel=="LIT":
            layout.prop(m,"spp_display_ao")
        layout.label(text="Saved composite",icon="IMAGE_DATA")
        base=graph.get_image(m,1)
        summary=f"{base.size[0]} px • " if base else ""
        layout.label(text=summary+str(sum(bool(graph.get_image(m,f)) for f in graph.CHANNELS))+" maps")
        if m.spp_layers and context.mode=="OBJECT":
            layout.operator("spp.bake_snapshot",icon="RENDER_STILL")
        button(layout,"SAVE","Pack edits now","PACKAGE")
        layout.operator("spp.export_maps",icon="EXPORT")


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
        layout.operator("spp.image_fill",text="Image fill layer",icon="TEXTURE").edit=False
        layout.prop(m,"spp_width",slider=True)
        layout.prop(m,"spp_angle")
        layout.prop(m,"spp_depth")
        layout.prop(m,"spp_project_faces")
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
        if m.spp_recording:
            layout.prop(m,"spp_original_pose")
        if not any(layer.source=="REBUILD" for layer in m.spp_layers):
            layout.prop(m,"spp_rebuild_size")
            layout.operator("spp.rebuild_stack",icon="FILE_REFRESH")
            layout.label(text="Approximation • compare with saved maps")
        rebuild.batch_ui(layout,context.object)
        layout.label(text="Source layers")
        layout.template_list("SPP_UL_source","",m,"spp_source",m,"spp_source_index",rows=7)
        if m.spp_source:
            row=m.spp_source[m.spp_source_index]
            for idx,ref in enumerate(row.inputs):
                if ref.image:
                    box=layout.box()
                    box.label(text=ref.role+" • "+ref.image.name,icon="IMAGE_DATA")
                    bar=box.row(align=True)
                    for action,label in (("LAYER","New layer"),("STAMP","Use as stamp")):
                        op=bar.operator("spp.bitmap",text=label)
                        op.index=idx
                        op.action=action
                    if ref.projection in (4,7) and ref.role in {"Color","Mask"}:
                        op=box.operator("spp.bitmap",text="Place at recorded position")
                        op.index=idx
                        op.action="PROJECTED"
            if row.swatches:
                layout.label(text="Repaint with a recorded color")
                grid=layout.grid_flow(columns=3,align=True)
                for i,swatch in enumerate(row.swatches):
                    bar=grid.row(align=True)
                    sw=bar.row(align=True)
                    sw.enabled=False
                    sw.prop(swatch,"color",text="")
                    bar.operator("spp.source_color",text="",icon="ADD").index=i
            if row.paint_ops or row.mask_ops:
                button(layout,"RECOVER","Recover marks as new layer","BRUSH_DATA")
                layout.label(text="Approximate • omits effects")
                pick.transfer_ui(layout,context.active_object,m)
        if m.spp_source and m.spp_source[m.spp_source_index].fill:
            button(layout,"REUSE","Copy solid values to new fill","DUPLICATE")
            layout.label(text="Excludes masks and effects")
        if m.spp_report:
            layout.label(text="Text Editor • "+m.spp_report.name,icon="TEXT")


class SPP_PT_unassigned(bpy.types.Panel):
    bl_idname="SPP_PT_unassigned"
    bl_label="Unassigned Texture Sets"
    bl_parent_id="SPP_PT_layers"
    bl_space_type="VIEW_3D"
    bl_region_type="UI"
    bl_category="Painter"
    bl_options={"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls,context):
        m=material(context)
        return bool(m and m.spp_report and m.spp_report.spp_unassigned)

    def draw(self,context):
        m=material(context)
        report=m.spp_report
        layout=self.layout
        layout.label(text="No matching part on the saved mesh",icon="INFO")
        layout.template_list("SPP_UL_unassigned","",report,"spp_unassigned",report,"spp_unassigned_index",rows=4)
        if report.spp_unassigned_index>=len(report.spp_unassigned):
            return
        spare=report.spp_unassigned[report.spp_unassigned_index]
        layout.template_list("SPP_UL_source","Unassigned",spare,"spp_source",spare,"spp_source_index",rows=5)
        layout.prop(m,"spp_rebuild_size")
        layout.label(text="Try on "+m.spp_set)
        layout.operator("spp.copy_unassigned",icon="DUPLICATE")
        layout.label(text="Check the UVs before enabling the copy")


def menu(self,context):
    self.layout.operator("import_scene.painter_spp",text="Substance Painter Project (.spp)")


CLASSES=(graph.SPP_Mask,graph.SPP_Layer,library.SPP_Input,SPP_Swatch,SPP_Source,SPP_Unassigned,SPP_UL_unassigned,rebuild.SPP_OT_all_sets,rebuild.SPP_OT_unassigned,SPP_OT_swatch,library.SPP_OT_bitmap,rebuild.SPP_OT_rebuild,rebuild.SPP_OT_match,rebuild.SPP_OT_discard,SPP_OT_import,SPP_OT_edit,SPP_UL_layers,SPP_UL_source,
         snapshot.SPP_OT_snapshot,slot_tools.SPP_SlotBinding,slot_tools.SPP_OT_bind_set,slot_tools.SPP_OT_set_compare,
         paint_history.SPP_OT_material_strokes,paint_history.SPP_OT_unpack_paint,
         fills.SPP_OT_fill_image,mask_history.SPP_OT_unpack_mask,brush_assets.SPP_OT_tip,anchors.SPP_OT_anchor,pick.SPP_OT_pick,pick.SPP_OT_transfer,stencils.SPP_Clip,stencils.SPP_OT_clip,projectors.SPP_OT_projector,projection.SPP_OT_image,projection.SPP_OT_project,projection.SPP_OT_selection,
         channels.SPP_OT_channel,channels.SPP_OT_setup,exporter.SPP_OT_export,mask_tools.SPP_OT_mask_make,mask_tools.SPP_OT_mask_edit,mask_tools.SPP_UL_masks,
         mesh_maps.SPP_MeshMap,mesh_maps.SPP_UL_mesh_maps,mesh_maps.SPP_OT_bake,mesh_maps.SPP_OT_mesh_load,
         mesh_maps.SPP_OT_mesh_use,SPP_PT_layers,brush_assets.SPP_PT_tips,mesh_maps.SPP_PT_mesh_maps,mask_tools.SPP_PT_masks,SPP_PT_stamps,SPP_PT_reference,SPP_PT_unassigned)
PROPS={
    "spp_mesh_maps":CollectionProperty(type=mesh_maps.SPP_MeshMap),
    "spp_mesh_index":IntProperty(min=0),
    "spp_layers":CollectionProperty(type=graph.SPP_Layer),
    "spp_preview":BoolProperty(name="Preview mask only",update=graph.mask_preview),
    "spp_index":IntProperty(default=0,update=graph.mask_preview),
    "spp_source":CollectionProperty(type=SPP_Source),
    "spp_source_index":IntProperty(default=0),
    "spp_pick_mode":EnumProperty(items=pick.KINDS,default="ISLAND"),
    "spp_pick_source":EnumProperty(name="Image source",items=[
        ("SAVED","Saved Base Color","Use the project’s base-color cache"),
        ("LAYER","Layer image","Use this layer’s color image before masks or adjustments"),
        ("ID","Color ID map","Use the first loaded color ID mesh map")]),
    "spp_pick_limit":EnumProperty(name="Color region",items=[
        ("ALL","Entire image","Include all pixels in the first UV tile"),*pick.KINDS[:3]]),
    "spp_tolerance":FloatProperty(name="Tolerance",default=.06,min=0,max=1.733,soft_max=.5),
    "spp_feather":FloatProperty(name="Feather",default=.03,min=0,max=1.733,soft_max=.5),
    "spp_sample":FloatVectorProperty(name="Last sample",subtype="COLOR",size=3,min=0,max=1),
    "spp_show_targets":BoolProperty(name="Try marks on another set"),
    "spp_project_faces":EnumProperty(name="Project onto",items=graph.PROJECT_FACES,default="VISIBLE"),
    "spp_stamp":PointerProperty(name="Projection source",type=bpy.types.Image),
    "spp_width":FloatProperty(name="Width / model",default=.15,min=.001,max=2,subtype="FACTOR"),
    "spp_depth":FloatProperty(name="Depth / width",default=.4,min=.001,max=4),
    "spp_angle":FloatProperty(name="Angle",default=0,subtype="ANGLE"),
    "spp_display_channel":EnumProperty(name="Preview channel",default="LIT",
        items=[("LIT","Material","Use the material shader")]+
              [(key,label,"") for key,label,*_ in graph.CHANNEL_INFO]+
              [("STROKES","Stroke coverage","Raw strokes on the selected layer")],update=graph.mask_preview),
    "spp_display_ao":BoolProperty(name="Multiply AO in preview",update=graph.rebuild),
    "spp_ready":BoolProperty(default=False),
    "spp_recording":PointerProperty(type=bpy.types.Mesh),
    "spp_original_pose":BoolProperty(name="Replay on recorded mesh",default=True,
        description="Use the original set geometry when recovering saved marks in a matching UV layout"),
    "spp_set":StringProperty(),
    "spp_uid":StringProperty(),
    "spp_rebuild_size":EnumProperty(name="Rebuild size",items=SIZES,default="512"),
    "spp_size":EnumProperty(name="New layer size",items=SIZES,default="2048"),
    "spp_diffuse":FloatVectorProperty(size=3,subtype="COLOR"),
    "spp_report":PointerProperty(type=bpy.types.Text),
}


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    for name,prop in PROPS.items():
        setattr(bpy.types.Material,name,prop)
    bpy.types.Object.spp_bindings=CollectionProperty(type=slot_tools.SPP_SlotBinding)
    bpy.types.Text.spp_unassigned=CollectionProperty(type=SPP_Unassigned)
    bpy.types.Text.spp_unassigned_index=IntProperty(min=0)
    bpy.types.Scene.spp_prior_brush=StringProperty(options={"HIDDEN"})
    bpy.types.Scene.spp_clip=PointerProperty(type=stencils.SPP_Clip)
    bpy.types.TOPBAR_MT_file_import.append(menu)
    bpy.app.handlers.save_pre.append(pack_edits)


def unregister():
    bpy.app.handlers.save_pre.remove(pack_edits)
    for scene in bpy.data.scenes:
        if not scene.library:
            paint_history.restore_colors(scene)
            stencils.clear(scene)
    del bpy.types.Scene.spp_prior_brush
    del bpy.types.Scene.spp_clip
    del bpy.types.Object.spp_bindings
    del bpy.types.Text.spp_unassigned_index
    del bpy.types.Text.spp_unassigned
    bpy.types.TOPBAR_MT_file_import.remove(menu)
    for name in PROPS:
        delattr(bpy.types.Material,name)
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
