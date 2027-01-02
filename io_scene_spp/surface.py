"""Editable local surface recipes for fill layers and material brushes."""
import math
import json
import bpy
from bpy.props import EnumProperty, StringProperty

from . import graph, finishes, projection

KINDS = [(k, v.label, "Add " + v.label + " as an editable material") for k, v in finishes.FINISHES.items()]
MODES = [("FILL", "Fill", "Fill the texture set with a new material layer"),
         ("PAINT", "Brush", "Paint a new material through an empty shared footprint"),
         ("REPLACE", "Replace", "Change constants and detail on this fill. Preserve its mask and paint images")]
FIELDS = {"color": 1, "rough": 128, "height": 2, "ao": 8388608, "normal": 4194304}
TILE_SIZE = 512


def record(row, action, source, name, values):
    """Retain small numeric parameters only. Content names never resolve files."""
    kind = finishes.SOURCE.get(name)
    if not kind or action.get("projection", 0) != 0:
        return
    flags = int(source.get("channelTypes", 0)) & int(action.get("channelTypes", 0))
    if not flags:
        return
    spec = finishes.FINISHES[kind]
    uv = action.get("uvTransformation") or {}

    def number(field, default):
        v = values.get(field)
        return float(v) if isinstance(v, (float, int)) and math.isfinite(v) else default

    def value(suffix, default):
        for prefix in ("fabric", "leather", "rubber_raw", "plastic", "warp", "metal"):
            k = prefix + "_" + suffix
            if k in values:
                return number(k, default)
        return default

    accent = finishes.linear(spec.accent)
    for key in ("weft_color", "hand_tipped_color", "insert_color_01"):
        rgb = values.get(key)
        if isinstance(rgb, (list, tuple)) and len(rgb) >= 3 and all(math.isfinite(c) for c in rgb[:3]):
            accent = finishes.linear(rgb)
            break
    if kind not in {"WOOL", "HIDE", "FLECK"} and "color" in row:
        # Self-colored fibers should not tint a black or white source.
        accent = tuple(row["color"])[:3]
    for key, bit in FIELDS.items():
        channel = {"ao": "ambientocclusion", "color": "basecolor", "rough": "roughness"}.get(key, key)
        if not number("channel_" + channel, 1):
            flags &= ~bit
    info = dict(kind=kind, flags=flags, accent=accent, scale=uv.get("scaleFactors", (1., 1.)),
                offset=uv.get("translation", (0., 0.)), rotation=uv.get("rotation", 0.),
                amplitude=number("height_range", spec.range),
                center=2 * number("height_position", .5) - 1,
                variation=value("color_variation", spec.variation),
                spread=value("roughness_variation", spec.spread),
                normal=number("normal_intensity", .5),
                ao=number("ambientocclusion_intensity", .5))
    # A graph's color slider adjusts the palette. Map it to the local
    # texture's modulation range, rather than taking it as an RGB gain.
    info["variation"] = min(spec.variation, info["variation"] * spec.variation)
    if kind == "HIDE":
        info["accent_mix"] = number("hand_tipped_intensity", .2)
    if kind == "RUBBER":
        info["amplitude"] *= number("grain_intensity", .3)
    if kind in {"POLISH","METAL"}:
        info["variation"] = number("metal_color_variation",1.)*spec.variation
        info["amplitude"] *= .12*number("scratches_depth",1.)
        info["spread"] *= number("scratches_intensity",1.)
    row["surface_recipe"] = json.dumps(info, separators=(",", ":"))


def image(kind, normal=False):
    tag = "surface-2-" + kind + ("-normal" if normal else "-values")
    for im in bpy.data.images:
        if (im.get("spp_surface") == tag and not im.library and im.packed_file and
                not im.is_dirty and tuple(im.size) == (TILE_SIZE, TILE_SIZE) and
                im.colorspace_settings.name == "Non-Color"):
            return im
    tile = finishes.texture(kind, TILE_SIZE)
    if normal:
        tile = finishes.normals(tile)
    title = finishes.FINISHES[kind].label + (" • Normals" if normal else " • Material")
    im = graph.packed(title, tile)
    im["spp_surface"] = tag
    return im


def set_finish(layer, kind, info=None, tiles=None):
    spec = finishes.FINISHES[kind]
    imported = info is not None
    params = info or {}
    layer.finish = kind
    layer.finish_detail = True
    layer.finish_tile, layer.finish_normal = tiles or (image(kind), image(kind, True))
    layer.finish_tint = params.get("accent", finishes.linear(spec.accent))
    if kind in finishes.PRINTS:
        layer.print_a,layer.print_b = params.get("dyes") or list(map(finishes.linear,finishes.PRINTS[kind]))
    layer.finish_scale = params.get("scale", (1., 1.))
    layer.finish_density = spec.scale
    layer.finish_offset = params.get("offset", (0., 0.))
    layer.finish_rotation = params.get("rotation", 0.)
    layer.finish_amplitude = params.get("amplitude", spec.range)
    layer.finish_variation = params.get("variation", spec.variation)
    layer.finish_spread = params.get("spread", spec.spread)
    layer.finish_normal_mix = params.get("normal", .62)
    layer.finish_ao = params.get("ao", .28)
    layer.finish_mix = params.get("accent_mix", spec.accent_mix)
    if imported:
        flags = info["flags"]
        if flags & 2 and not layer.use_height:
            layer.height = info.get("center", 0.)
            layer.use_height = True
        if flags & FIELDS["normal"] and not layer.use_normal:
            layer.use_normal = True
            layer.blend_normal = "RNM"
        if flags & FIELDS["ao"]:
            layer.use_ao = True
        layer.finish_flags = flags & sum(FIELDS.values())
    else:
        layer.finish_flags = sum(FIELDS.values())
        layer.color = finishes.linear(spec.color)
        layer.rough = spec.rough
        layer.metal = spec.metallic
        layer.height = 0.
        layer.ao = 1.
        layer.use_color = layer.use_rough = layer.use_height = True
        layer.use_metal = True
        layer.use_ao = True
        layer.blend_height = "ADD"
        if not layer.use_normal:
            layer.blend_normal = "RNM"


def from_source(layer, row, notes):
    if "surface_recipe" not in row:
        return
    info = json.loads(row["surface_recipe"])
    if info["kind"] in finishes.FINISHES:
        set_finish(layer, info["kind"], info)
        notes.append("Approximate " + finishes.FINISHES[layer.finish].label + " material")


def generated(layer, key):
    if not (layer.finish_tile and layer.finish_detail and layer.finish in finishes.FINISHES
            and FIELDS.get(key, 0) & layer.finish_flags and getattr(layer, "use_" + key)):
        return False
    if key == "normal" and not layer.finish_normal:
        return False
    return not (layer.paint if key == "color" else getattr(layer, "map_" + key))


def shader(layer, p, x, add, link):
    """Return nodes with a first output for each generated channel before layer blending."""
    keys = [key for key in FIELDS if generated(layer, key)]
    if not keys or layer.folder:
        return {}
    slots = {}

    def node(kind, label, dx, y):
        return add(kind, p + "finish " + label, x + dx, -4600 + y, label)

    coord = node("TexCoord", "UV", -1680, 0)
    pivot = node("VectorMath", "pivot", -1470, 0)
    pivot.operation = "SUBTRACT"
    link(coord.outputs["UV"], pivot.inputs[0])
    rotate = node("VectorRotate", "angle", -1260, 0)
    rotate.rotation_type = "Z_AXIS"
    link(pivot.outputs[0], rotate.inputs[0])
    scale = node("VectorMath", "repeat", -1060, 0)
    scale.operation = "MULTIPLY_ADD"
    scale.inputs[2].default_value = (.5, .5, 0.)
    link(rotate.outputs[0], scale.inputs[0])
    tile = node("TexImage", "values", -850, 0)
    tile.image = layer.finish_tile
    link(scale.outputs[0], tile.inputs["Vector"])
    rgb = node("SeparateColor", "bands", -560, 0)
    link(tile.outputs["Color"], rgb.inputs["Color"])

    def transform(name, band, y, clamp):
        n = node("Math", name, -315, y)
        n.operation = "MULTIPLY_ADD"
        n.use_clamp = clamp
        link(rgb.outputs[band], n.inputs[0])
        return n

    if "color" in keys:
        threads = transform("accent", 2, 670, True)
        base = node("MixRGB", "colors", -90, 655)
        if layer.finish in finishes.PRINTS:
            ramp = node("ValToRGB","dyes",-340,910)
            ramp.color_ramp.interpolation = "LINEAR"
            for idx in (1,2):
                ramp.color_ramp.elements.new(idx/3.)
            link(rgb.outputs[2],ramp.inputs[0])
            link(ramp.outputs[0],base.inputs[2])
        else:
            link(threads.outputs[0], base.inputs[0])
        contrast = transform("variation", 0, 420, False)
        tint = node("MixRGB", "color", 145, 620)
        tint.blend_type = "MULTIPLY"
        tint.inputs[0].default_value = 1
        link(base.outputs[0], tint.inputs[1])
        link(contrast.outputs[0], tint.inputs[2])
        slots["color"] = tint
    if "height" in keys:
        slots["height"] = transform("height", 0, 170, False)
    if "rough" in keys:
        slots["rough"] = transform("rough", 1, -80, True)
    if "ao" in keys:
        slots["ao"] = transform("ao", 0, -330, True)
    if "normal" in keys:
        normal = node("TexImage", "directions", -850, -630)
        normal.image = layer.finish_normal
        link(scale.outputs[0], normal.inputs[0])
        rot = node("VectorRotate", "align", -560, -640)
        rot.rotation_type = "Z_AXIS"
        rot.inputs["Center"].default_value = (.5, .5, 0.)
        link(normal.outputs[0], rot.inputs[0])
        strength = node("MixRGB", "normal", -300, -620)
        link(rot.outputs[0], strength.inputs[2])
        slots["normal"] = strength
    return slots


def update(nodes, p, layer):
    p += "finish "
    if p+"pivot" not in nodes:
        return
    u, v = layer.finish_offset
    a, b = layer.finish_scale
    nodes[p+"pivot"].inputs[1].default_value = (.5 + u, .5 + v, 0.)
    nodes[p+"angle"].inputs["Angle"].default_value = -layer.finish_rotation
    d = layer.finish_density
    nodes[p+"repeat"].inputs[1].default_value = (a * d, b * d, 1.)

    def adjust(key, gain, offset):
        n = nodes.get(p+key)
        if n:
            n.inputs[1].default_value = gain
            n.inputs[2].default_value = offset

    adjust("height", 2 * layer.finish_amplitude, layer.height - layer.finish_amplitude)
    adjust("rough", layer.finish_spread, layer.rough - layer.finish_spread * .5)
    adjust("ao", layer.finish_ao, layer.ao - layer.finish_ao)
    if p+"colors" in nodes:
        colors = nodes[p+"colors"]
        colors.inputs[1].default_value = graph.as_rgba(layer.color)
        if p+"dyes" in nodes:
            ink = (layer.color,layer.print_a,layer.print_b,layer.finish_tint)
            for stop,value in zip(nodes[p+"dyes"].color_ramp.elements,ink):
                stop.color = graph.as_rgba(value)
            colors.inputs[0].default_value = layer.finish_mix
        else:
            colors.inputs[2].default_value = graph.as_rgba(layer.finish_tint)
        adjust("accent", layer.finish_mix, 0.)
        adjust("variation", 2 * layer.finish_variation, 1 - layer.finish_variation)
    if p+"normal" in nodes:
        nodes[p+"align"].inputs["Angle"].default_value = layer.finish_rotation
        n = nodes[p+"normal"]
        n.inputs[0].default_value = layer.finish_normal_mix
        n.inputs[1].default_value = graph.as_rgba(layer.normal)


def prefilter(mat, size, temporary):
    """Filter small high-frequency repeats before the single-sample CPU bake.

    Only the temporary export material is changed. Average in linear space,
    with an independent reduction per axis and per shared source tile.
    """
    import numpy as np
    cache = {}

    def step(width, repeats):
        width_px = width * repeats / max(1., size)
        return 1 << max(0, min(7, round(math.log2(max(1., width_px)))))

    for layer in mat.spp_layers:
        if not layer.finish_tile or not layer.finish_detail:
            continue
        u, v = layer.finish_scale
        d = layer.finish_density
        for prop in ("finish_tile", "finish_normal"):
            if prop == "finish_normal" and not generated(layer, "normal"):
                continue
            src = getattr(layer, prop)
            if not src or tuple(src.size) != (TILE_SIZE, TILE_SIZE):
                continue
            dx = step(TILE_SIZE, u * d)
            dy = step(TILE_SIZE, v * d)
            if dx == dy == 1:
                continue
            key = (src.as_pointer(), dx, dy)
            if key not in cache:
                w, h = TILE_SIZE // dx, TILE_SIZE // dy
                a = projection.rgba(src).reshape(h, dy, w, dx, 4).mean((1, 3), dtype=np.float32)
                im = bpy.data.images.new("SPP filtered tile", width=w, height=h, float_buffer=True)
                temporary.append(im)
                im.colorspace_settings.name = "Non-Color"
                im.pixels.foreach_set(np.ascontiguousarray(a).ravel())
                im.update()
                cache[key] = im
            setattr(layer, prop, cache[key])


def freeze(context, mat, key):
    """Bake only the underlying value, before HSV, masks, opacity and other layers."""
    from .exporter import baker
    import numpy as np
    layer = graph.selected(mat)
    size = int(mat.spp_size)
    with baker(context, mat, size) as read:
        raw = read(key, surface=mat.spp_index)
    px = np.ones((size, size, 4), np.float32)
    px[:, :, :3] = raw[:, :, None] if raw.ndim == 2 else raw
    return graph.packed(layer.name+" • "+key, px, color=key == "color", alpha=key == "color",
                        floating=key in {"height", "normal"})


def apply_finish(key,mode):
    if key.startswith("smart:"):
        return bpy.ops.spp.smart_material("EXEC_DEFAULT",True,asset=key,mode=mode)
    if key.startswith("fill:"):
        return bpy.ops.spp.finish("EXEC_DEFAULT",True,asset=key,mode=mode)
    return bpy.ops.spp.finish("EXEC_DEFAULT",True,kind=key,mode=mode)


class SPP_OT_finish(bpy.types.Operator):
    bl_idname = "spp.finish"
    bl_label = "Apply Surface Material"
    bl_description = "Use a locally generated tile. Painted images override their generated channels"
    bl_options = {"UNDO"}
    kind: EnumProperty(items=KINDS, options={"SKIP_SAVE"})
    asset: StringProperty(options={"SKIP_SAVE","HIDDEN"})
    mode: EnumProperty(items=MODES+[("MASKED","Masked fill","Add a fill and paint its black mask")],
                       options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        from .studio import material
        return bool(material(context) and context.mode in {"OBJECT", "PAINT_TEXTURE"})

    @classmethod
    def description(cls, context, props):
        verb = {"PAINT": "Paint", "FILL": "Add", "MASKED": "Mask", "REPLACE": "Apply to the selected layer"}
        label = "Imported material" if props.asset else finishes.FINISHES[props.kind].label
        return (verb[props.mode] + " • " + label +
                ". The material remains editable in Layer properties")

    def execute(self, context):
        from . import ui, studio, targets
        mat = studio.material(context)
        layer = graph.selected(mat)
        if self.mode == "REPLACE" and (not layer or layer.folder or layer.paint):
            self.report({"WARNING"}, "Select a fill or material brush layer without a paint image")
            return {"CANCELLED"}
        if self.mode in {"PAINT","MASKED"}:
            obj = context.active_object
            if not obj.data.uv_layers.active or (len(obj.material_slots) > 1 and obj.data.users > 1):
                self.report({"WARNING"}, "Material painting needs a UV map and editable face selection")
                return {"CANCELLED"}
        try:
            from . import material_preset
            config = None
            kind = self.kind
            if self.asset:
                preset = material_preset.lookup(self.asset)
                config = material_preset.recipe(preset)
                label = preset.name.removeprefix("Painter • ")
                kind = (config["detail"] or {}).get("kind")
            else:
                label = finishes.FINISHES[kind].label
            tiles = (image(kind),image(kind,True)) if kind else None
            mask = (graph.make_image(label+" • Mask",int(mat.spp_size),0)
                    if self.mode=="MASKED" else None)
            ui.end_paint(context)
            if self.mode != "REPLACE":
                layer = studio.insert(mat, label, "MATERIAL" if self.mode == "PAINT" else "FILL", build=False)
            mat.spp_ready = False
            try:
                if config:
                    material_preset.configure(layer,config,tiles)
                else:
                    set_finish(layer, self.kind, tiles=tiles)
                if mask:
                    layer.mask = mask
            finally:
                mat.spp_ready = True
            graph.build(mat)
            studio.focus(context, "MASK" if mask else "LAYER")
            if mask:
                targets.select(context, mat, mat.spp_index, "MASK", paint=True)
            elif self.mode == "PAINT":
                targets.select(context, mat, mat.spp_index, "STROKES", paint=True)
            else:
                targets.select(context, mat, mat.spp_index, "CONTENT")
            return {"FINISHED"}
        except (ValueError, RuntimeError, MemoryError) as exc:
            self.report({"ERROR"}, str(exc)[:180] or "Could not create the material")
            return {"CANCELLED"}


def shelf(layout, context):
    from . import thumbs
    wm = context.window_manager
    box = layout.column(align=True)
    box.row(align=True).prop(wm, "spp_finish_mode", expand=True)
    box.prop(wm, "spp_finish_search", text="", icon="VIEWZOOM")
    search = wm.spp_finish_search.strip().lower()
    if not search:
        box.row(align=True).prop(wm, "spp_finish_category", expand=True)
    matches = [(k, v) for k, v in finishes.FINISHES.items()
               if (search in (k + " " + v.category + " " + v.label).lower() if search else
                   wm.spp_finish_category in {"ALL", v.category})]
    from . import material_preset, mat_ui
    smart = mat_ui.entries(search,wm.spp_finish_category,wm.spp_finish_mode,None)
    local = smart+material_preset.entries(search,wm.spp_finish_category,"Apply")
    box.operator("import_scene.painter_brushes",text="Import .spsm or .sppr",icon="FILE_FOLDER")
    if smart:
        box.prop(wm,"spp_material_full")
        box.label(text="Ctrl to paint a folder mask",icon="FILE_FOLDER")
    if not matches and not local:
        box.label(text="No matching materials", icon="INFO")
        return
    grid = layout.grid_flow(row_major=True, columns=3, even_columns=True, even_rows=True, align=False)
    for kind,label in ([(entry[1][1],entry[0]) for entry in local]+
                       [(k,v.label) for k,v in matches]):
        cell = grid.column(align=True)
        icon = thumbs.material_chip(kind)
        if icon:
            swatch = cell.row()
            swatch.alignment = "CENTER"
            swatch.template_icon(icon_value=icon, scale=3.25)
        if kind.startswith("smart:"):
            op = cell.operator("spp.smart_material",text=label,icon="FILE_FOLDER")
            op.asset,op.mode = kind,wm.spp_finish_mode
            continue
        op = cell.operator("spp.finish",text=label)
        op.mode = wm.spp_finish_mode
        if kind.startswith("fill:"):
            op.asset = kind
        else:
            op.kind = kind


def controls(layout, layer):
    if not layer.finish_tile or layer.finish not in finishes.FINISHES:
        return
    col = layout.column(align=True)
    col.prop(layer, "finish_detail", text=finishes.FINISHES[layer.finish].label,
             icon="MATERIAL", toggle=True)
    if not layer.finish_detail:
        return
    row = col.row(align=True)
    for i, axis in enumerate("UV"):
        row.prop(layer, "finish_scale", index=i, text="Tiles " + axis)
    col.prop(layer, "finish_density", slider=True)
    col.prop(layer, "finish_rotation")
    row = col.row(align=True)
    for i, axis in enumerate("UV"):
        row.prop(layer, "finish_offset", index=i, text="Offset " + axis)
    if generated(layer, "color"):
        row = col.row(align=True)
        if layer.finish in finishes.PRINTS:
            for key in ("color","print_a","print_b"):
                row.prop(layer,key,text="")
        row.prop(layer, "finish_tint", text="")
        row.prop(layer, "finish_mix", slider=True)
        col.prop(layer, "finish_variation", slider=True)
    for key, prop in (("height", "finish_amplitude"), ("rough", "finish_spread"),
                      ("normal", "finish_normal_mix"), ("ao", "finish_ao")):
        if generated(layer, key):
            col.prop(layer, prop, slider=True)
    if any(layer.paint if k == "color" else getattr(layer, "map_" + k)
           for k, bit in FIELDS.items() if bit & layer.finish_flags and getattr(layer, "use_" + k)):
        col.label(text="Paint overrides tile on that channel", icon="INFO")


class SPP_PT_materials(bpy.types.Panel):
    bl_label = "Surface Materials"
    bl_idname = "SPP_PT_materials"
    bl_parent_id = "SPP_PT_layers"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Painter"
    bl_options = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context):
        return SPP_OT_finish.poll(context)

    def draw(self, context):
        shelf(self.layout, context)
