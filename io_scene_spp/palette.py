"""Reusable local shelf assets."""
import bpy

from . import unified, thumbs
import numpy as np
from bpy.props import StringProperty

from . import (finishes, studio, graph, shapes, tools, brush_assets, tips, targets, workspace, tip_stack, deck)
from .drawkit import raw_chip


def entries(context,state,tab):
    return browse(context,state,tab)[0]


def browse(context,state,tab):
    if state.get("finder"):
        from . import asset_search
        return asset_search.results(context,state["finder"])
    from . import favorites
    cards = items(context,tab,physics=bool(favorites.view(state,tab)))
    return favorites.arrange(context.scene,state,tab,cards)


def items(context,tab,broad=False,physics=False):
    wm = context.window_manager
    mat = studio.material(context)
    layer = graph.selected(mat) if mat else None
    if tab=="MASK":
        from . import smart_ui
        return smart_ui.entries(context,layer,broad)
    if tab == "SURFACE":
        query = "" if broad else wm.spp_finish_search.strip().casefold()
        category = "ALL" if broad else wm.spp_finish_category
        verb = {"FILL":"Add","PAINT":"Paint","REPLACE":"Replace with"}[wm.spp_finish_mode]
        from . import material_preset, mat_ui
        smart = mat_ui.entries(query,category,wm.spp_finish_mode,mat_ui.current(mat))
        single = material_preset.entries(query,category,verb)+[(v.label,("material",k),("FINISH",k),bool(layer and layer.finish == k),verb+" "+v.label)
                for k,v in finishes.FINISHES.items()
                if (query in (k+" "+v.category+" "+v.label).casefold() if query else category in {"ALL",v.category})]
        return single+smart if category=="ALL" and not query else smart+single
    brush = tip_stack.painter(context.tool_settings.image_paint.brush)
    selected = brush.get("_spp_asset","") if brush and context.mode=="PAINT_TEXTURE" else ""
    current = mat.spp_stamp if mat else None
    stock = current.get("_spp_patch","") if current else ""
    if tab=="BRUSH":
        from . import particle_styles, particle_tool
        include_physics = broad or physics
        physics = particle_tool.active(context)
        if tip_stack.screen(brush):
            brush = tip_stack.plain(brush)
            selected = brush.get("_spp_asset","") if brush else ""
        tokens = [] if broad else wm.spp_brush_search.casefold().split()
        source = "ALL" if broad else wm.spp_brush_category
        result = []
        if source in {"ALL","STARTER"}:
            result = [(label,("tip",k),("ASSET","BRUSH",k),selected==k,label+" brush")
                      for k,(label,*_) in shapes.TIPS.items()
                      if all(t in (label+" "+k+" "+shapes.keywords(k)).casefold() for t in tokens)]
        if source=="PHYSICS" or (source=="ALL" and (tokens or include_physics)):
            result.extend((label,("physics",k),("PHYSICS","PICK",k),
                           bool(physics and not physics.brush and wm.spp_particles.kind==k),
                           label+" • surface particles")
                          for k,label in particle_styles.NAMES.items()
                          if all(t in (label+" "+k+" particles physics").casefold() for t in tokens))
        if source=="STARTER":
            return result
        saved, imported = [],[]
        for item in bpy.data.brushes:
            if (not item.get("spp_local_tip") or item.library or item.get("_spp_asset")
                    or item.get(tip_stack.WORKING) or tip_stack.ERASING in item or tip_stack.screen(item)):
                continue
            preset = item.get("spp_preset_id")
            if source=="PHYSICS" and "spp_particles" not in item:
                continue
            if source=="SAVED" and preset or source=="IMPORTED" and not preset:
                continue
            name = item.name.removeprefix("Painter • ")
            tip = item.get("spp_preset_tip","")
            kind = item.get("spp_preset_kind","")
            material = item.get("spp_preset_material","")
            if not all(t in f"{name} {tip} {kind} {material}".casefold() for t in tokens):
                continue
            if "spp_preset_preview" in item:
                chip = ("preset",(item.name,item.session_uid))
            else:
                tex = item.mask_texture
                chip = raw_chip(tex.image) if tex and tex.type=="IMAGE" else None
                if item.get(tip_stack.SHAPE) in shapes.TIPS:
                    chip = ("tip",item[tip_stack.SHAPE])
                elif item.get(tip_stack.CUSTOM) and not chip:
                    chip = ("tip","ROUND")
            info = name
            if "spp_lettering" in item or "spp_vector_art" in item:
                info += " • right-click for a new version"
            elif kind:
                info += " • "+kind+(" • approximated" if not item.get("spp_preset_bitmap") else "")
            active = (item.session_uid==physics.brush if physics else brush==item)
            (imported if preset else saved).append((name,chip,("ASSET","LOCAL",item.name),active,info))
        return saved[::-1]+result+imported
    result = []
    if mat:
        for image in sources(mat):
            key = str(image.session_uid)
            desc = "Project " if tab=="IMAGE" else "Stencil • "
            name = image.name
            if "spp_vector_settings" in image:
                desc = "Right-click for vector options • "
                name = name.removeprefix("Vector • ")
            if "spp_lettering" in image:
                desc = "Right-click for a new version • "
                name = name.removeprefix("Text • ")
            checked = bool(brush and tip_stack.screen(brush) and brush.get(tip_stack.IMAGE)==image)
            result.append((name,thumbs.asset_key(image),("ASSET",tab+"_FILE",key),
                           current==image if tab=="IMAGE" else checked,desc+name))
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
    if tag=="layers":
        from . import mat_ui
        return mat_ui.preview(data)
    if tag=="fill":
        from . import material_preset
        return material_preset.preview(data)
    if tag=="physics":
        from . import particle_shelf
        return particle_shelf.preview(data)
    if tag=="graphic":
        return thumbs.graphic(*data)
    if tag=="ribbon":
        from . import path_ui
        return path_ui.icon(data)
    if tag=="smart":
        from . import mask_presets
        return mask_presets.preview(data)
    if tag=="patch":
        out = shapes.patch(data,112)
        out[:,:,:3] *= out[:,:,3:]
        return out
    if tag=="preset":
        from . import preset_import
        name,uid = data
        brush = bpy.data.brushes.get((name,None))
        plane = preset_import.preview(brush) if brush and brush.session_uid==uid else None
        side = preset_import.SIDE
        alpha = (np.frombuffer(plane,np.uint8).reshape(side,side).astype("f")/255.
                 if plane else np.zeros((side,side),"f"))
    elif tag=="shape":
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


def select_brush(context,mat,tab,key,*,stencil=None,retain=True):
    erasing = deck.active(context) and tools.mode(context)=="ERASE"
    local = bpy.data.brushes.get((key,None)) if tab=="LOCAL" else None
    smear = local and local.image_brush_type=="SMEAR"
    tools.brush_mode(context,mat,"SMEAR" if smear else "PAINT")
    muted = context.scene.spp_paint.muted_brush
    tools.restore_stencil(context.scene)
    paint = context.tool_settings.image_paint
    previous = paint.brush
    screen = tab in {"STENCIL","STENCIL_FILE"}
    was_screen = tip_stack.screen(previous)
    previous_tip = tip_stack.plain(previous)
    data = context.scene.spp_paint
    if was_screen:
        tip_stack.sync(previous)
    if tab=="LOCAL":
        brush = local
        brush_assets.activate(context,brush)
        if brush.get(tip_stack.CUSTOM):
            prefs = paint.unified_paint_settings
            if unified.shared(paint,"size"):
                prefs.size = brush.size
            if unified.shared(paint,"strength"):
                prefs.strength = brush.strength
    else:
        tag = {"BRUSH":"","STENCIL":"STENCIL:","STENCIL_FILE":"FILE:"}[tab]+key
        source = (stencil or user_image(mat,key)) if tab=="STENCIL_FILE" else None
        brush = next((b for b in bpy.data.brushes if
            (b.get(tip_stack.IMAGE)==source if source else b.get("_spp_asset")==tag) and
            b.get("spp_local_tip") and b.asset_data and not b.library and tip_stack.ERASING not in b),None)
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
                name = "Stencil • "+source.name
                from . import vector_assets
                alpha = vector_assets.vector(source) and vector_assets.packed(source)[1]["read"]=="A"
                pixels = tips.channel(source,alpha=alpha)
                if float(np.max(pixels))<.002:
                    pixels = tips.channel(source,alpha=True)
            brush = brush_assets.create(context,name,pixels,screen=screen)
            brush["_spp_asset"] = tag
            if source:
                brush[tip_stack.IMAGE] = source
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
                if "spp_hardness" in brush:
                    del brush["spp_hardness"]
    if smear:
        data.eraser = False
        return
    if screen and previous_tip and not previous_tip.texture:
        tip_stack.mount(brush,previous_tip)
    elif (retain and not screen and was_screen and deck.active(context)
          and previous.get(tip_stack.KEEP,True) and tip_stack.plain(brush) and not brush.texture):
        tip_stack.mount(previous,brush)
        brush_assets.activate(context,previous)
        brush = previous
        if muted==brush:
            tools.toggle_stencil(context)
    if deck.active(context) and tip_stack.screen(brush):
        from . import stencil_view
        stencil_view.manage(brush)
    data.draw_brush = brush
    data.eraser = False
    if erasing:
        tools.brush_mode(context,mat,"ERASE")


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
    from . import particle_tool
    if tab=="LOCAL" and deck.active(context):
        brush = bpy.data.brushes.get((key,None))
        if brush and "spp_particles" in brush:
            particle_tool.begin(context,brush=brush,show=False)
            return
    particle_tool.stop(context)
    if bpy.ops.spp.shelf_asset(tab=tab,key=key)=={"FINISHED"} and tab.startswith("IMAGE"):
        if workspace.viewport(context):
            bpy.ops.spp.project("INVOKE_DEFAULT",True,mode="DECAL")
        else:
            bpy.ops.spp.uv_stamp("INVOKE_DEFAULT",True)
