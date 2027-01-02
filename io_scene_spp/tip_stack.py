"""Combine a local brush tip with a separately movable screen stencil."""
from hashlib import sha256

import bpy

from . import unified
import numpy as np

from . import brush_assets, gestures, graph, projection

UNDER = "_spp_plain_tip"
KEEP = "_spp_hold_stencil"
ALPHA = "_spp_alpha_version"
STAMP = "_spp_source_stamp"
CUSTOM = "_spp_saved_brush"
IMAGE = "_spp_stencil_source"
SHAPE = "_spp_saved_shape"
WORKING = "_spp_working_tip"
ERASING = "_spp_erase_pair"
SCREEN = "_spp_screen_mask"


def screen(brush):
    return bool(brush and brush.get("spp_local_tip") and not brush.library and
                brush.mask_texture_slot.mask_map_mode=="STENCIL" and
                (brush.mask_texture or UNDER in brush or brush.get(SCREEN)))


def local(brush):
    return bool(brush and isinstance(brush,bpy.types.Brush) and brush.asset_data and
                not brush.library and brush.get("spp_local_tip") and brush.image_brush_type=="DRAW")


def painter(brush):
    """Return the drawing tool paired with a local eraser, if any."""
    source = brush.get(ERASING) if brush else None
    return source if local(source) else brush


def for_eraser(ctx,source):
    """Use a separate local tool so drawing tips and linked brushes stay intact."""
    if not local(source) or source.blend=="ERASE_ALPHA":
        return False
    data = ctx.scene.spp_paint
    eraser = next((b for b in bpy.data.brushes if local(b) and b.get(ERASING)==source),None)
    if not eraser:
        eraser = source.copy()
        try:
            eraser.name = "Erase • "+source.name.removeprefix("Painter • ")
            if not eraser.asset_data:
                eraser.asset_mark()
            eraser[ERASING] = source
            eraser[WORKING] = True
            eraser.blend = "ERASE_ALPHA"
        except Exception:
            bpy.data.brushes.remove(eraser)
            raise
    # Blender 5.1's alpha eraser squares tip × mask × strength in both views.
    # Precondition the two textures separately. Never change their source pixels.
    mask = data.muted_texture if data.muted_brush==source else source.mask_texture
    eraser.texture = coverage_texture(source.texture,erase=True,alpha=True)
    cached = coverage_texture(mask,erase=True,alpha=False)
    # A tiled copy has its own mapping but still shares the cached coverage.
    # Keep it across tool switches instead of relinking and cloning every time.
    if (not cached or not eraser.mask_texture or eraser.mask_texture.type!="IMAGE" or
            eraser.mask_texture.image!=cached.image):
        eraser.mask_texture = cached
    if UNDER in source:
        eraser[UNDER] = source[UNDER]
    elif UNDER in eraser:
        del eraser[UNDER]
    if screen(source):
        if data.muted_brush==source:
            source.mask_texture = mask
        pose(source,eraser)
    settings(source,eraser)
    paint = ctx.tool_settings.image_paint
    flow = unified.owner(paint,"strength",source).strength
    brush_assets.activate(ctx,eraser)
    gestures.set_flow(paint,flow)
    if data.muted_brush==source:
        source.mask_texture = data.muted_texture
        data.muted_texture = eraser.mask_texture
        eraser.mask_texture = None
        data.muted_brush = eraser
    data.draw_brush = source
    return True


def pose(src,dst):
    from . import stencil_view
    dst.mask_stencil_pos = src.mask_stencil_pos
    dst.mask_texture_slot.angle = src.mask_texture_slot.angle
    dst.use_secondary_overlay = src.use_secondary_overlay
    stencil_view.copy_guide(src,dst)
    dst[KEEP] = src.get(KEEP,True)


def finish_erase(ctx,brush):
    original = painter(brush)
    if original==brush:
        return
    data = ctx.scene.spp_paint
    data.draw_brush = original
    paint = ctx.tool_settings.image_paint
    unified.owner(paint,"strength",original).strength = gestures.flow(paint)
    if screen(brush):
        if data.muted_brush==brush:
            brush.mask_texture = data.muted_texture
        pose(brush,original)
        if data.muted_brush==brush:
            data.muted_texture = original.mask_texture
            original.mask_texture = None
            data.muted_brush = original


def plain(brush):
    brush = painter(brush)
    base = brush.get(UNDER) if screen(brush) else brush
    return base if local(base) and not screen(base) else None


def tag(brush):
    base = plain(brush)
    return (base.get("_spp_asset") or base.get(SHAPE,"")) if base else ""


def active(ctx):
    b = ctx.tool_settings.image_paint.brush
    return b if ctx.mode=="PAINT_TEXTURE" and screen(b) else None


def coverage_texture(mask,*,erase=False,alpha=True):
    """Move coverage into the alpha of a white RGB texture. Brush color stays intact."""
    if not mask:
        return None
    image = mask.image if mask.type=="IMAGE" else None
    if not image or min(image.size)<=0 or max(image.size)>2048:
        raise ValueError("Use an image tip up to 2048 px with a screen stencil")
    key = ("_spp_erase_alpha" if alpha else "_spp_erase_mask") if erase else ALPHA
    packed = image.packed_file
    stamp = ""
    if not image.is_dirty and packed:
        stamp = sha256(packed.data).hexdigest()
        previous = mask.get(key)
        if (isinstance(previous,bpy.types.ImageTexture) and previous.image and
                previous.get(STAMP)==stamp):
            return previous
    px = projection.rgba(image)
    rgba = np.ones_like(px)
    plane = np.clip(px[:,:,3 if erase and alpha else 0],0.,1.)
    if erase:
        plane = np.sqrt(plane)
    if alpha:
        rgba[:,:,3] = plane
    else:
        rgba[:,:,:3] = plane[:,:,None]
    name = ("Eraser • " if erase else "Brush • ")+image.name.removeprefix("Painter • ")
    tip = graph.packed(name,rgba,alpha=alpha)
    try:
        tex = bpy.data.textures.new(name,type="IMAGE")
        tex.image = tip
        tex.extension = "CLIP"
        tex.use_alpha = alpha
        if stamp and mask.is_editable:
            tex[STAMP] = stamp
            mask[key] = tex
        return tex
    except Exception:
        if not tip.users:
            bpy.data.images.remove(tip)
        raise


def settings(src,dst):
    """Copy the drawing properties only. Keep both stencil and color independent."""
    for name in ("size","strength","spacing","use_pressure_size","use_pressure_strength",
                 "use_pressure_spacing","use_pressure_jitter","jitter","jitter_unit","jitter_absolute",
                 "stroke_method","use_smooth_stroke","smooth_stroke_radius","smooth_stroke_factor",
                 "use_space_attenuation","use_accumulate"):
        setattr(dst,name,getattr(src,name))
    if hasattr(src,"use_unified_size"):
        for key in ("size","color","strength"):
            setattr(dst,"use_unified_"+key,getattr(src,"use_unified_"+key))
    if src.curve_distance_falloff_preset=="CUSTOM":
        gestures.set_curve(dst,*gestures.curve_state(src))
    else:
        dst.curve_distance_falloff_preset = src.curve_distance_falloff_preset
    if "spp_hardness" in src:
        dst["spp_hardness"] = src["spp_hardness"]
    elif "spp_hardness" in dst:
        del dst["spp_hardness"]
    a,b = gestures.angle_slot(src),gestures.angle_slot(dst)
    for k in ("angle","use_rake","use_random","random_angle"):
        setattr(b,k,getattr(a,k))


def mount(stencil,base):
    if not screen(stencil) or not plain(base) or stencil==base:
        raise ValueError("Choose a local paint brush and a screen stencil")
    base = plain(base)
    if base.texture:
        raise ValueError("Choose a grayscale tip from Brushes before adding a stencil")
    stencil.texture = coverage_texture(base.mask_texture)
    stencil.texture_slot.map_mode = "VIEW_PLANE"
    stencil.use_primary_overlay = False
    settings(base,stencil)
    stencil[UNDER] = base
    stencil.blend = "MIX"


def unmount(ctx):
    from . import palette, tools
    stencil = active(ctx)
    if not stencil:
        return
    erase = ctx.scene.spp_paint.eraser
    if painter(stencil)!=stencil:
        tools.brush_mode(ctx,ctx.active_object.active_material,"PAINT")
        stencil = active(ctx)
    tools.restore_stencil(ctx.scene)
    base = plain(stencil)
    if base:
        brush_assets.activate(ctx,base)
        ctx.scene.spp_paint.draw_brush = base
    else:
        palette.select_brush(ctx,ctx.active_object.active_material,"BRUSH","ROUND",retain=False)
    if erase:
        tools.brush_mode(ctx,ctx.active_object.active_material,"ERASE")


def sync(brush):
    """Persist a direct drawing control edit for the current tip across stencil changes."""
    if painter(brush)==brush and screen(brush) and (base:=plain(brush)):
        settings(brush,base)


def reset_tags(brush):
    from . import stencil_view
    for key in ("_spp_asset",UNDER,KEEP,CUSTOM,IMAGE,SHAPE,WORKING,ERASING,SCREEN,
                "spp_preset_id","spp_preset_kind","spp_preset_config","spp_preset_tip",
                "spp_preset_bitmap","spp_preset_material","spp_preset_preview","spp_lettering","spp_vector_art",
                stencil_view.GUIDE,stencil_view.REPEAT):
        if key in brush:
            del brush[key]


def save(ctx,name):
    source = ctx.tool_settings.image_paint.brush
    if not source or source.image_brush_type!="DRAW" or (source.blend=="ERASE_ALPHA" and ERASING not in source):
        raise ValueError("Choose a drawing brush to save")
    drawing = source
    source = painter(source)
    if screen(source):
        sync(source)
        source = plain(source)
        if not source:
            raise ValueError("Pick a tip on the Brushes shelf first")
    name = name.strip().replace("/","-").replace(chr(92),"-")
    if not name:
        raise ValueError("Name this brush first")
    b = source.copy()
    try:
        reset_tags(b)
        for key in ("spp_preset_preview","spp_lettering"):
            if key in source:
                b[key] = source[key]
        if drawing.blend=="ERASE_ALPHA":
            settings(drawing,b)
        b.name = "Painter • "+name[:48]
        b["spp_local_tip"] = True
        b[CUSTOM] = True
        if tag(source):
            b[SHAPE] = tag(source)
        if not b.asset_data:
            b.asset_mark()
        prefs = ctx.tool_settings.image_paint.unified_paint_settings
        if unified.shared(ctx.tool_settings.image_paint,'size'):
            b.size = prefs.size
        if unified.shared(ctx.tool_settings.image_paint,"strength") or drawing.blend=="ERASE_ALPHA":
            b.strength = gestures.flow(ctx.tool_settings.image_paint)
        b.use_fake_user = True
        return b
    except Exception:
        bpy.data.brushes.remove(b)
        raise
