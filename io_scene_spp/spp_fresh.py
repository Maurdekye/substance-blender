"""Export a new project directly from a Blender model."""
from contextlib import nullcontext
from pathlib import Path
import struct
import traceback

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty
from bpy_extras.io_utils import ExportHelper

from . import graph, project_base
from .archive import open_project
from .mesh_capture import Model
from .project_create import NewProject
from .spp_bridge import CombinedRequired, export_set


def objects(context,selected):
    active = context.active_object
    items = [active] if active and active.type=="MESH" else []
    if selected:
        items.extend(sorted((o for o in context.selected_objects if o!=active and o.type=="MESH"),
                            key=lambda o:o.name))
    return items


def size_for(mat,size):
    if size!="AUTO":
        return int(size)
    if mat and mat.spp_ready:
        return min(4096,int(mat.spp_size))
    return 1024


def material(context,copy,mat,scene,size,mode):
    uid = scene.uid
    if mode=="MODEL":
        base = {"color":scene.diffuse,"rough":.5,"metal":0.}
        flags = project_base.write(copy,uid,base,size)
        return 1,len(flags)
    try:
        base = project_base.inputs(mat)
    except ValueError as exc:
        raise ValueError(f"{scene.name} • {exc}. Use Model only to start fresh") from exc
    if not mat or not mat.spp_ready or not mat.spp_layers:
        flags = project_base.write(copy,uid,base,size)
        return 1,len(flags)
    combined = mode=="COMBINED"
    if not combined:
        if any(l.source in {"OTHER","REBUILD","RECOVERED"} or l.get("spp_origin") for l in mat.spp_layers):
            raise ValueError(scene.name+" • use Combined appearance for reconstructed source layers")
        copy.base_flags[uid] = project_base.write(copy,uid,base,size,preview=False)
    else:
        copy.add_channels(uid,{flag for key,_,flag,*_ in graph.CHANNEL_INFO if key in base})
    try:
        added,_,maps,_,_ = export_set(context,copy,mat,combined,size,True,uid=uid)
    except CombinedRequired as exc:
        raise ValueError(f"{scene.name} • {exc}. Choose Combined appearance") from exc
    return added+int(not combined),maps


def export(context,output,selected=True,mode="LAYERS",size="AUTO",template=None,keep_vectors=False,
           vector_counts=None):
    if output.suffix.lower()!=".spp" or output.exists():
        raise ValueError("Choose a new .spp filename. Existing projects are never overwritten")
    if template and (template.suffix.lower()!=".spt" or not template.is_file()):
        raise ValueError("Locate your .spt project template or leave Template empty")
    targets = objects(context,selected)
    if not targets:
        raise ValueError("Select a UV-mapped mesh")
    wm = context.window_manager
    wm.progress_begin(0,100)
    try:
        model = Model(context,targets)
        sizes = [size_for(mat,size) for mat in model.inputs]
        rows = maps = 0
        with (open_project(template) if template else nullcontext()) as archive:
            copy = NewProject(model.parts,model.materials,sizes,archive)
            copy.keep_vectors = keep_vectors
            for i,(mat,scene,n) in enumerate(zip(model.inputs,model.materials,sizes)):
                wm.progress_update(10+80*i/len(model.inputs))
                count,previews = material(context,copy,mat,scene,n,mode)
                rows += count
                maps += previews
            wm.progress_update(90)
            copy.save(template,output)
            if vector_counts is not None:
                vector_counts[:] = copy.vector_counts
        return len(model.parts),len(model.materials),rows,maps
    finally:
        wm.progress_end()


class SPP_OT_new_project(bpy.types.Operator,ExportHelper):
    bl_idname = "export_scene.painter_model"
    bl_label = "New Painter Project from Model"
    bl_description = "Write the current UV model and material layers into a new experimental .spp"
    filename_ext = ".spp"
    filter_glob: StringProperty(default="*.spp",options={"HIDDEN"})
    check_existing: BoolProperty(default=False,options={"HIDDEN"})
    keep_vectors: BoolProperty(name="Vector fills",options={"SKIP_SAVE"},default=False,
        description="Try editable SVG paths for untouched color artwork. Other fills use bitmap pixels")
    selected: BoolProperty(name="Include other selected meshes",default=True,
        description="Include all selected meshes with viewport modifiers and the current pose")
    mode: EnumProperty(name="Contents",items=[
        ("LAYERS","Editable layers","Keep Blender paint, fills, folders and masks as individual layers. Bake unsupported blends"),
        ("COMBINED","Combined appearance","One material fill per set, including the current visible layers"),
        ("MODEL","Model only","Start each texture set with a plain base color")],default="LAYERS",
        options={"SKIP_SAVE"})
    size: EnumProperty(name="Resolution",items=[
        ("AUTO","Layer size","Use the Painter layer size or 1024 for plain Blender materials")]+
        [(str(2**n),str(2**n)+" px","") for n in range(8,13)],default="AUTO")
    template: StringProperty(name="Project template",subtype="FILE_PATH",options={"SKIP_SAVE"},
        description="Optional local revision 91 .spt with a single untiled stack")

    @classmethod
    def poll(cls,context):
        obj = context.active_object
        if not obj or obj.type!="MESH" or context.mode not in {"OBJECT","PAINT_TEXTURE"}:
            cls.poll_message_set("Select a UV mesh in Object or Texture Paint mode")
            return False
        return True

    def invoke(self,context,event):
        from .spp_export import next_path
        obj = context.active_object
        if not self.properties.is_property_set("mode") and any(
                slot.material and slot.material.spp_report for m in objects(context,self.selected)
                for slot in m.material_slots):
            self.mode = "COMBINED"
        if not self.filepath:
            name = bpy.path.clean_name(obj.name)+".spp"
            path = Path(bpy.data.filepath).with_name(name) if bpy.data.filepath else Path(name)
            self.filepath = str(next_path(path) if path.exists() else path)
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def draw(self,context):
        box = self.layout
        box.label(text="New project from model",icon="MESH_DATA")
        box.prop(self,"mode",text="")
        box.prop(self,"selected")
        box.prop(self,"size")
        if self.mode=="LAYERS":
            box.prop(self,"keep_vectors")
            if self.keep_vectors:
                box.label(text="Experimental • colors and paths only",icon="INFO")
        info = box.box()
        count = len(objects(context,self.selected))
        info.label(text="1 mesh" if count==1 else f"{count} meshes",icon="OBJECT_DATA")
        info.label(text="Current pose and modifiers")
        if self.mode=="COMBINED":
            info.label(text="One fill per texture set")
        elif self.mode=="LAYERS":
            info.label(text="Paint and masks saved as images")
        else:
            info.label(text="Plain base colors only")
        box.label(text="Optional template (.spt)",icon="FILE_FOLDER")
        box.prop(self,"template",text="")
        box.label(text="Experimental • keep your .blend",icon="INFO")

    def execute(self,context):
        if not self.filepath:
            self.report({"ERROR"},"Choose a new .spp filename")
            return {"CANCELLED"}
        path = Path(bpy.path.ensure_ext(bpy.path.abspath(self.filepath),".spp"))
        template = Path(bpy.path.abspath(self.template)) if self.template else None
        try:
            from . import vector_write
            vectors = []
            parts,sets,rows,maps = export(context,path,self.selected,self.mode,self.size,template,
                                          self.keep_vectors,vectors)
        except (ValueError,KeyError,TypeError,RuntimeError,OverflowError,struct.error,
                IndexError,MemoryError,OSError) as exc:
            if not isinstance(exc,(ValueError,OSError)):
                traceback.print_exc()
            self.report({"ERROR"},str(exc)[:300] or "Export failed. Try a smaller resolution")
            return {"CANCELLED"}
        self.report({"INFO"},f"{path.name} • {parts} parts • {sets} sets • {rows} layers • {maps} maps"+
                    vector_write.report(vectors))
        return {"FINISHED"}
