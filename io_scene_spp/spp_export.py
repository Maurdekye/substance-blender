"""Save a verified new Painter project based on the original import."""
from pathlib import Path
import struct
import traceback

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty
from bpy_extras.io_utils import ExportHelper

from .archive import open_project
from .spp_bridge import CombinedRequired, export_set, remember
from .spp_save import ProjectCopy


def active(context):
    obj = context.active_object
    return obj.active_material if obj and obj.type=="MESH" else None


def available(mat):
    return bool(mat and mat.spp_ready and mat.spp_report and mat.spp_uid and
                mat.spp_report.get("spp_document") and mat.spp_report.get("spp_file"))


def next_path(path):
    name = path.stem+" - Blender"
    result = path.with_name(name+".spp")
    number = 1
    while result.exists():
        number += 1
        result = path.with_name(f"{name} {number}.spp")
    return result


def export(context,mat,source,output,all_sets,combined,size):
    if not available(mat):
        raise ValueError("Import the original .spp with this add-on version before exporting")
    if output.exists() or output.resolve()==source.resolve():
        raise ValueError("Choose a new filename. Existing projects are never overwritten")
    if not source.is_file():
        raise ValueError("Locate the source .spp in the export settings")
    materials = [mat]
    if all_sets:
        for candidate in bpy.data.materials:
            if (candidate!=mat and candidate.spp_ready and candidate.spp_report==mat.spp_report
                    and candidate.users and candidate.spp_uid and candidate.spp_layers):
                materials.append(candidate)
    if len({m.spp_uid for m in materials})!=len(materials):
        raise ValueError("Duplicate texture sets. Export only the active material")
    source_id = mat.spp_report["spp_document"]
    wm = context.window_manager
    wm.progress_begin(0,len(materials)+2)
    try:
        with open_project(source) as archive:
            copy = ProjectCopy(archive,source_id)
            totals = [0,0,0]
            for i,item in enumerate(materials):
                wm.progress_update(i+1)
                if not item.spp_layers and not combined:
                    continue
                try:
                    stats = export_set(context,copy,item,combined,size)
                except CombinedRequired as exc:
                    raise ValueError(f"{item.spp_set} • {exc}. Choose Combined appearance to bake this set") from exc
                totals = [x+y for x,y in zip(totals,stats)]
            wm.progress_update(len(materials)+1)
            changed = copy.save(source,output)
    finally:
        wm.progress_end()
    return changed,totals


class SPP_OT_save_project(bpy.types.Operator,ExportHelper):
    bl_idname = "export_scene.painter_spp"
    bl_label = "Export Painter Project"
    bl_description = "Write edits into a new .spp using the original imported file. Experimental"
    filename_ext = ".spp"
    filter_glob: StringProperty(default="*.spp",options={"HIDDEN"})
    check_existing: BoolProperty(default=False,options={"HIDDEN"})
    source: StringProperty(name="Original .spp",subtype="FILE_PATH",options={"SKIP_SAVE"})
    mode: EnumProperty(name="Contents",items=[
        ("LAYERS","Editable layers","Keep source actions. Save added paint as embedded bitmap fills"),
        ("COMBINED","Combined appearance","Bake the current material into a fill and keep the originals in a hidden folder")],
        default="LAYERS")
    all_sets: BoolProperty(name="All imported texture sets",default=True,
        description="Include edits on other materials linked to this import, including separate objects")
    size: EnumProperty(name="Bake size",items=[
        ("AUTO","Layer size","Use each material's new layer size, up to 4096 px")]+
        [(str(2**n),str(2**n)+" px","") for n in range(8,13)],default="AUTO",
        description="Resolution for saved channel previews and combined appearance")

    @classmethod
    def poll(cls,context):
        if not available(active(context)):
            cls.poll_message_set("Reimport the original .spp to enable project export")
            return False
        return context.mode in {"OBJECT","PAINT_TEXTURE"}

    def invoke(self,context,event):
        source = Path(active(context).spp_report["spp_file"])
        if not self.source:
            self.source = str(source)
        if not self.filepath:
            self.filepath = str(next_path(source))
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def draw(self,context):
        box = self.layout
        box.label(text="Save a new copy",icon="DUPLICATE")
        box.prop(self,"mode",text="")
        if self.mode=="LAYERS":
            box.label(text="Paint becomes bitmap fills.")
            box.label(text="Mask steps become one image.")
        else:
            box.label(text="One fill for the current result.")
            box.label(text="Originals in a hidden folder.")
        box.prop(self,"all_sets")
        box.prop(self,"size")
        mat = active(context)
        if mat and any(m.get("spp_tile_count",0)>1 for m in bpy.data.materials
                       if m==mat or self.all_sets and m.spp_report==mat.spp_report):
            box.label(text="UV tiles • edit 1001 only",icon="INFO")
        box.separator()
        box.label(text="Original project",icon="FILE_FOLDER")
        box.prop(self,"source",text="")
        box.label(text="Experimental • keep your .blend",icon="INFO")

    def execute(self,context):
        mat = active(context)
        if not self.filepath:
            self.report({"ERROR"},"Choose a new .spp filename")
            return {"CANCELLED"}
        path = Path(bpy.path.ensure_ext(bpy.path.abspath(self.filepath),".spp"))
        source = Path(bpy.path.abspath(self.source or mat.spp_report["spp_file"]))
        try:
            changed,(added,modified,maps) = export(context,mat,source,path,self.all_sets,
                                                  self.mode=="COMBINED",self.size)
        except (ValueError,KeyError,TypeError,RuntimeError,OverflowError,struct.error,
                IndexError,MemoryError,OSError) as exc:
            if not isinstance(exc,(ValueError,OSError)):
                traceback.print_exc()
            self.report({"ERROR"},str(exc)[:300] or "Export failed. Try a smaller bake size")
            return {"CANCELLED"}
        note = (f"{added} added • {modified} edited • {maps} saved maps"
                if changed else "Unchanged project copy")
        self.report({"INFO"},f"{path.name} • {note}")
        return {"FINISHED"}


def menu(self,context):
    self.layout.operator_context = "INVOKE_DEFAULT"
    self.layout.operator("export_scene.painter_spp",text="Substance Painter Project (.spp)")


class SPP_MT_export(bpy.types.Menu):
    bl_idname = "SPP_MT_export"
    bl_label = "Export"

    def draw(self,context):
        layout = self.layout
        layout.operator_context = "INVOKE_DEFAULT"
        layout.operator("export_scene.painter_spp",text="Painter project (.spp)",icon="DUPLICATE")
        layout.operator("wm.save_as_mainfile",text="Blender scene (.blend)",icon="FILE_TICK")
        layout.separator()
        layout.operator("spp.tool",text="Texture maps",icon="EXPORT").action = "EXPORT"
