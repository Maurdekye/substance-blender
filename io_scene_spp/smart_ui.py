"""Smart mask shelf, context menu and portable presets."""
from base64 import b64decode
from collections import Counter
from functools import lru_cache
from pathlib import Path
import os
import struct
import tempfile

import bpy
from bpy.props import BoolProperty, CollectionProperty, StringProperty
from bpy_extras.io_utils import ExportHelper, ImportHelper

from . import deck, drawkit, mask_file, mask_presets, mask_tools, smart_masks, workspace


@lru_cache(maxsize=128)
def swatch(thumb):
    try:
        data = b64decode(thumb,validate=True)
        if len(data)==112**2:
            return "smart",data
    except ValueError:
        pass


CATEGORIES = (("ALL","All","Every mask"),("IMPORTED","Painter","Translated .spmsk files"),
              ("SAVED","Saved","Masks from the scene and .sbmask imports"),
              ("STARTER","Built-in","Original presets included with the add-on"))


def refresh(self,ctx):
    if ctx and ctx.screen and ctx.window:
        from . import interaction
        interaction.state(ctx)["shelf_MASK"] = 0
        deck.refresh(ctx)


def entries(ctx,layer,broad=False):
    wm = ctx.window_manager
    terms = [] if broad else wm.spp_mask_search.casefold().split()
    category = "ALL" if broad else wm.spp_mask_category
    active = layer.get("_spp_smart","") if layer and layer.mask else ""
    cards = []

    def matches(title,detail):
        content = (title+" "+detail).casefold()
        return all(term in content for term in terms)

    for p in ctx.scene.spp_smart_masks:
        imported = bool(p.get("spp_token"))
        if category not in {"ALL","IMPORTED" if imported else "SAVED"}:
            continue
        detail = p.get("spp_approx") or ("Saved • "+p.name)
        if not matches(p.name,detail):
            continue
        chip = swatch(p.thumb) if len(p.thumb)<18000 else None
        cards.append((p.name,chip,("ASSET","MASK",p.key),active==p.key,detail))
    if category in {"ALL","STARTER"}:
        for key,preset in mask_presets.STOCK.items():
            title = preset["name"]
            detail = " + ".join(s["name"] for s in preset["rows"][1:])
            if matches(title,detail):
                cards.append((title,("smart",key),("ASSET","MASK",key),active==key,detail))
    return cards


def header(p,ctx,x):
    from . import interface
    wm = ctx.window_manager
    active = bool(wm.spp_mask_search.strip()) or wm.spp_mask_category!="ALL"
    layer = mask_tools.current(ctx)
    cursor = p.w-12
    space = cursor-x
    if space<38:
        return
    if space<82:
        p.button((cursor-32,6,32,29),("MENU","smart"),"Mask library","more",bg=drawkit.RAISED)
        return
    actions = [("SMART_IMPORT","Import .spmsk or .sbmask files","open","Import",90)]
    if layer and layer.mask:
        actions.append(("SMART_SAVE","Create a reusable copy of this mask","save","Save mask",106))
    expanded = space>sum(a[4]+8 for a in actions)+125
    for action,tip,icon,label,width in actions:
        if cursor-x<82:
            break
        width = width if expanded else 32
        cursor -= width
        p.button((cursor,6,width,29),(action,),tip,icon,label if expanded else "",bg=drawkit.RAISED)
        cursor -= 8
    width = min(186,cursor-x-5)
    if active and width>=126:
        cursor -= 28
        p.button((cursor,6,27,29),("MASK_CLEAR",),"Show all masks","close",size=14)
        width -= 28
    if width>=85:
        labels = {k:title for k,title,_ in CATEGORIES}
        title = wm.spp_mask_search or ("All masks" if not active else labels[wm.spp_mask_category])
        interface.select(p,cursor-width,6,width,("MASK_FILTER",),title,"Find a mask","search",active,29)
    elif width>=30:
        p.button((cursor-31,6,31,29),("MASK_FILTER",),"Find a mask","search",active=active,bg=drawkit.FIELD)
    if cursor-x-width>245:
        p.text(x+12,20,"Drag to merge    •    Ctrl to replace",drawkit.MUTED,12,cursor-x-width-20)


def clear(ctx,source="ALL"):
    ctx.window_manager.spp_mask_search = ""
    ctx.window_manager.spp_mask_category = source


def reveal(ctx,source="ALL",key=None):
    from . import interaction
    clear(ctx,source)
    if ctx.window and ctx.screen:
        interaction.show_asset(ctx,"MASK",("ASSET","MASK",key) if key else None)
    deck.refresh(ctx)


class SPP_OT_mask_filter(bpy.types.Operator):
    bl_idname = "spp.mask_filter"
    bl_label = "Find a mask"
    bl_options = {"INTERNAL"}

    def invoke(self,ctx,event):
        return ctx.window_manager.invoke_popup(self,width=390)

    def draw(self,ctx):
        wm = ctx.window_manager
        layout = self.layout
        field = layout.row()
        field.activate_init = True
        field.prop(wm,"spp_mask_search",text="",icon="VIEWZOOM",placeholder="Name, effect or mesh map")
        layout.row(align=True).prop(wm,"spp_mask_category",expand=True)
        layout.separator()
        layout.operator_context = "INVOKE_DEFAULT"
        layout.operator("spp.smart_import",text="Import masks (.spmsk, .sbmask)",icon="FILE_FOLDER")

    def execute(self,ctx):
        return {"FINISHED"}


def warn(op,exc):
    op.report({"WARNING"},str(exc)[:180] or "Not enough memory for this mask")
    return {"CANCELLED"}


ERRORS = (OSError,ValueError,MemoryError,RuntimeError,IndexError,KeyError,ReferenceError)


class SPP_OT_smart_save(bpy.types.Operator):
    bl_idname = "spp.smart_save"
    bl_label = "Create Smart Mask"
    bl_description = "Save an independent copy of the mask and its effects to this scene's shelf"
    bl_options = {"UNDO"}

    name: StringProperty(name="Name",maxlen=64,options={"SKIP_SAVE"})
    adapt: BoolProperty(name="Adapt patterns to the destination",default=True,
        description="Rebuild unchanged patterns using the new mesh and UVs. Keep painted pixels and filters as copies")

    @classmethod
    def poll(cls,ctx):
        layer = mask_tools.current(ctx)
        return bool(layer and layer.mask and ctx.scene.is_editable)

    def invoke(self,ctx,event):
        self.name = mask_tools.current(ctx).name
        return ctx.window_manager.invoke_props_dialog(self,width=342,confirm_text="Save mask")

    def draw(self,ctx):
        layout = self.layout
        layout.prop(self,"name")
        layout.prop(self,"adapt")
        layout.label(text="Saves this stack in the .blend",icon="FILE_BLEND")
        layout.label(text="Links become independent snapshots.")

    def execute(self,ctx):
        layer = mask_tools.current(ctx)
        try:
            key = smart_masks.save(ctx.active_object,layer,ctx.scene,self.name or layer.name,self.adapt)
            layer["_spp_smart"] = key
            reveal(ctx,key=key)
            self.report({"INFO"},"Saved to Masks • "+smart_masks.find(ctx.scene,key).name)
            return {"FINISHED"}
        except ERRORS as exc:
            return warn(self,exc)


def import_one(scene,path,known):
    if not path.is_file():
        raise ValueError("Choose a local mask file")
    kind = path.suffix.lower()
    if kind==".sbmask":
        payload,data,planes = mask_file.read(path)
        smart_masks.store(scene,payload,data,planes)
        return True
    if kind!=".spmsk":
        raise ValueError("Choose a .spmsk or .sbmask file")
    from . import smart_recipe
    payload,data,token,skipped = smart_recipe.read(path)
    if token in known:
        return False
    labels = dict.fromkeys(mask_tools.LABELS[r["recipe"]["kind"]] for r in data["rows"]
                           if r["type"]=="pattern")
    key = smart_masks.store(scene,payload,data,b"")
    item = smart_masks.find(scene,key)
    item["spp_token"] = token
    item["spp_approx"] = "Translated • "+" + ".join(labels)
    item["spp_notes"] = ", ".join(skipped)
    known.add(token)
    return True


class SPP_OT_smart_import(bpy.types.Operator,ImportHelper):
    bl_idname = "spp.smart_import"
    bl_label = "Import Smart Masks"
    bl_description = "Translate local Painter .spmsk files to editable approximations or load .sbmask presets"
    bl_options = {"UNDO"}
    filename_ext = ".sbmask"
    filter_glob: StringProperty(default="*.sbmask;*.spmsk",options={"HIDDEN"})
    files: CollectionProperty(type=bpy.types.OperatorFileListElement,options={"HIDDEN","SKIP_SAVE"})
    directory: StringProperty(subtype="DIR_PATH",options={"HIDDEN","SKIP_SAVE"})

    @classmethod
    def poll(cls,ctx):
        return bool(ctx.scene and ctx.scene.is_editable)

    def draw(self,ctx):
        self.layout.label(text="Saved in this .blend under Masks",icon="PACKAGE")
        self.layout.label(text="Painter generators are approximate",icon="INFO")
        self.layout.label(text="Drag onto a layer. Ctrl replaces.")

    def invoke(self,ctx,event):
        if self.files or (self.filepath and self.properties.is_property_set("filepath")):
            return self.execute(ctx)
        return ImportHelper.invoke(self,ctx,event)

    def execute(self,ctx):
        if self.files and self.directory:
            folder = Path(bpy.path.abspath(self.directory))
            files = [folder/f.name for f in self.files if f.name and Path(f.name).name==f.name]
        else:
            files = [Path(bpy.path.abspath(self.filepath))] if self.filepath else []
        if not 1<=len(files)<=512:
            return warn(self,"Choose between 1 and 512 mask files")
        known = {item.get("spp_token") for item in ctx.scene.spp_smart_masks}
        added = duplicates = native = 0
        issues = Counter()
        for path in files:
            try:
                if import_one(ctx.scene,path,known):
                    if added:
                        ctx.scene.spp_smart_masks.move(0,added)
                    added += 1
                else:
                    duplicates += 1
                native += path.suffix.lower()==".spmsk"
            except (MemoryError,RecursionError):
                issues["Mask too large or complex"] += 1
                break
            except ERRORS+(OverflowError,TypeError,AttributeError,ArithmeticError,struct.error) as exc:
                issues[str(exc)[:82] or "Invalid mask"] += 1
        if not added+duplicates:
            return warn(self,issues.most_common(1)[0][0])
        reveal(ctx,"IMPORTED" if native==added+duplicates else "ALL")
        parts = [f"{added} added to Masks"]
        if duplicates:
            parts.append(f"{duplicates} already on shelf")
        if native:
            parts.append("Painter effects approximated")
        if issues:
            parts.append(f"{len(files)-added-duplicates} skipped")
            parts.append(issues.most_common(1)[0][0])
        self.report({"WARNING"} if issues else {"INFO"}," • ".join(parts))
        return {"FINISHED"}


class SPP_FH_smart(bpy.types.FileHandler):
    bl_idname = "SPP_FH_smart"
    bl_label = "Smart Masks"
    bl_import_operator = "spp.smart_import"
    bl_file_extensions = ".spmsk;.sbmask"

    @classmethod
    def poll_drop(cls,ctx):
        return bool(ctx.area and (ctx.area.type in {"VIEW_3D","IMAGE_EDITOR"}
                    or ctx.area.type=="NODE_EDITOR" and deck.active(ctx)))


class SPP_OT_smart_export(bpy.types.Operator,ExportHelper):
    bl_idname = "spp.smart_export"
    bl_label = "Export Smart Mask"
    bl_description = "Write the preset and any saved mask pixels to a portable .sbmask file"
    filename_ext = ".sbmask"
    filter_glob: StringProperty(default="*.sbmask",options={"HIDDEN"})
    key: StringProperty(options={"HIDDEN","SKIP_SAVE"})

    def invoke(self,ctx,event):
        item = smart_masks.find(ctx.scene,self.key)
        title = item.name if item else mask_presets.STOCK.get(self.key,{}).get("name","Mask")
        self.filepath = bpy.path.clean_name(title)+self.filename_ext
        return ExportHelper.invoke(self,ctx,event)

    def execute(self,ctx):
        try:
            data,planes = smart_masks.read(ctx.scene,self.key)
            payload = mask_file.encode(data,[planes])
            path = Path(bpy.path.abspath(self.filepath))
            if path.suffix.lower()!=self.filename_ext:
                raise ValueError("Choose a .sbmask filename")
            temp = None
            try:
                with tempfile.NamedTemporaryFile(dir=path.parent,delete=False,suffix=".sbmask") as f:
                    temp = Path(f.name)
                    f.write(payload)
                os.replace(temp,path)
                temp = None
            finally:
                if temp is not None:
                    temp.unlink(missing_ok=True)
            self.report({"INFO"},"Exported • "+path.name)
            return {"FINISHED"}
        except ERRORS as exc:
            return warn(self,exc)


class SPP_OT_smart_edit(bpy.types.Operator):
    bl_idname = "spp.smart_edit"
    bl_label = "Edit Smart Mask"
    bl_description = "Rename or remove a saved preset without changing applied masks"
    bl_options = {"UNDO","INTERNAL"}
    key: StringProperty(options={"HIDDEN","SKIP_SAVE"})
    remove: BoolProperty(options={"HIDDEN","SKIP_SAVE"})
    name: StringProperty(name="Name",maxlen=64,options={"SKIP_SAVE"})

    def invoke(self,ctx,event):
        p = smart_masks.find(ctx.scene,self.key)
        if not p:
            return {"CANCELLED"}
        self.name = p.name
        return ctx.window_manager.invoke_props_dialog(self,width=320,
            title="Remove from Masks?" if self.remove else "Rename Smart Mask",
            confirm_text="Remove" if self.remove else "Rename")

    def draw(self,ctx):
        if self.remove:
            self.layout.label(text=self.name,icon="MOD_MASK")
            self.layout.label(text="Applied masks stay on their layers.")
        else:
            self.layout.prop(self,"name")

    def execute(self,ctx):
        item = smart_masks.find(ctx.scene,self.key)
        if not item or not ctx.scene.is_editable:
            return {"CANCELLED"}
        if self.remove:
            lib = ctx.scene.spp_smart_masks
            lib.remove(next(i for i,x in enumerate(lib) if x.key==self.key))
        else:
            try:
                item.name = smart_masks.label(ctx.scene,self.name,self.key)
            except ValueError as exc:
                return warn(self,exc)
        deck.refresh(ctx)
        return {"FINISHED"}


class SPP_OT_smart_use(bpy.types.Operator):
    bl_idname = "spp.smart_use"
    bl_label = "Apply Smart Mask"
    bl_description = "Apply a mask to the selected layer or create a fill if the stack is empty"
    bl_options = {"INTERNAL"}
    key: StringProperty(options={"SKIP_SAVE"})
    replace: BoolProperty(options={"SKIP_SAVE"})

    def execute(self,ctx):
        from . import interaction
        area = ctx.area if ctx.area and ctx.area.type in {"VIEW_3D","IMAGE_EDITOR"} else interaction.main(ctx)
        if not area:
            return warn(self,"Open a 3D or UV view first")
        with workspace.override(ctx,area):
            if not bpy.ops.spp.drop.poll():
                return warn(self,"Choose a Painter material first")
            return bpy.ops.spp.drop("EXEC_DEFAULT",True,tab="MASK",key=self.key,masked=self.replace)


class SPP_OT_smart_options(bpy.types.Operator):
    bl_idname = "spp.smart_options"
    bl_label = "Smart Mask"
    bl_options = {"INTERNAL"}
    key: StringProperty(options={"SKIP_SAVE"})

    def invoke(self,ctx,event):
        return ctx.window_manager.invoke_popup(self,width=292)

    def draw(self,ctx):
        layout = self.layout
        item = smart_masks.find(ctx.scene,self.key)
        preset = mask_presets.STOCK.get(self.key)
        if not item and not preset:
            return
        from . import favorites
        layout.label(text=item.name if item else preset["name"],icon="MOD_MASK")
        favorites.option(layout,ctx,("ASSET","MASK",self.key))
        layout.separator()
        if item and item.get("spp_token"):
            layout.label(text="Translated Painter generator",icon="INFO")
            if item.get("spp_notes"):
                layout.label(text="Approximate or skipped")
                for note in item["spp_notes"].split(", "):
                    layout.label(text="• "+note.capitalize())
            layout.separator()
        for mode,title in ((False,"Apply to layer"),(True,"Replace mask")):
            op = layout.operator("spp.smart_use",text=title)
            op.key,op.replace = self.key,mode
        layout.separator()
        layout.operator("spp.smart_export",text="Export .sbmask",icon="EXPORT").key = self.key
        if item:
            layout.operator("spp.smart_edit",text="Rename",icon="GREASEPENCIL").key = self.key
            op = layout.operator("spp.smart_edit",text="Remove from shelf",icon="TRASH")
            op.key,op.remove = self.key,True

    def execute(self,ctx):
        return {"FINISHED"}


class SPP_MT_smart(bpy.types.Menu):
    bl_idname = "SPP_MT_smart"
    bl_label = "Smart Masks"

    def draw(self,ctx):
        layout = self.layout
        layout.operator_context = "INVOKE_DEFAULT"
        layout.operator("spp.smart_save",text="Create smart mask",icon="ADD")
        layout.operator("spp.smart_import",text="Import .spmsk or .sbmask",icon="IMPORT")
        layout.operator("spp.mask_filter",text="Find a mask",icon="VIEWZOOM")
        for p in ctx.scene.spp_smart_masks:
            layout.operator("spp.smart_options",text=p.name,icon="MOD_MASK").key = p.key
        layout.separator()
        for key,preset in mask_presets.STOCK.items():
            layout.operator("spp.smart_use",text=preset["name"]).key = key


CLASSES = (SPP_OT_smart_save,SPP_OT_smart_import,SPP_OT_smart_export,SPP_OT_smart_edit,
           SPP_OT_smart_use,SPP_OT_smart_options,SPP_OT_mask_filter,SPP_FH_smart,SPP_MT_smart)
