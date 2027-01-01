"""Smart mask shelf, context menu and portable presets."""
from base64 import b64decode
from functools import lru_cache
from pathlib import Path
import os
import tempfile

import bpy
from bpy.props import BoolProperty, StringProperty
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


def entries(ctx,layer):
    active = layer.get("_spp_smart","") if layer and layer.mask else ""
    cards = []
    for p in ctx.scene.spp_smart_masks:
        chip = swatch(p.thumb) if len(p.thumb)<18000 else None
        cards.append((p.name,chip,("ASSET","MASK",p.key),active==p.key,"Saved • "+p.name))
    for key,preset in mask_presets.STOCK.items():
        title = preset["name"]
        detail = " + ".join(s["name"] for s in preset["rows"][1:])
        cards.append((title,("smart",key),("ASSET","MASK",key),active==key,detail))
    return cards


def header(p,ctx,x):
    w = p.w
    layer = mask_tools.current(ctx)
    can_save = layer and layer.mask
    if w-x>554:
        p.text(x+12,20,"Drag to merge    •    Ctrl to replace",drawkit.MUTED,12,w-x-280)
    if w-x>240:
        p.button((w-122,6,106,29),"SMART_IMPORT","Import a .sbmask file","open","Import",bg=drawkit.RAISED)
        if can_save:
            p.button((w-238,6,108,29),"SMART_SAVE","Create a reusable copy of this mask",
                     "save","Save mask",bg=drawkit.RAISED)
    elif w-x>82:
        if can_save:
            p.button((w-82,6,32,29),"SMART_SAVE","Create smart mask","save",bg=drawkit.RAISED)
        p.button((w-44,6,32,29),"SMART_IMPORT","Import .sbmask","open",bg=drawkit.RAISED)
    elif w-x>42:
        p.button((w-41,6,32,29),("MENU","smart"),"Mask library","more",bg=drawkit.RAISED)


def reveal(ctx):
    from . import interaction
    if ctx.window and ctx.screen:
        interaction.state(ctx).update(tab="MASK",shelf_MASK=0)
    deck.refresh(ctx)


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
            reveal(ctx)
            self.report({"INFO"},"Saved to Masks • "+smart_masks.find(ctx.scene,key).name)
            return {"FINISHED"}
        except ERRORS as exc:
            return warn(self,exc)


class SPP_OT_smart_import(bpy.types.Operator,ImportHelper):
    bl_idname = "spp.smart_import"
    bl_label = "Import Smart Mask"
    bl_description = "Add a Substance Blender .sbmask preset to this scene"
    bl_options = {"UNDO"}
    filename_ext = ".sbmask"
    filter_glob: StringProperty(default="*.sbmask",options={"HIDDEN"})

    @classmethod
    def poll(cls,ctx):
        return bool(ctx.scene and ctx.scene.is_editable)

    def execute(self,ctx):
        try:
            payload,data,planes = mask_file.read(bpy.path.abspath(self.filepath))
            key = smart_masks.store(ctx.scene,payload,data,planes)
            reveal(ctx)
            self.report({"INFO"},"Imported • "+smart_masks.find(ctx.scene,key).name)
            return {"FINISHED"}
        except ERRORS as exc:
            return warn(self,exc)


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
        return ctx.window_manager.invoke_popup(self,width=244)

    def draw(self,ctx):
        layout = self.layout
        item = smart_masks.find(ctx.scene,self.key)
        preset = mask_presets.STOCK.get(self.key)
        if not item and not preset:
            return
        layout.label(text=item.name if item else preset["name"],icon="MOD_MASK")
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
        layout.operator("spp.smart_import",text="Import .sbmask",icon="IMPORT")
        for p in ctx.scene.spp_smart_masks:
            layout.operator("spp.smart_options",text=p.name,icon="MOD_MASK").key = p.key
        layout.separator()
        for key,preset in mask_presets.STOCK.items():
            layout.operator("spp.smart_use",text=preset["name"]).key = key


CLASSES = (SPP_OT_smart_save,SPP_OT_smart_import,SPP_OT_smart_export,SPP_OT_smart_edit,
           SPP_OT_smart_use,SPP_OT_smart_options,SPP_MT_smart)
