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
from . import model_binding, model_write, spp_plan, uv_tiles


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


def export(context,mat,source,output,all_sets,combined,size,bake_edits=False,mesh_mode="ORIGINAL",
           keep_vectors=False,vector_counts=None):
    if not available(mat):
        raise ValueError("Import the original .spp with this add-on version before exporting")
    if output.exists() or output.resolve()==source.resolve():
        raise ValueError("Choose a new filename. Existing projects are never overwritten")
    if not source.is_file():
        raise ValueError("Locate the source .spp in the export settings")
    materials = spp_plan.materials(mat,all_sets)
    if len({uv_tiles.identity(m) for m in materials})!=len(materials):
        raise ValueError("Duplicate texture sets. Export only the active material")
    source_id = mat.spp_report["spp_document"]
    wm = context.window_manager
    wm.progress_begin(0,len(materials)+2)
    try:
        with open_project(source) as archive:
            copy = ProjectCopy(archive,source_id)
            copy.keep_vectors = keep_vectors
            if mesh_mode!="ORIGINAL":
                model_write.update(context,copy,mat.spp_report,mesh_mode)
            totals = [0,0,0,0,0]
            for i,item in enumerate(materials):
                wm.progress_update(i+1)
                if not item.spp_layers and not combined:
                    continue
                try:
                    stats = export_set(context,copy,item,combined,size,bake_edits)
                except CombinedRequired as exc:
                    tip = ("Choose Combined appearance to bake this set" if bake_edits or
                           item.get("spp_tile_count",0)>1 else
                           "Try Bake edited layers or Combined appearance")
                    raise ValueError(f"{item.spp_set} • {exc}. {tip}") from exc
                totals = [x+y for x,y in zip(totals,stats)]
            wm.progress_update(len(materials)+1)
            changed = copy.save(source,output)
            if vector_counts is not None:
                vector_counts[:] = copy.vector_counts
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
        ("LAYERS","Editable layers","Keep source actions and bake new material details inside each layer"),
        ("COMBINED","Combined appearance","Bake the current material into a fill and keep the originals in a hidden folder"),
        ("EDITED","Bake edited layers","Bake unsupported blends against current lower layers. Keep replaced single-tile sources hidden")],
        default="LAYERS")
    mesh_mode: EnumProperty(name="Model",items=[
        ("ORIGINAL","Original mesh","Keep the embedded scene byte for byte"),
        ("POSITIONS","Current shape","Update point positions from the current pose and modifiers. Keep original UVs"),
        ("SURFACE","Shape, UVs and colors","Also include edits to the original UV maps and vertex colors"),
        ("ACTIVE","Use active UV map","Also replace the first stored map with the current working UVs")],
        default="ORIGINAL",options={"SKIP_SAVE"})
    keep_vectors: BoolProperty(name="Vector fills",options={"SKIP_SAVE"},default=False,
        description="Try editable SVG paths for untouched color artwork. Other fills use bitmap pixels")
    all_sets: BoolProperty(name="All imported texture sets",default=True,
        description="Include edits on other materials linked to this import, including separate objects")
    size: EnumProperty(name="Bake size",items=[
        ("AUTO","Layer size","Use each material's new layer size, up to 4096 px")]+
        [(str(2**n),str(2**n)+" px","") for n in range(8,13)],default="AUTO",
        description="Resolution for saved previews, generated layer inputs and combined appearance")

    @classmethod
    def poll(cls,context):
        if not available(active(context)):
            cls.poll_message_set("Reimport the original .spp to enable project export")
            return False
        return context.mode in {"OBJECT","PAINT_TEXTURE"}

    def invoke(self,context,event):
        mat = active(context)
        source = Path(mat.spp_report["spp_file"])
        self._bound = bool(mat.spp_report.get(model_binding.MODEL))
        self._plans = (spp_plan.check([mat]),spp_plan.check(spp_plan.materials(mat,True)))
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
        if getattr(self,"_bound",False):
            box.prop(self,"mesh_mode")
            if self.mesh_mode!="ORIGINAL":
                box.label(text="Same topology • all model parts",icon="MESH_DATA")
                box.label(text="Check baked maps and projection")
        box.prop(self,"all_sets")
        box.prop(self,"size")
        if self.mode in {"LAYERS","EDITED"}:
            box.prop(self,"keep_vectors")
            if self.keep_vectors:
                box.label(text="Experimental • colors and paths only",icon="INFO")
        plans = getattr(self,"_plans",None)
        if plans:
            spp_plan.draw(box,plans[int(self.all_sets)],self.mode)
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
            from . import vector_write
            vectors = []
            changed,stats = export(context,mat,source,path,self.all_sets,
                                   self.mode=="COMBINED",self.size,self.mode=="EDITED",self.mesh_mode,
                                   self.keep_vectors,vectors)
            added,modified,maps,held,baked = stats
        except (ValueError,KeyError,TypeError,RuntimeError,OverflowError,struct.error,
                IndexError,MemoryError,OSError) as exc:
            if not isinstance(exc,(ValueError,OSError)):
                traceback.print_exc()
            self.report({"ERROR"},str(exc)[:300] or "Export failed. Try a smaller bake size")
            return {"CANCELLED"}
        note = (f"{added} added • {modified} edited • {maps} saved maps"
                if changed else "Unchanged project copy")
        if changed and self.mesh_mode!="ORIGINAL" and not (added or modified or maps):
            note = "Updated model"
        if held:
            note += " • 1 hidden original" if held==1 else f" • {held} hidden originals"
        if baked:
            note += " • 1 baked blend" if baked==1 else f" • {baked} baked blends"
        self.report({"INFO"},f"{path.name} • {note}"+vector_write.report(vectors))
        return {"FINISHED"}


def menu(self,context):
    self.layout.operator_context = "INVOKE_DEFAULT"
    if available(active(context)):
        self.layout.operator("export_scene.painter_spp",text="Substance Painter Project Copy (.spp)")
    self.layout.operator("export_scene.painter_model",text="Substance Painter from Model (.spp)")


class SPP_MT_export(bpy.types.Menu):
    bl_idname = "SPP_MT_export"
    bl_label = "Export"

    def draw(self,context):
        layout = self.layout
        layout.operator_context = "INVOKE_DEFAULT"
        if available(active(context)):
            layout.operator("export_scene.painter_spp",text="Painter project (.spp)",icon="DUPLICATE")
        layout.operator("export_scene.painter_model",text="New project from model (.spp)",icon="MESH_DATA")
        layout.operator("wm.save_as_mainfile",text="Blender scene (.blend)",icon="FILE_TICK")
        layout.separator()
        layout.operator("spp.tool",text="Texture maps",icon="EXPORT").action = "EXPORT"
        layout.operator("spp.load_output",text="Import output templates (.spexp)",icon="IMPORT").open_editor = True
