"""Keep the active canvas aligned to the selected layer and mask."""
from contextlib import contextmanager

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, PointerProperty, StringProperty

from . import graph, paint_history, workspace, thumbs

TARGETS = [("CONTENT", "Layer", "Edit the layer's active channel"),
           ("MASK", "Mask", "Edit the base mask"),
           ("EFFECT", "Mask paint", "Edit an individual paint step in the mask"),
           ("STROKES", "Strokes", "Paint shared material coverage"),
           ("CHANNEL", "Channel strokes", "Paint a single channel’s coverage")]

_changing = set()


class SPP_PaintSession(bpy.types.PropertyGroup):
    owner: PointerProperty(type=bpy.types.Object)
    material: PointerProperty(type=bpy.types.Material)
    previous: PointerProperty(type=bpy.types.Image)
    previous_mode: StringProperty()
    slot: IntProperty(min=0)
    quick: BoolProperty()
    eraser: BoolProperty()
    draw_brush: PointerProperty(type=bpy.types.Brush)
    muted_brush: PointerProperty(type=bpy.types.Brush)
    muted_texture: PointerProperty(type=bpy.types.Texture)
    hide_excluded: BoolProperty(name="Hide excluded parts",description="Paint through parts excluded by this layer or its parent folders")


@contextmanager
def changing(mat):
    key = mat.as_pointer()
    nested = key in _changing
    _changing.add(key)
    try:
        yield
    finally:
        if not nested:
            _changing.discard(key)


def belongs(layer, image):
    if not layer or not image:
        return False
    if image in (layer.paint, layer.mask, layer.coverage):
        return True
    return (any(image == item.image for item in layer.masks) or
            any(image in (getattr(layer, "map_" + key), getattr(layer, "cover_" + key))
                for key, *_ in graph.CHANNEL_INFO[1:]))


def current(mat):
    """Return image, graph node suffix, grayscale. Missing targets never use the previous image."""
    layer = graph.selected(mat)
    if not layer:
        return None, "", False
    target = mat.spp_target
    if target == "EFFECT":
        j = layer.mask_index
        if j < len(layer.masks):
            step = layer.masks[j]
            if not (step.live or step.solid or step.anchor or step.id_image):
                return step.image, f"item {j} image", True
        return None, "", True
    if target == "MASK":
        return layer.mask, "mask", True
    if target == "STROKES":
        return layer.coverage, "coverage", True
    key = mat.spp_layer_channel
    if layer.folder or not getattr(layer, "use_" + key):
        return None, "", False
    if target == "CHANNEL" and key != "color":
        return getattr(layer, "cover_" + key), "cover " + key, True
    if key == "color":
        return layer.paint, "paint", False
    return getattr(layer, "map_" + key), "map " + key, False


def session(context, mat):
    scene = getattr(context, "scene", None)
    state = getattr(scene, "spp_paint", None)
    if state and state.owner and state.owner == context.active_object and state.material == mat:
        ob = state.owner
        return ob.active_material == mat and ob.active_material_index == state.slot
    return False


def visibility(context,mat,toggle=False):
    if not session(context,mat):
        return
    from . import geometry_masks
    state = context.scene.spp_paint
    enabled = state.hide_excluded != toggle
    try:
        geometry_masks.restrict_faces(state.owner,mat,enabled)
    except (ValueError,RuntimeError,KeyError,IndexError):
        geometry_masks.restore_faces(state.owner.data)
        state.hide_excluded = False
        if toggle:
            raise
    else:
        state.hide_excluded = enabled


def connect(context, mat, strict=False):
    from . import quick
    if context.scene.spp_paint.quick:
        quick.stop_edit(context)
    if context.scene.spp_paint.hide_excluded:
        visibility(context,mat)
    settings = context.tool_settings.image_paint
    image, suffix, gray = current(mat)
    nodes = mat.node_tree.nodes
    node = nodes.get(f"SPP {mat.spp_index} " + suffix) if suffix else None
    if not image or not node or node.type != "TEX_IMAGE" or node.image != image:
        if strict:
            raise ValueError("Choose a paintable layer, channel or mask")
        if session(context, mat) and settings.mode == "IMAGE":
            settings.canvas = None
            paint_history.restore_colors(context.scene)
        return False
    if settings.canvas != image and session(context, mat) and settings.canvas != context.scene.spp_paint.previous:
        thumbs.refresh(settings.canvas)
    if settings.canvas != image or strict:
        from .tools import end_eraser
        end_eraser(context)
        paint_history.restore_colors(context.scene)
        if gray:
            # Start on white for a black mask, black for a new white mask.
            paint_history.stroke_color(context.scene, not image.get("spp_white_mask", False))
    if nodes.active != node:
        for other in nodes:
            if other.select:
                other.select = False
        nodes.active = node
    node.select = True
    settings.mode = "IMAGE"
    settings.canvas = image
    if mat.spp_quick_mask and not context.scene.spp_clip.active:
        quick.limit(context, mat)
    return True


def index_changed(mat, context):
    if not mat.spp_ready or mat.as_pointer() in _changing:
        return
    layer = graph.selected(mat)
    if not layer or not layer.mask:
        mat.spp_preview = False
    if not layer or (mat.spp_target in {"MASK", "EFFECT"} and not layer.mask) or (
            mat.spp_target == "STROKES" and not layer.coverage) or mat.spp_target == "CHANNEL":
        mat.spp_target = "CONTENT"
    elif mat.spp_target=="EFFECT" and layer.mask_index>=len(layer.masks):
        mat.spp_target = "MASK"
    graph.mask_preview(mat, context)
    changed(mat, context)


def step_changed(layer, context):
    mat = layer.id_data
    if mat.spp_ready and mat.spp_target == "EFFECT" and layer == graph.selected(mat):
        changed(mat, context)


def changed(mat, context):
    if not mat.spp_ready or mat.as_pointer() in _changing or not context:
        return
    key = mat.spp_layer_channel
    layer = graph.selected(mat)
    if mat.spp_target == "CHANNEL" and not (layer and key != "color" and getattr(layer, "cover_" + key)):
        with changing(mat):
            mat.spp_target = "CONTENT"
    if mat.spp_display_channel == "STROKES":
        graph.mask_preview(mat, context)
    if context.mode == "PAINT_TEXTURE" and session(context, mat):
        connect(context, mat)
    workspace.sync(context)


def select(context, mat, index, part, paint=False, preview=False, item=-1, keep_preview=False):
    """Thumbnail and keyboard paths share the same selection and paint safeguards."""
    from .ui import start_paint, end_paint
    if not 0 <= index < len(mat.spp_layers):
        raise ValueError("Choose a layer")
    layer = mat.spp_layers[index]
    if part in {"MASK", "EFFECT"} and not layer.mask:
        raise ValueError("This layer has no mask")
    was_preview = mat.spp_preview and mat.spp_index == index
    with changing(mat):
        mat.spp_index = index
        if item >= 0:
            if item >= len(layer.masks):
                raise ValueError("Choose a mask effect")
            layer.mask_index = item
        if part == "CONTENT" and layer.coverage and (
                layer.folder or not layer.paint and mat.spp_layer_channel == "color"):
            part = "STROKES"
        key = mat.spp_layer_channel
        if (part == "CONTENT" and key != "color" and getattr(layer, "use_" + key)
                and not getattr(layer, "map_" + key) and getattr(layer, "cover_" + key)):
            part = "CHANNEL"
        mat.spp_target = part
        mat.spp_preview = was_preview if keep_preview else preview and not was_preview
    graph.mask_preview(mat, context)
    image = current(mat)[0]
    if context.mode == "PAINT_TEXTURE" and session(context, mat) and not image:
        end_paint(context)
    elif image and paint:
        channel = ("coverage" if part == "STROKES" else
                   "cover_" + mat.spp_layer_channel if part == "CHANNEL" else
                   mat.spp_layer_channel if part == "CONTENT" else "color")
        start_paint(context, mat, part in {"MASK", "EFFECT"},
                    item=layer.mask_index if part == "EFFECT" else None, channel=channel)
    else:
        changed(mat, context)
    workspace.sync(context)


def begin(context, mat):
    state = context.scene.spp_paint
    if state.owner:
        return
    settings = context.tool_settings.image_paint
    state.owner = context.active_object
    state.material = mat
    state.slot = state.owner.active_material_index
    state.previous = settings.canvas
    state.previous_mode = settings.mode


def finish(scene):
    data = scene.spp_paint
    settings = scene.tool_settings.image_paint
    if data.previous_mode:
        if settings.canvas != data.previous:
            thumbs.refresh(settings.canvas)
        settings.canvas = data.previous
        settings.mode = data.previous_mode
    data.material = None
    data.owner = None
    data.previous = None
    data.previous_mode = ""
    data.draw_brush = None
    data.eraser = False
    data.quick = False
    data.hide_excluded = False


@bpy.app.handlers.persistent
def restore_session(*_):
    """After a mode-changing undo Blender can restore the brush without a canvas."""
    from . import deck, gestures
    context = bpy.context
    gestures.clear()
    scene = getattr(context,"scene",None)
    state = getattr(scene,"spp_paint",None)
    if not state or not state.owner or not state.material or not session(context,state.material):
        if scene and deck.active(context):
            workspace.sync(context)
        return
    mat = state.material
    if context.mode == "PAINT_TEXTURE" and mat.spp_ready:
        image = mat.spp_quick_mask if state.quick else current(mat)[0]
        paint = context.tool_settings.image_paint
        if image and (paint.canvas != image or paint.mode != "IMAGE"):
            paint.mode = "IMAGE"
            paint.canvas = image
            deck.entered_paint(context)
    workspace.sync(context)


class SPP_OT_target(bpy.types.Operator):
    bl_idname = "spp.target"
    bl_label = "Select Layer or Mask"
    bl_options = {"UNDO", "INTERNAL"}
    index: IntProperty(default=-1, options={"SKIP_SAVE"})
    item: IntProperty(default=-1, options={"SKIP_SAVE"})
    part: EnumProperty(items=TARGETS, options={"SKIP_SAVE"})
    paint: BoolProperty(default=True, options={"SKIP_SAVE"})
    preview: BoolProperty(default=False, options={"SKIP_SAVE"})
    toggle: BoolProperty(default=False, options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        return bool(ob and ob.type == "MESH" and ob.active_material and ob.active_material.spp_ready
                    and context.mode in {"OBJECT", "PAINT_TEXTURE"})

    @classmethod
    def description(cls, context, props):
        if props.part == "MASK":
            return "Paint this mask. Alt-click to view it alone. Shift-click to disable or enable it"
        if props.part == "EFFECT":
            return "Select this mask effect and paint it when it has an independent canvas"
        return "Select or paint this layer. Ctrl-click to mark several siblings, Shift-click to mark a range"

    def invoke(self, context, event):
        from . import stack_tools
        mat = context.active_object.active_material
        if self.part == "CONTENT" and self.index >= 0 and (event.ctrl or event.shift):
            try:
                stack_tools.mark(mat, self.index, event.shift)
            except ValueError as exc:
                self.report({"WARNING"}, str(exc))
                return {"CANCELLED"}
            return {"FINISHED"}
        if self.index >= 0 and not (event.shift or event.alt):
            stack_tools.clear_marks(mat)
        if self.part == "MASK":
            self.preview = event.alt
            self.toggle = event.shift and not event.alt
        return self.execute(context)

    def execute(self, context):
        mat = context.active_object.active_material
        i = mat.spp_index if self.index < 0 else self.index
        if not 0 <= i < len(mat.spp_layers):
            return {"CANCELLED"}
        if self.toggle:
            layer = mat.spp_layers[i]
            if not layer.mask:
                return {"CANCELLED"}
            layer.use_mask = not layer.use_mask
            return {"FINISHED"}
        try:
            select(context, mat, i, self.part, self.paint and not self.preview, self.preview, self.item)
            from .studio import focus
            focus(context, "MASK" if self.part in {"MASK", "EFFECT"} else "LAYER")
        except (ValueError, RuntimeError) as exc:
            self.report({"WARNING"}, str(exc)[:180])
            return {"CANCELLED"}
        return {"FINISHED"}
