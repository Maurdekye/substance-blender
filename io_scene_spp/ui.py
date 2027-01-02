import traceback
import bpy

from . import vector_ui, color_links, mat_ui, unified, geometry_ui, spp_export, spp_fresh, output_ui, preset_import, letters, path_layers, path_tool, particle_tool, particle_ui
from bpy.props import (FloatProperty, BoolProperty, CollectionProperty, EnumProperty, FloatVectorProperty,
                       IntProperty, PointerProperty, StringProperty)
from bpy_extras.io_utils import ImportHelper
from bpy.app.handlers import persistent

from . import graph, mask_stack, smart_ui, smart_masks, importer, projection, replay, library, folders, rebuild, mask_tools, channels, exporter, mesh_maps, projectors, stencils, pick, anchors, brush_assets, mask_history, fills, paint_history, slot_tools, snapshot, targets, workspace, thumbs, sets, studio, tools, shortcuts, quick, stack_tools, gestures, detail, inks, lighting, surface, deck, interaction
from .graph import selected
from . import uv_repair, bl_info, id_ui

RELEASE = bl_info["version"]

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
    filepath: StringProperty(name="Project file", subtype="FILE_PATH", options={"SKIP_SAVE"})
    filter_glob: StringProperty(default="*.spp", options={"HIDDEN"})
    target: EnumProperty(name="Destination", items=[
        ("NEW","New mesh","Create a model from the embedded mesh, without rigging"),
        ("PARTS","Separate objects","Group the original mesh parts by object name"),
        ("MATCH","Active mesh • matching slots","Use object-level materials for exact names with cached maps only")])
    size: EnumProperty(name="Maximum map size",items=SIZES+[("8192","8192 px","High memory usage")],default="2048")
    separate_tiles: BoolProperty(name="Separate UV tiles",default=False,
        description="Give each saved tile its own paint canvas and local UVs. Requires a complete tile cache")
    restore: BoolProperty(name="Restore model placement",default=False,
        description="Use the recorded center and scale of the model. Units depend on the source mesh")
    polygons: BoolProperty(name="Restore polygons",default=False,
        description="Join validated triangle runs into editable quads or n-gons. Retain the recorded triangles for replay")
    inputs: BoolProperty(name="Pack original layer images",default=True,
                         description="Keep embedded bitmaps, masks and brush images alongside saved maps")
    unassigned: BoolProperty(name="Read unassigned sets",default=True,
        description="List source stacks without matching material IDs separately. No slots are assigned")
    maps: EnumProperty(name="Mesh maps",items=[
        ("-1","Color ID only","Pack the saved ID map at the import resolution, up to 4096 px"),
        ("0","Skip mesh maps","Load later in the Mesh Maps panel")]+mesh_maps.SIZES,default="-1")
    normals: EnumProperty(name="Normal format",items=[
        ("AUTO","Infer from project","Interpret normalMapSyscoord 0 as DirectX and 1 as OpenGL"),
        ("DX","DirectX","Invert green for Blender"),("GL","OpenGL","Use green as stored")])

    open_workspace: BoolProperty(name="Open Painter workspace",default=False,
        description="Switch to the dedicated layout after import. The previous workspace is preserved")
    isolate: BoolProperty(name="Show only the imported model",default=True,
        description="Use a local view in the Painter workspace without hiding other scene objects")
    first_layer: BoolProperty(name="Start painting",default=True,
        description="Add a transparent paint layer on saved maps after opening the workspace")
    layers: EnumProperty(name="Original layers",items=[
        ("SAVED","Saved maps","Start with the project's visible composite. Rebuild later in Layers"),
        ("ACTIVE","Rebuild active set","Make an approximate editable folder on the active material"),
        ("OBJECT","Rebuild this object","Reconstruct assigned stacks for imported sets on the active object")])
    rebuild_size: EnumProperty(name="Rebuild size",items=SIZES[:3],default="512")

    @classmethod
    def poll(cls,context):
        return (context.mode == "OBJECT" or
                (context.mode == "PAINT_TEXTURE" and deck.active(context)
                 and targets.session(context, material(context))))

    def invoke(self,context,event):
        if not self.properties.is_property_set("open_workspace"):
            self.open_workspace=True
        if self.filepath and self.properties.is_property_set("filepath"):
            return self.execute(context)
        return ImportHelper.invoke(self,context,event)

    def draw(self,context):
        box=self.layout
        box.prop(self,"open_workspace")
        box.prop(self,"target")
        if self.target!="MATCH":
            box.prop(self,"polygons")
            box.prop(self,"restore")
        if self.target=="NEW":
            box.prop(self,"separate_tiles")
        box.prop(self,"size")
        box.prop(self,"layers")
        if self.open_workspace and self.target!="MATCH":
            box.prop(self,"isolate")
        if self.open_workspace and self.layers=="SAVED":
            box.prop(self,"first_layer")
        if self.layers!="SAVED":
            box.prop(self,"rebuild_size")
            box.label(text="Reconstruction is approximate",icon="INFO")
        box.prop(self,"inputs")
        box.prop(self,"unassigned")
        box.prop(self,"maps")
        box.prop(self,"normals")

    def execute(self,context):
        # Opening and cancelling the file chooser must leave a live stroke
        # target intact. Only leave the current session once a file was chosen.
        previous = material(context) if context.mode == "PAINT_TEXTURE" else None
        try:
            if previous:
                end_paint(context)
            obj,n,count,missing = importer.apply(context,self.filepath,int(self.size),self.target,self.normals,self.inputs,int(self.maps),self.unassigned,self.polygons,self.restore,
                                                 self.separate_tiles and self.target=="NEW")
        except Exception as exc:
            traceback.print_exc()
            if previous and material(context) == previous and targets.current(previous)[0]:
                try:
                    targets.select(context, previous, previous.spp_index, previous.spp_target, True)
                except (ValueError, RuntimeError, ReferenceError):
                    traceback.print_exc()
            self.report({"ERROR"},f"Cannot read project: {str(exc)[:230]}")
            return {"CANCELLED"}
        if self.layers!="SAVED" and obj.active_material:
            report=obj.active_material.spp_report
            initial=obj.active_material_index
            todo=[(slot,mat) for slot,mat,root in rebuild.sets_on_object(obj)
                  if not root and mat.spp_report==report and (self.layers=="OBJECT" or slot==initial)]
            if sum(len(mat.spp_source) for slot,mat in todo)*int(self.rebuild_size)**2>180_000_000:
                self.report({"WARNING"},"Imported saved maps. Rebuild the sets separately at a lower resolution.")
            else:
                try:
                    for slot,mat in todo:
                        obj.active_material_index=slot
                        mat.spp_rebuild_size=self.rebuild_size
                        rebuild.build_rows(self,context,mat.spp_source,batch=True)
                finally:
                    obj.active_material_index=initial
        if not bpy.app.background:
            if self.open_workspace:
                workspace.after_import(context,obj,self.first_layer and self.layers=="SAVED",
                                       self.target if self.isolate and self.target!="MATCH" else "NONE")
            elif workspace.dedicated(context):
                workspace.sync(context)
                workspace.focus(context,True)
        result=f"{obj.name} • {n} materials, {count} packed maps"
        if missing:
            self.report({"WARNING"},result+f", {len(missing)} uncached sets. See Painter panel.")
        else:
            self.report({"INFO"},result)
        return {"FINISHED"}


def end_paint(context):
    quick.stop_edit(context)
    tools.end_eraser(context)
    tools.restore_stencil(context.scene)
    paint_history.restore_colors(context.scene)
    stencils.clear(context.scene)
    if context.mode=='PAINT_TEXTURE':
        bpy.ops.object.mode_set(mode="OBJECT")
    obj=context.scene.spp_paint.owner or context.active_object
    if obj and obj.type=="MESH":
        mesh=obj.data
        geometry_ui.masks.restore_faces(mesh)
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
    targets.finish(context.scene)
    workspace.sync(context)


def start_paint(context, mat, mask, item=None, channel="color"):
    obj = context.active_object
    if not obj.data.uv_layers.active:
        raise ValueError("The selected object needs a UV map")
    layer = selected(mat)
    if not layer:
        raise ValueError("Select a layer")
    switching = context.mode == "PAINT_TEXTURE" and targets.session(context, mat)
    if not switching:
        end_paint(context)
    with targets.changing(mat):
        if item is not None:
            layer.mask_index = item
            mat.spp_target = "EFFECT"
        elif mask:
            mat.spp_target = "MASK"
        elif channel == "coverage":
            mat.spp_target = "STROKES"
        elif channel.startswith("cover_"):
            mat.spp_target = "CHANNEL"
            mat.spp_layer_channel = channel[6:]
        else:
            mat.spp_target = "CONTENT"
            mat.spp_layer_channel = channel
        if not mask and item is None:
            mat.spp_preview = False
    if not targets.current(mat)[0]:
        raise ValueError("No image for the selected channel")
    if not switching:
        if len(obj.material_slots) > 1 and obj.data.users > 1:
            raise ValueError("Make this mesh single-user before applying a face paint selection")
        targets.begin(context, mat)
    try:
        if not switching:
            limit_to_slot(obj)
        targets.connect(context, mat, strict=True)
        if not switching and bpy.ops.object.mode_set(mode="TEXTURE_PAINT") != {"FINISHED"}:
            raise ValueError("Could not enter Texture Paint")
        if not switching:
            # Blender can load the first brush only when mode_set finishes.
            unified.mask_brush(context.scene)
            deck.entered_paint(context)
        area = workspace.viewport(context)
        if area and area.spaces.active.shading.type not in {"MATERIAL", "RENDERED"}:
            area.spaces.active.shading.type = "MATERIAL"
        workspace.sync(context)
    except Exception:
        end_paint(context)
        raise


def limit_to_slot(obj):
    # Only paint the active slot's UV faces, keeping the user's face selection.
    if len(obj.material_slots)>1:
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
        if m.spp_quick_mask and m.spp_quick_mask.is_dirty and not m.spp_quick_mask.library:
            m.spp_quick_mask.pack()
            count+=1
        for layer in m.spp_layers:
            for im in (layer.paint,layer.mask,layer.coverage,*channels.channel_images(layer),*(item.image for item in layer.masks)):
                if im and im.is_dirty and im.packed_file and not im.library:
                    thumbs.refresh(im)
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
    def filter_items(self, context, data, propname):
        show = self.bitflag_filter_item
        layers = getattr(data, propname)
        query = self.filter_name.strip().casefold()
        if query:
            flags = [show if query in layer.name.casefold() else 0 for layer in layers]
        else:
            flags = [show if flag else 0 for flag in folders.visibility(layers)]
        return flags, []

    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        row = layout.row(align=True)
        row.operator_context = "INVOKE_DEFAULT"
        solo = stack_tools.solo_bounds(data)
        eye = "SOLO_ON" if solo and solo[0] == index else "HIDE_OFF" if stack_tools.is_visible(item, index, solo) else "HIDE_ON"
        toggle = row.operator("spp.stack", text="", icon=eye, emboss=False)
        toggle.action = "VISIBILITY"
        toggle.index = index
        if item.marked:
            row.label(text="", icon="CHECKMARK")
        if item.depth:
            row.separator(factor=min(item.depth, 5) * .8)
        if item.folder:
            row.prop(item, "folded", text="", emboss=False, icon="TRIA_RIGHT" if item.folded else "TRIA_DOWN")
        selected = data.spp_index == index
        channel = data.spp_layer_channel
        icon = "FILE_FOLDER" if item.folder else "BRUSH_DATA" if item.paint or item.coverage else "COLOR"
        chip = thumbs.layer_chip(item, channel)
        if not item.folder and not getattr(item, "use_" + channel):
            icon = "DOT"
        active_mask = data.spp_target in {"MASK", "EFFECT"}
        op = row.operator("spp.target", text="", icon="NONE" if chip else icon, icon_value=chip,
                          depress=selected and not active_mask)
        op.index = index
        op.part = "CONTENT"
        if item.mask:
            chip = thumbs.chip(item.mask)
            sub = row.row(align=True)
            sub.alert = not item.use_mask
            op = sub.operator("spp.target", text="", icon="NONE" if chip else "MOD_MASK", icon_value=chip,
                              depress=selected and active_mask)
            op.index = index
            op.part = "MASK"
            if not item.use_mask:
                row.label(text="", icon="CANCEL")
        name_row = row.row(align=True)
        name_row.active = item.visible
        name_row.prop(item, "name", text="", emboss=False)
        if item.source!="REBUILD":
            row.operator("spp.mesh_selection",text="",icon="MESH_CUBE",depress=bool(item.geometry and item.use_geometry)).index = index
        if item.masks or item.adjust:
            row.label(text="", icon="MODIFIER")
        if item.note and item.source != "REBUILD":
            row.label(text="", icon="INFO")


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
        workspace.draw_views(layout,context)
        layout.operator("import_scene.painter_spp",text="Import .spp",icon="IMPORT")
        m=material(context)
        ob=context.active_object
        sets.draw(layout, ob)
        slot_tools.draw(layout,context,ob)
        if not m:
            if context.scene.spp_clip.active:
                layout.operator("spp.clip_strokes",text="Restore prior stencil").mode="OFF"
            layout.label(text="Choose a UV mesh or import a project.")
            layout.operator("spp.new_material",icon="MATERIAL")
            return
        row=layout.row(align=True)
        row.operator("spp.path",text="Paint along path",icon="CURVE_BEZCURVE")
        if path_layers.selected(m):
            row.operator("spp.path",text="Edit path",icon="GREASEPENCIL").edit=True
        if not graph.get_image(m,1):
            layout.label(text="No saved Base Color",icon="INFO")
        if context.mode=="PAINT_TEXTURE":
            settings=context.tool_settings.image_paint
            if settings.canvas:
                layout.label(text="Painting • "+settings.canvas.name,icon="BRUSH_DATA")
            if settings.brush:
                layout.prop(unified.owner(settings,"color"),"color",text="Brush")
                layout.prop(unified.owner(settings,"size"),"size",text="Radius")
                layout.prop(unified.owner(settings,"strength"),"strength",slider=True)
            paint_history.color_ui(layout,m,settings)
            stencils.paint_ui(layout,context,m)
            button(layout,"EXIT","Exit painting","BACK")
        elif context.scene.spp_clip.active:
            button(layout,"EXIT","Restore prior stencil","BACK")
        layout.prop(m,"spp_size")
        if m.spp_layers:
            layout.prop(m,"spp_layer_channel",text="Layer channel")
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
                if vector_ui.art.vector(layer.fill_image):
                    box.operator("spp.vector_art",text="Edit vector artwork",icon="CURVE_DATA").edit=True
                box.operator("spp.image_fill",text="Edit mapping as copy",icon="IMAGE_DATA").edit=True
            if layer.stamp and layer.source=="UV_DECAL":
                box.operator("spp.uv_stamp",text="Reposition in UV view",icon="UV").edit=True
            elif layer.stamp:
                box.operator("spp.projector",text="Edit placement",icon="EMPTY_DATA").action="EDIT"
            paint_history.draw(box,layer,context.mode)
            box.prop(layer,"opacity",slider=True)
            if layer.note:
                for note in layer.note.split(" • "):
                    box.label(text=note,icon="INFO")
            if layer.source in {"REBUILD","OTHER"}:
                box.operator("spp.discard_folder",icon="TRASH")
            if layer.source=="REBUILD":
                detail.draw(box,m,layer)
            if layer.folder:
                lighting.draw(box,layer)
            else:
                surface.controls(box,layer)
            if layer.use_color or layer.folder:
                box.prop(layer,"blend",text="")
            for key,label,*_ in (() if layer.folder else graph.CHANNEL_INFO):
                row=box.row(align=True)
                row.prop(layer,"use_"+key,text=label)
                if getattr(layer,"use_"+key):
                    image=layer.paint if key=="color" else getattr(layer,"map_"+key)
                    if not image:
                        if key=="color":
                            color_links.field(row,layer)
                        else:
                            row.prop(layer,key,text="")
                    op=row.operator("spp.channel",text="Paint" if image else "",icon="BRUSH_DATA")
                    op.channel=key
                    if image:
                        op=row.operator("spp.channel",text="",icon="X")
                        op.channel=key
                        op.action="CLEAR"
                    inks.draw(box,layer,key,label,row)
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
        if m.spp_display_channel=="MESH" and not m.spp_mesh_maps:
            layout.label(text="Load or bake a mesh map first",icon="INFO")
        if m.spp_display_channel=="LIT":
            layout.prop(m,"spp_display_ao")
        layout.label(text="Saved composite",icon="IMAGE_DATA")
        base=graph.get_image(m,1)
        summary=f"{base.size[0]} px • " if base else ""
        layout.label(text=summary+str(sum(bool(graph.get_image(m,f)) for f in graph.CHANNELS))+" maps")
        if m.spp_layers and context.mode=="OBJECT":
            layout.operator("spp.bake_snapshot",icon="RENDER_STILL")
        button(layout,"SAVE","Pack edits now","PACKAGE")
        layout.operator("spp.output",icon="EXPORT")
        if spp_export.available(m):
            layout.operator("export_scene.painter_spp",text="Save a copy as .spp",icon="DUPLICATE")
        else:
            layout.operator("export_scene.painter_model",text="New project from model (.spp)",icon="MESH_DATA")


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
        row.operator("spp.lettering",text="",icon="FONT_DATA").use="IMAGE"
        if not m.spp_stamp:
            layout.label(text="Choose an image to project")
            return
        if vector_ui.art.vector(m.spp_stamp):
            op=layout.operator("spp.vector_art",text="Vector artwork",icon="CURVE_DATA")
            op.source=m.spp_stamp.name
            op.use="IMAGE"
        layout.operator("spp.image_fill",text="Image fill layer",icon="TEXTURE").edit=False
        layout.prop(m,"spp_width",slider=True)
        layout.prop(m,"spp_angle")
        layout.prop(m,"spp_depth")
        layout.prop(m,"spp_project_faces")
        layout.operator("spp.project",text="Place color decal",icon="IMAGE_DATA").mode="DECAL"
        if context.screen and any(a.type=="IMAGE_EDITOR" for a in context.screen.areas):
            layout.operator("spp.uv_stamp",text="Place on UV tile",icon="UV")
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
        rebuild.batch_ui(layout,context.active_object)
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


class SPP_FH_project(bpy.types.FileHandler):
    bl_idname="SPP_FH_project"
    bl_label="Painter Project"
    bl_import_operator="import_scene.painter_spp"
    bl_file_extensions=".spp"

    @classmethod
    def poll_drop(cls, context):
        return bool(context.area and context.area.type in {"VIEW_3D","IMAGE_EDITOR"} and
                    SPP_OT_import.poll(context))


def menu(self,context):
    self.layout.operator("import_scene.painter_spp",text="Substance Painter Project (.spp)")
    self.layout.operator("import_scene.painter_brushes",text="Painter Brushes & Materials (.sppr, .spsm)")
    self.layout.operator("spp.smart_import",text="Smart Masks (.spmsk, .sbmask)")


CLASSES=(*vector_ui.CLASSES,*id_ui.CLASSES,color_links.SPP_OT_color_link,*geometry_ui.CLASSES,*output_ui.CLASSES,path_layers.SPP_PathOptions,*particle_ui.CLASSES,*path_tool.CLASSES,smart_masks.SPP_SmartMask,*smart_ui.CLASSES,mask_stack.SPP_OT_effect,uv_repair.SPP_OT_generate_uv,*deck.CLASSES,*interaction.CLASSES,gestures.SPP_OT_brush_drag,stack_tools.SPP_OT_stack,quick.SPP_OT_quick_mask,sets.SPP_OT_set, sets.SPP_UL_sets, targets.SPP_PaintSession, workspace.SPP_OT_workspace, targets.SPP_OT_target, graph.SPP_Mask,graph.SPP_Layer,library.SPP_Input,SPP_Swatch,SPP_Source,SPP_Unassigned,SPP_UL_unassigned,rebuild.SPP_OT_all_sets,rebuild.SPP_OT_unassigned,SPP_OT_swatch,library.SPP_OT_bitmap,rebuild.SPP_OT_rebuild,rebuild.SPP_OT_match,detail.SPP_OT_match_channels,lighting.SPP_OT_folder_light,rebuild.SPP_OT_discard,SPP_OT_import,SPP_FH_project,*preset_import.CLASSES,mat_ui.SPP_OT_smart_material,letters.SPP_OT_lettering,SPP_OT_edit,SPP_UL_layers,SPP_UL_source,
         snapshot.SPP_OT_snapshot,slot_tools.SPP_SlotBinding,slot_tools.SPP_OT_bind_set,slot_tools.SPP_OT_set_compare,
         paint_history.SPP_OT_material_strokes,paint_history.SPP_OT_unpack_paint,
         fills.SPP_OT_fill_image,mask_history.SPP_OT_unpack_mask,brush_assets.SPP_OT_tip,anchors.SPP_OT_anchor,pick.SPP_OT_pick,pick.SPP_OT_transfer,stencils.SPP_Clip,stencils.SPP_OT_clip,projectors.SPP_OT_projector,projection.SPP_OT_image,projection.SPP_OT_project,projection.SPP_OT_selection,
         channels.SPP_OT_channel,channels.SPP_OT_setup,exporter.SPP_OT_export,spp_export.SPP_OT_save_project,spp_fresh.SPP_OT_new_project,spp_export.SPP_MT_export,mask_tools.SPP_OT_mask_make,mask_tools.SPP_OT_mask_edit,mask_tools.SPP_UL_masks,
         mesh_maps.SPP_MeshMap,mesh_maps.SPP_UL_mesh_maps,mesh_maps.SPP_OT_bake,mesh_maps.SPP_OT_mesh_load,
         mesh_maps.SPP_OT_mesh_use,SPP_PT_layers,surface.SPP_OT_finish,surface.SPP_PT_materials,brush_assets.SPP_PT_tips,mesh_maps.SPP_PT_mesh_maps,mask_tools.SPP_PT_masks,SPP_PT_stamps,SPP_PT_reference,SPP_PT_unassigned,*studio.CLASSES,
         tools.SPP_OT_tool,tools.SPP_OT_brush_popup,shortcuts.SPP_OT_shortcut,shortcuts.SPP_OT_layer_key,shortcuts.SPP_OT_rotate_light)
PROPS={
    "spp_output_images":CollectionProperty(type=output_ui.SPP_OutputImage),
    "spp_mesh_maps":CollectionProperty(type=mesh_maps.SPP_MeshMap),
    "spp_mesh_index":IntProperty(min=0,update=graph.mask_preview),
    "spp_layers":CollectionProperty(type=graph.SPP_Layer),
    "spp_solo":StringProperty(options={"HIDDEN"}),
    "spp_quick_mask":PointerProperty(type=bpy.types.Image),
    "spp_edit_quick":BoolProperty(name="Edit quick mask",update=graph.mask_preview),
    "spp_preview":BoolProperty(name="Preview mask only",update=graph.mask_preview),
    "spp_index":IntProperty(default=0,update=targets.index_changed),
    "spp_layer_channel":EnumProperty(name="Layer channel",items=[(k,label,"") for k,label,*_ in graph.CHANNEL_INFO],
                                     update=targets.changed),
    "spp_target":EnumProperty(name="Paint target",items=targets.TARGETS,update=targets.changed),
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
              [("STROKES","Stroke coverage","Raw strokes on the selected layer"),
               ("MESH","Mesh map","Selected loaded or baked mesh map")],update=graph.mask_preview),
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
    thumbs.register()
    for name,prop in PROPS.items():
        setattr(bpy.types.Material,name,prop)
    bpy.types.WindowManager.spp_particles=PointerProperty(type=particle_tool.SPP_ParticleOptions,options={"SKIP_SAVE"})
    bpy.types.WindowManager.spp_path=PointerProperty(type=path_layers.SPP_PathOptions,options={"SKIP_SAVE"})
    bpy.types.WindowManager.spp_keys=BoolProperty(name="Painter shortcuts",options={"SKIP_SAVE"},
        get=shortcuts.get_keys,set=shortcuts.set_keys,
        description="Use Painter-style shortcuts in this workspace. Includes 1–6 tools, C, M, X, F1–F6 and Alt navigation")
    bpy.types.WindowManager.spp_mask_search=StringProperty(name="Search masks",options={"SKIP_SAVE","TEXTEDIT_UPDATE"},
        update=smart_ui.refresh,maxlen=100)
    bpy.types.WindowManager.spp_mask_category=EnumProperty(name="Mask source",items=smart_ui.CATEGORIES,
        options={"SKIP_SAVE"},update=smart_ui.refresh)
    bpy.types.WindowManager.spp_brush_search=StringProperty(name="Search brushes",options={"SKIP_SAVE","TEXTEDIT_UPDATE"},
        update=preset_import.refresh,maxlen=100)
    bpy.types.WindowManager.spp_brush_category=EnumProperty(name="Brush source",items=preset_import.CATEGORIES,
        options={"SKIP_SAVE"},update=preset_import.refresh)
    bpy.types.WindowManager.spp_asset_type=EnumProperty(items=[
        ("STAMPS","Images","Decals and stencils"), ("SURFACE","Materials","Local material presets"),
        ("TIPS","Tips","Brush shapes")],name="Assets",options={"SKIP_SAVE"})
    bpy.types.WindowManager.spp_material_full=BoolProperty(name="Full-size smart material maps",
        description="Use the texture set resolution for all generated images. Auto reduces size for very large stacks",
        default=False,options={"SKIP_SAVE"})
    bpy.types.WindowManager.spp_finish_mode=EnumProperty(items=surface.MODES,name="Apply material",options={"SKIP_SAVE"})
    bpy.types.WindowManager.spp_finish_search=StringProperty(name="Search materials",options={"SKIP_SAVE"},
                                                           default="")
    bpy.types.WindowManager.spp_finish_category=EnumProperty(items=[
        ("ALL","All","All presets"),("FABRIC","Fabric","Woven or knitted fabric"),
        ("SKIN","Leather","Leather and suede"),("TECH","Hard","Rubber, plastic and metal"),
        ("LOCAL","Imported","Materials imported from local presets"),
        ("SMART","Smart","Layered materials from local .spsm files")],
        name="Surface category",options={"SKIP_SAVE"})
    bpy.types.WindowManager.spp_section=EnumProperty(items=studio.SECTIONS,name="Properties",options={"SKIP_SAVE"})
    bpy.types.Object.spp_show_sets=BoolProperty(name="Show texture sets",default=True)
    bpy.types.Object.spp_set_index=IntProperty(min=0,get=sets.get_index,set=sets.set_index,options={"SKIP_SAVE"})
    bpy.types.Object.spp_bindings=CollectionProperty(type=slot_tools.SPP_SlotBinding)
    bpy.types.Text.spp_unassigned=CollectionProperty(type=SPP_Unassigned)
    bpy.types.Text.spp_unassigned_index=IntProperty(min=0)
    bpy.types.Scene.spp_output=PointerProperty(type=output_ui.SPP_OutputSettings)
    bpy.types.Scene.spp_smart_masks=CollectionProperty(type=smart_masks.SPP_SmartMask)
    bpy.types.Scene.spp_paint=PointerProperty(type=targets.SPP_PaintSession)
    bpy.types.Scene.spp_prior_brush=StringProperty(options={"HIDDEN"})
    bpy.types.Scene.spp_clip=PointerProperty(type=stencils.SPP_Clip)
    bpy.types.TOPBAR_MT_file_import.append(menu)
    bpy.types.TOPBAR_MT_file_export.append(spp_export.menu)
    interaction.pattern_edit.register()
    bpy.app.handlers.save_pre.append(pack_edits)
    bpy.app.handlers.undo_post.append(targets.restore_session)
    bpy.app.handlers.redo_post.append(targets.restore_session)
    shortcuts.register()
    interaction.region_tool.register()
    interaction.register()
    bpy.app.handlers.load_post.append(deck.resume)
    # Blender's add-on loader restricts bpy.data until registration returns.
    if not bpy.app.background and not bpy.app.timers.is_registered(deck.resume):
        bpy.app.timers.register(deck.resume,first_interval=0.)
    bpy.types.TOPBAR_MT_editor_menus.append(deck.topbar)
    bpy.app.handlers.load_pre.append(stack_tools.clear_clipboard)
    bpy.app.handlers.load_pre.append(workspace.reset)
    bpy.types.UI_MT_button_context_menu.append(stack_tools.button_menu)


def unregister():
    if bpy.app.timers.is_registered(deck.resume):
        bpy.app.timers.unregister(deck.resume)
    interaction.pattern_edit.unregister()
    workspace.cancel()
    bpy.types.TOPBAR_MT_editor_menus.remove(deck.topbar)
    interaction.unregister()
    interaction.region_tool.unregister()
    shortcuts.unregister()
    bpy.app.handlers.load_pre.remove(stack_tools.clear_clipboard)
    bpy.app.handlers.load_pre.remove(workspace.reset)
    bpy.types.UI_MT_button_context_menu.remove(stack_tools.button_menu)
    stack_tools.clear_clipboard()
    smart_ui.swatch.cache_clear()
    thumbs.unregister()
    if getattr(bpy.context,"scene",None) and bpy.context.scene.spp_paint.owner:
        end_paint(bpy.context)
    bpy.app.handlers.load_post.remove(deck.resume)
    deck.park()
    bpy.app.handlers.save_pre.remove(pack_edits)
    bpy.app.handlers.undo_post.remove(targets.restore_session)
    bpy.app.handlers.redo_post.remove(targets.restore_session)
    for scene in bpy.data.scenes:
        if not scene.library:
            paint_history.restore_colors(scene)
            stencils.clear(scene)
    del bpy.types.Scene.spp_output
    del bpy.types.Scene.spp_smart_masks
    del bpy.types.Scene.spp_paint
    del bpy.types.Scene.spp_prior_brush
    del bpy.types.Scene.spp_clip
    del bpy.types.Object.spp_bindings
    del bpy.types.Object.spp_set_index
    del bpy.types.Object.spp_show_sets
    del bpy.types.WindowManager.spp_mask_category
    del bpy.types.WindowManager.spp_mask_search
    del bpy.types.WindowManager.spp_brush_category
    del bpy.types.WindowManager.spp_brush_search
    del bpy.types.WindowManager.spp_asset_type
    del bpy.types.WindowManager.spp_material_full
    del bpy.types.WindowManager.spp_finish_mode
    del bpy.types.WindowManager.spp_finish_category
    del bpy.types.WindowManager.spp_finish_search
    del bpy.types.WindowManager.spp_section
    del bpy.types.WindowManager.spp_particles
    del bpy.types.WindowManager.spp_path
    del bpy.types.WindowManager.spp_keys
    del bpy.types.Text.spp_unassigned_index
    del bpy.types.Text.spp_unassigned
    bpy.types.TOPBAR_MT_file_import.remove(menu)
    bpy.types.TOPBAR_MT_file_export.remove(spp_export.menu)
    for name in PROPS:
        delattr(bpy.types.Material,name)
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
