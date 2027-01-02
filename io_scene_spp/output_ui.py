"""Texture export dialog and editable output templates saved with a Blender scene."""
from hashlib import sha256
from pathlib import Path

import bpy
from bpy.props import (BoolProperty, CollectionProperty, EnumProperty, IntProperty,
                       PointerProperty, StringProperty)
from bpy_extras.io_utils import ImportHelper, ExportHelper

from . import output_maps as maps, output_template as spec, uv_tiles


BUILTIN = [("PBR","All eight channels","Separate PNG files for every material channel"),
           ("AVATAR","Avatar textures","Color and opacity, normal, emission, AO and metallic with smoothness"),
           ("RGBA","Base color + opacity","Straight RGBA"),
           ("COLOR","Base color",""),
           ("ORM","Occlusion / Roughness / Metallic","One RGB map"),
           ("UNITY","Metallic + Smoothness","Metallic RGB and smoothness alpha"),
           ("MASK","Selected mask","The selected layer's mask"),
           ("SAVED","My templates","Imported and custom output templates saved in this scene")]
TYPES = [("GRAY","Gray","One grayscale slot"),("RGB","RGB","One color slot"),
         ("RGBA","RGB + A","Color and a separate alpha slot"),
         ("PACK3","R + G + B","Three independent slots"),
         ("PACK4","R + G + B + A","Four independent slots")]
DEPTH = [("8","PNG · 8 bits",""),("DITHER","PNG · 8 bits + dithering",""),
         ("16","PNG · 16 bits","")]
KEYS = ["color","alpha","rough","metal","height","normal","glow","ao","mask",
        "gl","dx","normal_dx","mixed_ao","gloss","gloss2","diffuse","specular",
        "reflection","f0","inverse_ior","legacy_diffuse","legacy_gloss",
        *spec.MESH.values(),"zero","one","anisotropy","angle","transmission","spec_level","scattering"]
SOURCES = [(key,"Normal · Y flipped" if key=="normal_dx" else spec.Channel(key).label,
            "Converted map" if key in spec.ESTIMATED else "") for key in KEYS]
COMPONENTS = [(str(i),name,"") for i,name in enumerate(("R","G","B","A","Gray"))]
LIMIT = 128


class SPP_OutputImage(bpy.types.PropertyGroup):
    image: PointerProperty(type=bpy.types.Image)


class SPP_ExportSlot(bpy.types.PropertyGroup):
    source: EnumProperty(name="Source",items=SOURCES+[("UNAVAILABLE","Extra channel","Use a saved channel or local image")])
    component: EnumProperty(name="Read",items=COMPONENTS,default="4")
    original: StringProperty()
    kind: IntProperty(default=-1)


class SPP_OutputMap(bpy.types.PropertyGroup):
    enabled: BoolProperty(name="Include",default=True)
    kind: EnumProperty(name="Packing",items=TYPES)
    depth: EnumProperty(name="Format",items=DEPTH+[("OTHER","Original format","Choose a PNG format to enable this output")])
    original_format: StringProperty()
    slots: CollectionProperty(type=SPP_ExportSlot)


class SPP_OutputPreset(bpy.types.PropertyGroup):
    maps: CollectionProperty(type=SPP_OutputMap)
    index: IntProperty(default=0,min=0)
    digest: StringProperty()


class SPP_OutputSettings(bpy.types.PropertyGroup):
    directory: StringProperty(name="Output folder",subtype="DIR_PATH")
    mode: EnumProperty(name="Output template",items=BUILTIN)
    templates: CollectionProperty(type=SPP_OutputPreset)
    selected: StringProperty(name="Template")
    scope: EnumProperty(name="Texture sets",items=[
        ("ACTIVE","Active texture set","Only the current material"),
        ("OBJECT","All on object","All Painter materials on the selected mesh"),
        ("PROJECT","Whole project","Materials from the same import, even on other objects")])
    size: EnumProperty(name="Size",items=[("AUTO","Per set","Use each set's new layer size")]+
        [(str(1<<n),str(1<<n)+" px","") for n in range(8,13)])
    depth: EnumProperty(name="File type",items=[("TEMPLATE","From template","Use each map's PNG settings")]+DEPTH)
    margin: IntProperty(name="Padding",min=0,max=64,default=8,description="Extend borders beyond UV islands in pixels")
    dx: BoolProperty(name="DirectX normals",description="Flip the green channel on the built-in normal output")
    color_space: BoolProperty(name="Color space suffix",description="Include optional color space tokens in filenames")
    mesh_detail: BoolProperty(name="Mix baked AO and normals",default=True,
        description="Include available mesh maps in converted AO and normal outputs")
    skip: BoolProperty(name="Skip incomplete maps",description="Export only complete outputs from each texture set")
    expand: BoolProperty(name="Edit packing",default=False)
    page: IntProperty(name="Page",default=1,min=1,max=32)
    preview_set: IntProperty(name="Preview set",default=1,min=1,max=65535)


def current(settings):
    return settings.templates.get(settings.selected) if settings.mode=="SAVED" else None


def active(preset):
    if preset and 0<=preset.index<len(preset.maps):
        return preset.maps[preset.index]


def add_map(preset,output):
    if len(preset.maps)>=LIMIT:
        raise ValueError("A template can have up to 128 maps")
    entry = preset.maps.add()
    entry.name = output.path
    entry.original_format = output.format
    entry.depth = ("OTHER" if output.bits not in (8,16) or output.format!="png" else
                   "DITHER" if output.bits==8 and output.dither else str(output.bits))
    channels = output.channels
    if len(channels)==1:
        entry.kind = "GRAY"
    elif tuple(channels[:3])==spec.rgb(channels[0].source,channels[0].kind):
        entry.kind = "RGB" if len(channels)==3 else "RGBA"
    else:
        entry.kind = "PACK3" if len(channels)==3 else "PACK4"
    for i in range(4):
        channel = channels[i] if i<len(channels) else spec.Channel("one" if i==3 else "zero")
        item = entry.slots.add()
        item.original = channel.source
        item.kind = channel.kind
        item.source = channel.source if channel.source in KEYS else "UNAVAILABLE"
        item.component = str(channel.component)
    return entry


def as_output(entry):
    if len(entry.slots)!=4:
        raise ValueError("Missing output slots")
    if not entry.name.strip():
        raise ValueError("Enter an output name")

    def channel(i):
        slot = entry.slots[i]
        source = slot.original if slot.source=="UNAVAILABLE" else slot.source
        return spec.Channel(source,int(slot.component),slot.kind if source==slot.original else -1)

    if entry.kind=="GRAY":
        channels = (channel(0),)
    elif entry.kind in ("RGB","RGBA"):
        channels = spec.rgb(channel(0).source,channel(0).kind)
    else:
        channels = tuple(channel(i) for i in range(3))
    if entry.kind in ("RGBA","PACK4"):
        channels += (channel(3),)
    bits = 0 if entry.depth=="OTHER" else 16 if entry.depth=="16" else 8
    fmt = entry.original_format if entry.depth=="OTHER" else "png"
    return spec.Output(entry.name,channels,bits,entry.depth=="DITHER",fmt)


def outputs(settings):
    if settings.mode!="SAVED":
        return spec.builtin(settings.mode,settings.dx)
    preset = current(settings)
    if not preset:
        raise ValueError("Select or import an output template")
    selected = tuple(as_output(item) for item in preset.maps if item.enabled)
    if not selected:
        raise ValueError("Include at least one map")
    return selected


def options(settings):
    return maps.Options(settings.size,settings.depth,settings.margin,settings.color_space,
                        settings.mesh_detail,not settings.skip,
                        "ACTIVE" if settings.mode=="MASK" else settings.scope)


def view_material(context):
    settings = context.scene.spp_output
    group = maps.sets(context,options(settings).scope)
    return group[min(len(group),settings.preview_set)-1]


def create(settings,label,maps,digest=""):
    if len(settings.templates)>=LIMIT:
        raise ValueError("This scene already has 128 templates")
    stem = spec.clean(label,54)
    name = stem
    n = 1
    while settings.templates.get(name):
        n += 1
        name = f"{stem} {n}"
    preset = settings.templates.add()
    try:
        preset.name = name
        preset.digest = digest
        for output in maps:
            add_map(preset,output)
    except Exception:
        settings.templates.remove(len(settings.templates)-1)
        raise
    settings.mode = "SAVED"
    settings.selected = preset.name
    settings.page = 1
    return preset


def import_one(settings,path):
    raw,items = spec.load(path)
    digest = sha256(raw).hexdigest()
    for old in settings.templates:
        if old.digest==digest and tuple(as_output(m) for m in old.maps)==items:
            settings.mode = "SAVED"
            settings.selected = old.name
            settings.page = 1
            return old,False
    return create(settings,path.stem,items,digest),True


class SPP_OT_load_output(bpy.types.Operator,ImportHelper):
    bl_idname = "spp.load_output"
    bl_label = "Import Output Templates"
    bl_description = "Read local .spexp output templates into this scene"
    bl_options = {"UNDO"}
    filename_ext = ".spexp"
    filter_glob: StringProperty(default="*.spexp",options={"HIDDEN"})
    files: CollectionProperty(type=bpy.types.OperatorFileListElement,options={"HIDDEN","SKIP_SAVE"})
    directory: StringProperty(subtype="DIR_PATH")
    open_editor: BoolProperty(default=False,options={"HIDDEN","SKIP_SAVE"})

    def execute(self,context):
        settings = context.scene.spp_output
        if len(self.files)>LIMIT:
            self.report({"ERROR"},"Choose up to 128 output templates at once")
            return {"CANCELLED"}
        paths = ([Path(self.directory)/entry.name for entry in self.files
                  if Path(entry.name).name==entry.name] if self.files else [Path(self.filepath)])
        errors = []
        added = 0
        for path in paths:
            try:
                _,new = import_one(settings,path)
                added += int(new)
            except (ValueError,OSError,RuntimeError) as exc:
                errors.append(path.name+" • "+str(exc)[:100])
        if len(errors)==len(paths):
            self.report({"ERROR"},errors[0] if errors else "Choose local .spexp files")
            return {"CANCELLED"}
        msg = f"{added} new templates • {len(settings.templates)} in scene"
        if errors:
            msg += f" • {len(errors)} skipped. "+errors[0]
        self.report({"WARNING"} if errors else {"INFO"},msg)
        if self.open_editor and not bpy.app.background and bpy.ops.spp.output.poll():
            bpy.ops.spp.output("INVOKE_DEFAULT")
        return {"FINISHED"}


class SPP_OT_output_image(bpy.types.Operator,ImportHelper):
    bl_idname = "spp.output_image"
    bl_label = "Assign Export Input"
    bl_description = "Pack an image into the active Blender material for this output channel"
    bl_options = {"UNDO"}
    filter_glob: StringProperty(default="*.png;*.jpg;*.jpeg;*.tif;*.tiff;*.exr;*.tga;*.bmp;*.webp",
                                options={"HIDDEN"})
    key: StringProperty(options={"HIDDEN","SKIP_SAVE"})

    def execute(self,context):
        image = None
        try:
            mat = view_material(context)
            if self.key not in spec.EXTRA and self.key not in maps.MESH_IDS:
                raise ValueError("Choose a mesh map or extra channel")
            image = bpy.data.images.load(self.filepath,check_existing=False)
            # Loading is lazy. Querying dimensions requests the image buffer.
            width,height = image.size
            if image.source!="FILE" or min(width,height)<1 or max(width,height)>16384:
                raise ValueError("Choose a readable still image up to 16384 px")
            image.colorspace_settings.name = "Non-Color"
            image.pack()
            maps.set_input(mat,self.key,image)
        except (ValueError,RuntimeError,AttributeError,OSError) as exc:
            if image and not image.users:
                bpy.data.images.remove(image)
            self.report({"ERROR"},str(exc)[:160])
            return {"CANCELLED"}
        return {"FINISHED"}


class SPP_OT_save_output(bpy.types.Operator,ExportHelper):
    bl_idname = "spp.save_output"
    bl_label = "Save Output Template"
    bl_description = "Save enabled maps to a new experimental .spexp file. Local mask and constant white inputs need remapping"
    filename_ext = ".spexp"
    filter_glob: StringProperty(default="*.spexp",options={"HIDDEN"})
    check_existing: BoolProperty(default=False,options={"HIDDEN"})

    def invoke(self,context,event):
        settings = context.scene.spp_output
        preset = current(settings)
        stem = spec.clean(preset.name if preset else "Textures")
        self.filepath = str(Path(bpy.path.abspath(settings.directory))/(stem+".spexp"))
        return ExportHelper.invoke(self,context,event)

    def execute(self,context):
        path = Path(bpy.path.ensure_ext(bpy.path.abspath(self.filepath),".spexp"))
        try:
            spec.save(path,outputs(context.scene.spp_output))
        except (ValueError,OSError,RuntimeError) as exc:
            self.report({"ERROR"},str(exc)[:160])
            return {"CANCELLED"}
        self.report({"INFO"},"Template saved • "+path.name)
        return {"FINISHED"}


class SPP_OT_template_name(bpy.types.Operator):
    bl_idname = "spp.template_name"
    bl_label = "Name Output Template"
    bl_description = "Rename the active template in this Blender file"
    bl_options = {"UNDO"}
    title: StringProperty(name="Name",maxlen=63)

    def invoke(self,context,event):
        preset = current(context.scene.spp_output)
        if not preset:
            return {"CANCELLED"}
        self.title = preset.name
        return context.window_manager.invoke_props_dialog(self,width=340,confirm_text="Rename")

    def execute(self,context):
        s = context.scene.spp_output
        preset = current(s)
        if not preset or not self.title.strip():
            return {"CANCELLED"}
        name = spec.clean(self.title,60)
        if s.templates.get(name) and name!=preset.name:
            self.report({"ERROR"},"That template name is in use")
            return {"CANCELLED"}
        preset.name = name
        s.selected = preset.name
        return {"FINISHED"}


class SPP_OT_template_remove(bpy.types.Operator):
    bl_idname = "spp.template_remove"
    bl_label = "Remove Output Template"
    bl_description = "Remove the active template from this scene. Files on disk are kept"
    bl_options = {"UNDO"}

    def invoke(self,context,event):
        return context.window_manager.invoke_confirm(self,event)

    def execute(self,context):
        s = context.scene.spp_output
        index = s.templates.find(s.selected)
        if index<0:
            return {"CANCELLED"}
        s.templates.remove(index)
        s.selected = s.templates[min(index,len(s.templates)-1)].name if s.templates else ""
        if not s.selected:
            s.mode = "PBR"
            s.expand = False
        return {"FINISHED"}


class SPP_OT_output_turn(bpy.types.Operator):
    bl_idname = "spp.output_turn"
    bl_label = "Browse Outputs"
    bl_description = "Change the texture set or group of filenames shown in the preview"
    field: EnumProperty(items=[("SET","Texture set",""),("PAGE","Page","")])
    index: IntProperty(min=1)

    def execute(self,context):
        s = context.scene.spp_output
        if self.field=="SET":
            s.preview_set = self.index
        else:
            s.page = self.index
        return {"FINISHED"}


class SPP_OT_output_edit(bpy.types.Operator):
    bl_idname = "spp.output_edit"
    bl_label = "Edit Output Template"
    bl_options = {"UNDO"}
    action: EnumProperty(items=[("COPY","Make editable copy","Copy enabled maps to a new template"),
                               ("ADD","Add map","Append an independent packed output"),
                               ("REMOVE","Remove map","Remove this output from the custom template"),
                               ("NEW","New template","Start a new template with a base color map")])

    @classmethod
    def description(cls,context,properties):
        return {"COPY":"Make an editable copy of the included outputs",
                "ADD":"Add a map with three independent slots",
                "REMOVE":"Remove this map from the template",
                "NEW":"Start a template with a base color map"}[properties.action]

    def execute(self,context):
        s = context.scene.spp_output
        preset = current(s)
        try:
            if self.action=="COPY":
                label = preset.name if preset else next(title for k,title,_ in BUILTIN if k==s.mode)
                create(s,label+" copy",outputs(s))
            elif self.action=="NEW":
                create(s,"New template",spec.builtin("COLOR"))
            elif not preset:
                return {"CANCELLED"}
            elif self.action=="ADD":
                name = "$mesh_$textureSet_Map"+str(len(preset.maps)+1)
                add_map(preset,spec.Output(name,spec.gray("ao")+spec.gray("rough")+spec.gray("metal")))
                preset.index = len(preset.maps)-1
            elif self.action=="REMOVE":
                if not active(preset):
                    return {"CANCELLED"}
                preset.maps.remove(preset.index)
                preset.index = max(0,min(preset.index,len(preset.maps)-1))
        except ValueError as exc:
            self.report({"ERROR"},str(exc))
            return {"CANCELLED"}
        s.expand = True
        return {"FINISHED"}


class SPP_UL_output(bpy.types.UIList):
    def draw_item(self,context,layout,data,item,icon,active_data,active_propname,index):
        row = layout.row(align=True)
        row.prop(item,"enabled",text="")
        row.label(text=item.name)
        row.label(text=dict((k,v) for k,v,_ in TYPES)[item.kind])


def source_row(box,entry,label,index,color=False):
    slot = entry.slots[index]
    row = box.row(align=True)
    row.label(text=label)
    row.prop(slot,"source",text="")
    if not color and slot.source in spec.RGB:
        row.prop(slot,"component",text="")
    key = slot.original if slot.source=="UNAVAILABLE" else slot.source
    if key in maps.MESH_IDS or key in spec.EXTRA:
        mat = view_material(bpy.context)
        binding = mat.spp_output_images.get(key)
        available = binding and binding.image or maps.mesh_inputs(mat).get(maps.MESH_IDS.get(key))
        line = box.row(align=True)
        line.label(text=spec.Channel(key).label,icon="IMAGE_DATA" if available else "ERROR")
        if binding:
            line.prop(binding,"image",text="")
        elif available:
            line.label(text="Mesh map")
        line.operator("spp.output_image",text="" if available else "Load image",icon="FILE_FOLDER").key = key
    elif slot.source=="UNAVAILABLE":
        box.label(text="Choose an input for "+spec.Channel(slot.original).label,icon="ERROR")


def channel_editor(layout,preset):
    col = layout.column(align=True)
    row = col.row(align=True)
    row.template_list("SPP_UL_output","outputs",preset,"maps",preset,"index",rows=3,maxrows=3)
    side = row.column(align=True)
    side.operator("spp.output_edit",text="",icon="ADD").action = "ADD"
    side.operator("spp.output_edit",text="",icon="REMOVE").action = "REMOVE"
    entry = active(preset)
    if not entry:
        return
    col.prop(entry,"name",text="Name")
    row = col.row(align=True)
    row.prop(entry,"kind",text="")
    row.prop(entry,"depth",text="")
    if len(entry.slots)!=4:
        col.label(text="Missing map inputs",icon="ERROR")
        return
    if entry.kind in ("RGB","RGBA"):
        source_row(col,entry,"RGB",0,True)
    elif entry.kind=="GRAY":
        source_row(col,entry,"Gray",0)
    else:
        for i,key in enumerate("RGB"):
            source_row(col,entry,key,i)
    if entry.kind in ("RGBA","PACK4"):
        source_row(col,entry,"Alpha",3)


def arrows(row,field,current,count,label):
    for delta,icon in ((-1,"TRIA_LEFT"),(1,"TRIA_RIGHT")):
        index = 1+(current-1+delta)%count
        button = row.operator("spp.output_turn",text="",icon=icon)
        button.field,button.index = field,index
        if delta<0:
            row.label(text=f"{label} {current} / {count}")


def preview(context,layout,settings):
    try:
        items = outputs(settings)
        opts = options(settings)
        materials = maps.sets(context,opts.scope)
        index = min(len(materials),settings.preview_set)
        plan = maps.prepare(context,materials[index-1],items,opts)
    except (RuntimeError,ValueError,KeyError,TypeError,IndexError) as exc:
        layout.label(text=str(exc)[:65],icon="ERROR")
        return
    title = layout.row(align=True)
    count = len(plan.ready)
    title.label(text=plan.mat.spp_set or plan.mat.name,icon="MATERIAL")
    title.label(text=f"{count} / {len(plan.jobs)} ready  ·  {plan.size} px")
    if len(materials)>1:
        row = layout.row(align=True)
        row.alignment = "LEFT"
        arrows(row,"SET",index,len(materials),"Set")
    if plan.mat.get("spp_tile_count",0)>1 or uv_tiles.ATTR in plan.mat:
        layout.label(text="UV tile "+str(uv_tiles.number(uv_tiles.location(plan.mat))),icon="UV")
    box = layout.box().column(align=True)
    limit = 6 if settings.expand and settings.mode=="SAVED" else 8
    pages = (len(plan.jobs)+limit-1)//limit
    page = min(settings.page,pages)
    start = (page-1)*limit
    for job in plan.jobs[start:start+limit]:
        col = box.column(align=True)
        head = col.row(align=True)
        head.alert = bool(job.issues)
        head.label(text=job.name.as_posix(),icon="ERROR" if job.issues else "IMAGE_DATA")
        sub = col.row(align=True)
        if job.issues:
            sub.label(text="Needs "+", ".join(job.issues))
        else:
            depth = str(job.bits)+(" dithered" if job.dither else " bit")
            sub.label(text=f"{job.output.layout}  ·  {depth}  ·  {job.output.input_names}",icon="BLANK1")
        col.separator(factor=.35)
    if pages>1:
        row = layout.row(align=True)
        row.alignment = "LEFT"
        arrows(row,"PAGE",page,pages,"Page")
    if count<len(plan.jobs):
        layout.label(text="Incomplete maps will be skipped" if settings.skip else "Resolve missing inputs to export",
                     icon="INFO" if settings.skip else "ERROR")
    if any(job.output.estimated for job in plan.ready):
        layout.label(text="Converted maps are approximate",icon="INFO")


def draw_settings(context,layout):
    s = context.scene.spp_output
    layout.prop(s,"directory",text="Output folder")
    layout.separator(factor=.6)
    row = layout.split(factor=.47)
    left = row.column()
    right = row.column()
    line = left.row(align=True)
    line.prop(s,"mode",text="")
    line.operator("spp.load_output",text="",icon="IMPORT")
    line.operator("spp.save_output",text="",icon="EXPORT")
    line.operator("spp.output_edit",text="",icon="DUPLICATE").action = "COPY"
    line.operator("spp.output_edit",text="",icon="ADD").action = "NEW"
    if s.mode=="SAVED":
        line = left.row(align=True)
        line.prop_search(s,"selected",s,"templates",text="",icon="FILE")
        if current(s):
            line.operator("spp.template_name",text="",icon="GREASEPENCIL")
            line.operator("spp.template_remove",text="",icon="TRASH")
    opts = left.column(align=True)
    opts.use_property_split = True
    opts.use_property_decorate = False
    if s.mode!="MASK":
        opts.prop(s,"scope")
    opts.prop(s,"size")
    opts.prop(s,"depth")
    opts.prop(s,"margin",text="Padding (px)")
    if s.mode in {"PBR","AVATAR"}:
        left.prop(s,"dx")
    if s.mode=="SAVED":
        switches = left.column(align=True)
        switches.prop(s,"mesh_detail")
        line = switches.row(align=True)
        line.prop(s,"color_space",text="Color suffix")
        line.prop(s,"skip",text="Skip incomplete")
        preset = current(s)
        if preset:
            toggle = left.row()
            toggle.alignment = "LEFT"
            toggle.prop(s,"expand",emboss=False,icon="TRIA_DOWN" if s.expand else "TRIA_RIGHT")
            if s.expand:
                channel_editor(left,preset)
    preview(context,right,s)


class SPP_OT_output(bpy.types.Operator):
    bl_idname = "spp.output"
    bl_label = "Export Textures"
    bl_description = "Preview the output files and export your layered materials as PNGs"

    @classmethod
    def poll(cls,context):
        obj = context.active_object
        return bool(obj and obj.type=="MESH" and obj.active_material and
                    obj.active_material.spp_ready and context.mode in {"OBJECT","PAINT_TEXTURE"})

    def invoke(self,context,event):
        return context.window_manager.invoke_props_dialog(
            self,width=min(782,max(540,context.window.width-70)),confirm_text="Export")

    def draw(self,context):
        draw_settings(context,self.layout)

    def execute(self,context):
        s = context.scene.spp_output
        try:
            paths,count,skipped = maps.export_batch(context,s.directory,outputs(s),options(s))
        except (RuntimeError,TypeError,ValueError,OSError,KeyError,MemoryError,IndexError,OverflowError) as exc:
            self.report({"ERROR"},str(exc)[:190] or "Export failed. Try a smaller output size")
            return {"CANCELLED"}
        msg = f"{count} texture"+("" if count==1 else "s")
        if skipped:
            msg += f" • {skipped} skipped"
        msg += " • "+str(paths[0] if len(paths)==1 else paths[0].parent)
        self.report({"WARNING"} if skipped else {"INFO"},msg)
        return {"FINISHED"}


CLASSES = (SPP_OutputImage,SPP_ExportSlot,SPP_OutputMap,SPP_OutputPreset,SPP_OutputSettings,SPP_OT_load_output,
           SPP_OT_output_image,SPP_OT_save_output,SPP_OT_template_name,SPP_OT_template_remove,
           SPP_OT_output_turn,SPP_OT_output_edit,SPP_UL_output,SPP_OT_output)
