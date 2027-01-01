"""A temporary paint limit per texture set. Red marks the protected pixels."""
import bpy
from bpy.props import EnumProperty

from . import channels, graph, mask_tools, paint_history, patterns, projection, stencils, targets, workspace

ACTIONS = [("EDIT", "Quick Mask", "Paint a temporary grayscale limit. Black protects and white permits strokes"),
           ("INVERT", "Invert quick mask", "Reverse protected and paintable regions"),
           ("CLEAR", "Clear quick mask", "Remove this temporary paint limit"),
           ("TO_LAYER", "Apply to mask", "Copy the quick mask into a layer mask as an editable step"),
           ("FROM_LAYER", "From mask", "Use a copy of the selected layer mask as this set’s temporary limit")]


def overlay(tree, mat, surface):
    """Preview only. None of these nodes are connected to a material output tap."""
    for old in [n for n in tree.nodes if n.name.startswith("SPP quick ") and n.get("spp_mixer")]:
        tree.nodes.remove(old)
    if not mat.spp_edit_quick or not mat.spp_quick_mask:
        return surface
    def add(kind, name, x, y):
        node = graph.node(tree, kind, "SPP quick " + name, x, y)
        node["spp_mixer"] = True
        node.select = False
        return node
    source = add("TexImage", "mask", -460, 980)
    source.image = mat.spp_quick_mask
    invert = add("Math", "coverage", -160, 980)
    invert.operation = "MULTIPLY_ADD"
    invert.inputs[1].default_value = -.65
    invert.inputs[2].default_value = .65
    tint = add("Emission", "protected", -155, 700)
    tint.inputs[0].default_value = (.95, .018, .025, 1)
    result = add("MixShader", "overlay", 180, 720)
    tree.links.new(source.outputs[0], invert.inputs[0])
    tree.links.new(invert.outputs[0], result.inputs[0])
    tree.links.new(surface.outputs[0], result.inputs[1])
    tree.links.new(tint.outputs[0], result.inputs[2])
    return result


def stop_edit(context):
    state = context.scene.spp_paint
    if state.quick:
        state.quick = False
        if state.material:
            state.material.spp_edit_quick = False
        paint_history.restore_colors(context.scene)


def limit(context, mat):
    """Clip with a frozen copy so that editing the image cannot change a stroke midway."""
    if not mat.spp_quick_mask or not targets.session(context, mat):
        return
    stencils.activate(context, projection.rgba(mat.spp_quick_mask)[:, :, 0])
    context.scene.spp_clip.quick = True


def begin(context, mat):
    from .tools import ensure_canvas, end_eraser
    ensure_canvas(context, mat)
    if not mat.spp_quick_mask:
        mat.spp_quick_mask = graph.make_image(mat.spp_set + " • Quick Mask", int(mat.spp_size), 1)
    end_eraser(context)
    stencils.clear(context.scene)
    settings = context.tool_settings.image_paint
    settings.canvas = mat.spp_quick_mask
    paint_history.stroke_color(context.scene, False)
    context.scene.spp_paint.quick = True
    mat.spp_edit_quick = True
    workspace.sync(context)


def apply(context, mat, clear=False):
    state = context.scene.spp_paint
    if clear:
        if context.scene.spp_clip.quick:
            stencils.clear(context.scene)
        mat.spp_quick_mask = None
    if state.quick and state.material == mat:
        stop_edit(context)
        targets.connect(context, mat, strict=False)
    elif not clear and context.mode == "PAINT_TEXTURE":
        limit(context, mat)
    workspace.sync(context)


def run(context, mat, action):
    state = context.scene.spp_paint
    if action == "EDIT":
        if state.quick:
            apply(context, mat)
        else:
            begin(context, mat)
        return
    if action == "CLEAR":
        apply(context, mat, clear=True)
        return
    layer = graph.selected(mat)
    if action == "FROM_LAYER":
        if not layer or not layer.mask:
            raise ValueError("Choose a layer mask first")
        a = mask_tools.coverage(layer)
        mat.spp_quick_mask = graph.packed("Quick Mask", patterns.mask_pixels(1-a if layer.invert else a))
        if state.quick:
            context.tool_settings.image_paint.canvas = mat.spp_quick_mask
            graph.mask_preview(mat, context)
        else:
            limit(context, mat)
        workspace.sync(context)
        return
    if not mat.spp_quick_mask:
        raise ValueError("Start a quick mask first")
    if action == "TO_LAYER":
        if not layer:
            raise ValueError("Choose a layer or folder first")
        from .ui import end_paint
        end_paint(context)
        mask_tools.add_mask(mat, layer, channels.duplicate_image(mat.spp_quick_mask), "Quick Mask", "MULTIPLY")
        mat.spp_quick_mask = None
        targets.select(context, mat, mat.spp_index, "MASK")
    elif action == "INVERT":
        a = projection.rgba(mat.spp_quick_mask)[:, :, 0]
        mat.spp_quick_mask = graph.packed(mat.spp_set + " • Quick Mask", patterns.mask_pixels(1-a))
        if state.quick:
            context.tool_settings.image_paint.canvas = mat.spp_quick_mask
            graph.mask_preview(mat, context)
        else:
            limit(context, mat)
        workspace.sync(context)


class SPP_OT_quick_mask(bpy.types.Operator):
    bl_idname = "spp.quick_mask"
    bl_label = "Quick Mask"
    bl_options = {"UNDO"}
    action: EnumProperty(items=ACTIONS, options={"SKIP_SAVE"})

    @classmethod
    def description(cls, context, props):
        return next(desc for k, label, desc in ACTIONS if k == props.action)

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return bool(obj and obj.type == "MESH" and obj.active_material and obj.active_material.spp_ready
                    and context.mode in {"OBJECT", "PAINT_TEXTURE"})

    def execute(self, context):
        try:
            run(context, context.active_object.active_material, self.action)
        except (ValueError, RuntimeError) as exc:
            self.report({"WARNING"}, str(exc)[:170])
            return {"CANCELLED"}
        return {"FINISHED"}


def draw(layout, context, mat):
    editing = context.scene.spp_paint.quick
    row = layout.row(align=True)
    row.operator("spp.quick_mask", text="Use mask" if editing else "Quick mask", icon="MOD_MASK",
                 depress=editing).action = "EDIT"
    if mat.spp_quick_mask:
        row.operator("spp.quick_mask", text="Invert").action = "INVERT"
        row.operator("spp.quick_mask", text="Clear", icon="X").action = "CLEAR"
        if editing:
            layout.label(text="Paint black to protect • white to allow", icon="INFO")
        elif context.scene.spp_clip.quick:
            layout.label(text="Quick mask limits brush strokes", icon="MOD_MASK")
