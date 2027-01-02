"""Local .sppr and .spsm assets. No preset, library link or executable is bundled."""
import base64
from collections import Counter
import json
import math
from pathlib import Path
import struct

import bpy
from bpy.props import BoolProperty, CollectionProperty, EnumProperty, StringProperty
from bpy_extras.io_utils import ImportHelper
import numpy as np

from . import graph, patterns, preset_read, tip_stack
from .brush_pad import SIDE

CATEGORIES = [("ALL","All","Show all brushes"),("STARTER","Built-in","Included tips"),
              ("IMPORTED","Imported","Painter tool presets"),("SAVED","Saved","Your local brushes"),
              ("PHYSICS","Particles","Simulate marks on the surface")]
MAX_FILES = 512
PIXEL_BUDGET = 32*1024*1024
PROBLEMS = (OSError, ValueError, KeyError, TypeError, IndexError, RuntimeError,
            AttributeError, OverflowError, struct.error)


def name_for(value):
    text = "".join("-" if c in "/\\" else c for c in value if c.isprintable()).strip()
    return "Painter • "+(text.encode("utf8")[:48].decode("utf8","ignore") or "Brush")


def label(spec):
    if spec.particles:
        return "Particles"
    if spec.shape=="DataSourceText":
        return "Text stamp"
    if spec.kind=="RIBBON":
        return "Ribbon stamp"
    if spec.kind=="SURFACE":
        return "Surface stamp"
    if spec.tool=="SMEAR":
        return "Smudge"
    return "Bitmap" if spec.bitmap is not None else "Procedural tip"


def configure(brush,spec):
    """Convert spacing to percent of diameter and brush size to an initial pixel radius."""
    cfg = spec.settings
    brush.image_brush_type = spec.tool
    brush.stroke_method = "SPACE"
    brush.size = min(2000,max(1,round(cfg["width"]*500)))
    brush.spacing = min(1000,max(1,round(cfg["spacing"]*100)))
    brush.strength = cfg["opacity"]*cfg["flow"]
    brush.use_pressure_size = cfg["pressure_size"] and cfg["min_size"]<1.
    brush.use_pressure_strength = cfg["pressure_flow"] and cfg["min_flow"]<1.
    brush.use_accumulate = cfg["flow"]<1. and cfg["opacity"]>=.9999
    brush.curve_distance_falloff_preset = "CONSTANT"
    brush.jitter_unit = "BRUSH"
    brush.jitter = cfg["scatter"]
    slot = brush.mask_texture_slot
    slot.mask_map_mode = "VIEW_PLANE"
    slot.angle = cfg["rotation"]%math.tau
    slot.use_rake = cfg["follow"]
    # Blender's rake turns the vertical tip axis into the stroke direction.
    # Ribbon input runs along X. Keep discrete text stamps upright and legible.
    if spec.kind=="RIBBON":
        if spec.shape=="DataSourceText":
            slot.use_rake = False
            brush.spacing = 105
        else:
            slot.angle = (cfg["rotation"]+math.pi*.5)%math.tau
    slot.use_random = cfg["angle_jitter"]>.0001
    slot.random_angle = min(math.tau,cfg["angle_jitter"]*2.)
    brush.use_secondary_overlay = False
    if spec.particles:
        # The workspace runs the surface solver. In Blender's regular Texture
        # Paint workspace the asset is a static impression of the same effect.
        brush["spp_particles"] = json.dumps(spec.particles,sort_keys=True)
        brush.spacing = 78
        brush.size = 102
        brush.use_pressure_size = True
        brush.use_pressure_strength = False
        brush.use_accumulate = False
    brush["spp_preset_kind"] = label(spec)
    brush["spp_preset_config"] = json.dumps(cfg,sort_keys=True)
    brush["spp_preset_tip"] = spec.shape[:80]
    brush["spp_preset_material"] = spec.material[:80]
    brush["spp_preset_bitmap"] = spec.bitmap is not None


def thumbnail(pixels):
    """Box sample an alpha for the shelf so the GPU never loads the full tip on scroll."""
    h,w = pixels.shape
    n = SIDE*4
    y = np.minimum(h-1,((np.arange(n)+.5)*h/n).astype(int))
    x = np.minimum(w-1,((np.arange(n)+.5)*w/n).astype(int))
    thumb = pixels[y[:,None],x].reshape(SIDE,4,SIDE,4).mean((1,3))
    return base64.b64encode(np.rint(thumb.clip(0,1)*255).astype(np.uint8)).decode("ascii")


def preview(brush):
    raw = brush.get("spp_preset_preview") if brush else None
    if isinstance(raw,str) and len(raw)==SIDE*SIDE*4//3:
        try:
            data = base64.b64decode(raw,validate=True)
            if len(data)==SIDE*SIDE:
                return data
        except ValueError:
            pass
    return b""


def create(spec,side,key):
    pixels = spec.tip(side)
    if (pixels.ndim!=2 or min(pixels.shape)<1 or max(pixels.shape)>side or
            not np.isfinite(pixels).all() or float(np.max(pixels))<.002):
        raise ValueError("Invalid or empty brush tip")
    name = name_for(spec.name)
    image = graph.packed(name,patterns.mask_pixels(pixels))
    tex = brush = None
    try:
        tex = bpy.data.textures.new(name,type="IMAGE")
        tex.image = image
        tex.extension = "CLIP"
        tex.use_alpha = False
        brush = bpy.data.brushes.new(name,mode="TEXTURE_PAINT")
        brush.mask_texture = tex
        configure(brush,spec)
        brush["spp_preset_preview"] = thumbnail(pixels)
        brush["spp_local_tip"] = True
        brush[tip_stack.CUSTOM] = True
        if spec.shape=="DataSourceText":
            brush["spp_lettering"] = json.dumps(spec.parameters,ensure_ascii=False)
        if key:
            brush["spp_preset_id"] = key
        brush.asset_mark()
        brush.asset_data.description = label(spec)+" • local Painter preset"
        brush.use_fake_user = True
        return brush
    except Exception:
        if brush:
            bpy.data.brushes.remove(brush)
        if tex:
            bpy.data.textures.remove(tex)
        bpy.data.images.remove(image)
        raise


def load(paths,side,materials=None):
    from . import material_preset, mat_recipe, mat_ui
    if not paths or len(paths)>MAX_FILES:
        raise ValueError(f"Choose 1–{MAX_FILES} preset files")
    if side not in (128,256,512,1024):
        raise ValueError("Unknown brush resolution")
    known = {b["spp_preset_id"]:b for b in bpy.data.brushes
             if not b.library and b.asset_data and b.get("spp_preset_id") and
             not b.get(tip_stack.WORKING) and not tip_stack.screen(b) and
             tip_stack.ERASING not in b and b.mask_texture and b.mask_texture.type=="IMAGE"
             and b.mask_texture.image}
    found,issues = [],Counter()
    stored = {m["spp_fill_id"]:m for m in material_preset.assets()}
    folders = {m["spp_material_id"]:m for m in mat_ui.assets()}
    added = tips = 0
    for path in paths:
        try:
            if Path(path).suffix.lower()==".spsm":
                if materials is None:
                    raise ValueError("Smart material")
                rows,raw,token = mat_recipe.read(path)
                if token not in folders:
                    folders[token] = mat_ui.create(rows,raw,token)
                    added += 1
                materials.append(folders[token])
                continue
            spec = preset_read.read(path,side)
            if isinstance(spec,material_preset.Fill):
                if materials is None:
                    raise ValueError("Material preset")
                if spec.token not in stored:
                    stored[spec.token] = material_preset.create(spec)
                    added += 1
                materials.append(stored[spec.token])
                continue
            key = f"{spec.token}-{side}"
            if key not in known:
                if (tips+1)*side*side>PIXEL_BUDGET:
                    raise ValueError("Import remaining files in another batch or choose smaller tips")
                known[key] = create(spec,side,key)
                tips += 1
                added += 1
            found.append(known[key])
        except PROBLEMS as exc:
            reason = (str(exc)[:96] if isinstance(exc,ValueError) else "Unreadable preset")
            issues[reason or "Unreadable preset"] += 1
            print("Painter brush •",Path(path).name,"•",str(exc)[:180])
    return found,added,issues


def refresh(self,context):
    if not context or not context.window or not context.screen:
        return
    from . import deck, interaction
    interaction.state(context)["shelf_BRUSH"] = 0
    deck.refresh(context)


def show(context,first):
    from . import interaction
    wm = context.window_manager
    wm.spp_brush_search = ""
    wm.spp_brush_category = "IMPORTED"
    if context.window and context.screen:
        from . import palette
        state = interaction.state(context)
        state["tab"] = "BRUSH"
        refresh(None,context)
        entries = palette.entries(context,state,"BRUSH")
        state["shelf_BRUSH"] = next((i for i,row in enumerate(entries)
            if row[2]==("ASSET","LOCAL",first.name)),0)


class SPP_OT_preset_import(bpy.types.Operator,ImportHelper):
    bl_idname = "import_scene.painter_brushes"
    bl_label = "Import Brushes and Smart Materials"
    bl_description = "Add local .sppr and .spsm files to Brushes or Materials. Generated effects are approximations"
    bl_options = {"UNDO"}
    filename_ext = ".sppr"
    filter_glob: StringProperty(default="*.sppr;*.spsm",options={"HIDDEN"})
    files: CollectionProperty(type=bpy.types.OperatorFileListElement,options={"HIDDEN","SKIP_SAVE"})
    directory: StringProperty(subtype="DIR_PATH",options={"HIDDEN","SKIP_SAVE"})
    side: EnumProperty(name="Maximum tip size",default="256",
                       items=[(str(n),str(n)+" px","Maximum side length") for n in (128,256,512,1024)])
    activate: BoolProperty(default=True,name="Select a single brush after import",
                           description="With an active Painter material, start painting with this preset")

    def draw(self,context):
        layout = self.layout
        layout.prop(self,"side")
        layout.prop(self,"activate")
        layout.label(text="Saved inside this .blend",icon="PACKAGE")
        layout.label(text="Smart materials add editable folders",icon="MATERIAL")
        layout.label(text="Procedural effects are approximate",icon="INFO")

    def invoke(self,context,event):
        if self.files or (self.filepath and self.properties.is_property_set("filepath")):
            return self.execute(context)
        return ImportHelper.invoke(self,context,event)

    def execute(self,context):
        from . import palette, studio
        if self.files and self.directory:
            folder = Path(bpy.path.abspath(self.directory))
            paths = [folder/f.name for f in self.files if f.name and Path(f.name).name==f.name]
        else:
            paths = [Path(bpy.path.abspath(self.filepath))] if self.filepath else []
        try:
            materials = []
            items,added,issues = load(paths,int(self.side),materials)
        except (ValueError,MemoryError) as exc:
            self.report({"ERROR"},str(exc) or "Try fewer files or smaller tips")
            return {"CANCELLED"}
        parts = [f"{added} imported"]
        count = len(items)+len(materials)
        if count>added:
            parts.append(f"{count-added} already on shelf")
        if materials:
            parts.append(f"{len(materials)} on Materials")
        n = sum("spp_material_recipe" in m for m in materials)
        if n:
            parts.append(f"{n} smart • approximate")
        if issues:
            parts.append(f"{sum(issues.values())} skipped")
            parts.extend(f"{k} ({n})" for k,n in issues.most_common(3))
        if not count:
            self.report({"WARNING"}," • ".join(parts))
            return {"CANCELLED"}
        if items:
            show(context,items[0])
        else:
            from . import deck, interaction
            context.window_manager.spp_finish_search = ""
            context.window_manager.spp_finish_category = "SMART" if n==len(materials) else "LOCAL"
            if n and context.window_manager.spp_finish_mode=="REPLACE":
                context.window_manager.spp_finish_mode = "FILL"
            if context.screen and context.window:
                state = interaction.state(context)
                state["tab"] = "SURFACE"
                state["shelf_SURFACE"] = 0
                deck.refresh(context)
        mat = studio.material(context)
        if self.activate and count==1 and items and mat and context.mode in {"OBJECT","PAINT_TEXTURE"}:
            try:
                from . import deck
                if deck.active(context) and "spp_particles" in items[0]:
                    palette.apply(context,mat,"LOCAL",items[0].name)
                else:
                    palette.select_brush(context,mat,"LOCAL",items[0].name)
            except PROBLEMS as exc:
                parts.append("Choose from Brushes • "+str(exc)[:95])
        self.report({"WARNING"} if issues else {"INFO"}," • ".join(parts))
        return {"FINISHED"}


class SPP_FH_preset(bpy.types.FileHandler):
    bl_idname = "SPP_FH_preset"
    bl_label = "Painter Brushes and Materials"
    bl_import_operator = "import_scene.painter_brushes"
    bl_file_extensions = ".sppr;.spsm"

    @classmethod
    def poll_drop(cls,context):
        from . import deck
        return bool(context.area and (context.area.type in {"VIEW_3D","IMAGE_EDITOR"}
                    or context.area.type=="NODE_EDITOR" and deck.active(context)))


class SPP_OT_brush_filter(bpy.types.Operator):
    bl_idname = "spp.brush_filter"
    bl_label = "Find a brush"
    bl_options = {"INTERNAL"}

    def invoke(self,context,event):
        return context.window_manager.invoke_popup(self,width=402)

    def draw(self,context):
        wm = context.window_manager
        layout = self.layout
        field = layout.row()
        field.activate_init = True
        field.prop(wm,"spp_brush_search",text="",icon="VIEWZOOM",placeholder="Search brushes")
        layout.row(align=True).prop(wm,"spp_brush_category",expand=True)
        layout.separator()
        layout.operator_context = "INVOKE_DEFAULT"
        layout.operator("import_scene.painter_brushes",text="Import brushes (.sppr)",icon="FILE_FOLDER")

    def execute(self,context):
        return {"FINISHED"}


CLASSES = (SPP_OT_preset_import,SPP_FH_preset,SPP_OT_brush_filter)
