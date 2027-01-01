"""Reusable local shelf assets."""
import bpy
import numpy as np
from bpy.props import StringProperty

from . import (finishes, studio, graph, shapes, tools, brush_assets, tips, targets, workspace)
from .drawkit import raw_chip


def entries(context, state, tab):
    wm = context.window_manager
    mat = studio.material(context)
    layer = graph.selected(mat) if mat else None
    if tab=="MASK":
        from . import smart_ui
        return smart_ui.entries(context,layer)
    if tab == "SURFACE":
        query = wm.spp_finish_search.strip().casefold()
        category = wm.spp_finish_category
        verb = {"FILL":"Add","PAINT":"Paint","REPLACE":"Replace with"}[wm.spp_finish_mode]
        return [(v.label,("material",k),("FINISH",k),bool(layer and layer.finish == k),verb+" "+v.label)
                for k,v in finishes.FINISHES.items()
                if (query in (k+" "+v.category+" "+v.label).casefold() if query else category in {"ALL",v.category})]
    brush = context.tool_settings.image_paint.brush
    selected = brush.get("_spp_asset","") if brush and context.mode=="PAINT_TEXTURE" else ""
    current = mat.spp_stamp if mat else None
    stock = current.get("_spp_patch","") if current else ""
    if tab=="BRUSH":
        result = [(label,("tip",k),("ASSET","BRUSH",k),selected==k,label+" brush")
                  for k,(label,*_) in shapes.TIPS.items()]
        for item in bpy.data.brushes:
            if item.get("spp_local_tip") and not item.library and not item.get("_spp_asset"):
                tex = item.mask_texture
                chip = raw_chip(tex.image) if tex and tex.type=="IMAGE" else None
                result.append((item.name.removeprefix("Painter • "),chip,
                               ("ASSET","LOCAL",item.name),brush==item,item.name))
        return result
    result = []
    if mat:
        for image in sources(mat):
            key = str(image.session_uid)
            desc = "Project " if tab=="IMAGE" else "Stencil • "
            name = image.name
            result.append((name,raw_chip(image),("ASSET",tab+"_FILE",key),
                           current==image if tab=="IMAGE" else selected=="FILE:"+key, desc+name))
    if tab=="STENCIL":
        result += [(label,("shape",k),("ASSET","STENCIL",k),selected=="STENCIL:"+k,
                    "Paint through "+label) for k,label in shapes.STAMPS.items()]
    else:
        result += [(label,("patch",k),("ASSET","IMAGE",k),stock==k,"Place "+label+" on the model")
                   for k,label in shapes.PATCHES.items()]
    return result


def sources(mat):
    seen = set()
    def supported(img):
        if not img or img.session_uid in seen or img.get("_spp_patch"):
            return False
        seen.add(img.session_uid)
        return True
    if supported(mat.spp_stamp):
        yield mat.spp_stamp
    for img in bpy.data.images:
        if img.get("_spp_user_stamp") and supported(img):
            yield img
    for row in mat.spp_source:
        for item in row.inputs:
            if item.role != "Brush tip" and supported(item.image):
                yield item.image


def preview(tag,data):
    if tag=="smart":
        from . import mask_presets
        return mask_presets.preview(data)
    if tag=="patch":
        out = shapes.patch(data,112)
        out[:,:,:3] *= out[:,:,3:]
        return out
    if tag=="shape":
        alpha = shapes.pattern(data,112)
    elif tag=="tip":
        x,y = shapes.grid(112)
        alpha = shapes.tip(data,x,y)
    else:
        raise ValueError("Unknown shelf preview")
    out = np.ones((*alpha.shape,4),np.float32)
    out[:,:,:3] *= np.asarray([.86,.90,.934],np.float32)
    out *= alpha[:,:,None]
    return out


def user_image(mat, key):
    for img in sources(mat):
        if str(img.session_uid)==key:
            return img
    raise ValueError("Image no longer available")


def existing(key):
    return next((img for img in bpy.data.images if not img.library and img.get("_spp_patch")==key),None)


def patch(key,pixels=None):
    if key not in shapes.PATCHES:
        raise ValueError("Unknown decal")
    image = existing(key)
    if not image:
        image = graph.packed("Patch • "+shapes.PATCHES[key],shapes.patch(key) if pixels is None else pixels,color=True,alpha=True)
        image["_spp_patch"] = key
    return image


def select_brush(context, mat, tab, key, *, stencil=None):
    tools.brush_mode(context,mat,"PAINT")
    tools.restore_stencil(context.scene)
    if tab=="LOCAL":
        brush_assets.activate(context,bpy.data.brushes.get((key,None)))
        return
    tag = {"BRUSH":"","STENCIL":"STENCIL:","STENCIL_FILE":"FILE:"}[tab]+key
    brush = next((b for b in bpy.data.brushes if b.get("_spp_asset")==tag and
                  b.get("spp_local_tip") and b.asset_data and not b.library),None)
    screen = tab!="BRUSH"
    if brush:
        brush_assets.activate(context,brush)
    else:
        if tab=="BRUSH":
            name,spacing,rake,random = shapes.TIPS[key]
            pixels = shapes.tip(key,*shapes.grid(512))
        elif tab=="STENCIL":
            name = "Stencil • "+shapes.STAMPS[key]
            pixels = shapes.pattern(key)
        else:
            image = stencil or user_image(mat,key)
            name = "Stencil • "+image.name
            pixels = tips.channel(image)
            if float(np.max(pixels))<.002:
                pixels = tips.channel(image,alpha=True)
        brush = brush_assets.create(context,name,pixels,screen=screen)
        brush["_spp_asset"] = tag
        brush.blend = "MIX"
        brush.stroke_method = "SPACE"
        brush.spacing = 9 if screen else round(spacing*100)
        if not screen:
            slot = brush.mask_texture_slot
            slot.use_rake = rake
            slot.use_random = random
            if random:
                slot.random_angle = 6.283185
            if "CONSTANT" in brush.bl_rna.properties["curve_distance_falloff_preset"].enum_items.keys():
                brush.curve_distance_falloff_preset = "CONSTANT"
    data = context.scene.spp_paint
    data.draw_brush = brush
    data.eraser = False


class SPP_OT_asset(bpy.types.Operator):
    bl_idname = "spp.shelf_asset"
    bl_label = "Use Shelf Asset"
    bl_options = {"UNDO","INTERNAL"}
    tab: StringProperty(options={"SKIP_SAVE"})
    key: StringProperty(options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        return bool(studio.material(context) and context.mode in {"OBJECT","PAINT_TEXTURE"})

    def execute(self, context):
        try:
            mat = studio.material(context)
            if self.tab in {"IMAGE","IMAGE_FILE"}:
                mat.spp_stamp = patch(self.key) if self.tab=="IMAGE" else user_image(mat,self.key)
            else:
                select_brush(context,mat,self.tab,self.key)
        except (ValueError,KeyError,RuntimeError,TypeError,AttributeError) as exc:
            self.report({"WARNING"},str(exc)[:180])
            return {"CANCELLED"}
        return {"FINISHED"}


def apply(context,mat,tab,key):
    from . import region_tool
    region_tool.stop(context)
    if bpy.ops.spp.shelf_asset(tab=tab,key=key)=={"FINISHED"} and tab.startswith("IMAGE"):
        if workspace.viewport(context):
            bpy.ops.spp.project("INVOKE_DEFAULT",True,mode="DECAL")
        else:
            bpy.ops.spp.uv_stamp("INVOKE_DEFAULT",True)
