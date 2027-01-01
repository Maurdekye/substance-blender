"""Route Texture Paint edits to the value Blender uses for this brush."""
import bpy


def per_brush():
    # A brush can still be absent on the first transition into Paint mode.
    return "use_unified_color" in bpy.types.Brush.bl_rna.properties


def flags(paint,brush=None):
    # New Blender versions moved the switches to each brush. Legacy flags
    # still exist on UnifiedPaintSettings there but no longer control dabs.
    b = brush if brush is not None else paint.brush
    if b and hasattr(b,"use_unified_color"):
        return b
    return paint.unified_paint_settings


def shared(paint,key,brush=None):
    key = "color" if key=="secondary_color" else key
    return getattr(flags(paint,brush),"use_unified_"+key,False)


def owner(paint,key,brush=None):
    if shared(paint,key,brush):
        return paint.unified_paint_settings
    return brush if brush is not None else paint.brush


def mask_brush(scene):
    """Temporarily share the mask ink without overwriting a brush's own ink."""
    if "_spp_previous_ink" not in scene:
        return
    b = scene.tool_settings.image_paint.brush
    saved = scene.get("_spp_private_ink")
    if saved and saved==b:
        return
    restore_brush(scene)
    if b and hasattr(b,"use_unified_color") and not b.use_unified_color and b.is_editable:
        scene["_spp_private_ink"] = b
        b.use_unified_color = True


def restore_brush(scene):
    if "_spp_private_ink" in scene:
        b = scene.get("_spp_private_ink")
        if isinstance(b,bpy.types.Brush) and b.is_editable and hasattr(b,"use_unified_color"):
            b.use_unified_color = False
        del scene["_spp_private_ink"]
