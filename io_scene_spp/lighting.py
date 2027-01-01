"""An editable approximation of environment lighting on a folder's base color."""
import math
import bpy
from bpy.props import EnumProperty

from . import graph, mesh_bake


def data(mat, mesh, slot, size, generated=None):
    """Prefer baked object normals and AO. The fallback uses geometry, never the color cache."""
    ref = {item.usage: item.image for item in mat.spp_mesh_maps if item.image}
    image = ref.get(3)
    size = min(size, 1024)
    if not image:
        image = generated.get(size) if generated is not None else None
        if not image:
            px = mesh_bake.bake(mesh, slot, size, {3})[3]
            px[px[:, :, 3] == 0, :3] = (.5, 1., .5)
            image = graph.packed(mat.spp_set + " • Lighting normals", px)
            if generated is not None:
                generated[size] = image
    return image, ref.get(1)


def from_source(mat, target, layer, size, values, notes):
    if not hasattr(target, "light_maps"):
        target.light_maps = {}
    try:
        layer.light_normals, layer.light_ao = data(mat, target.mesh, target.slot, size, target.light_maps)
    except ValueError:
        notes.append("Lighting needs UVs or object normals")
        return
    layer.light_amount = 1
    # Only the neutral orientation was observed in the test files.
    layer.light_yaw = float(values[0]) * math.tau
    layer.light_tilt = float(values[1]) * math.pi
    layer.light_exposure = float(values[2])
    layer.light_occlusion = float(values[3])
    notes.append("Approximate environment lighting")


def filter_color(layer, p, x, base, add, link):
    if layer.adjust:
        hsv = add("HueSaturation", p+"adjust", x-370, 2760, "Folder color")
        link(base, hsv.inputs["Color"])
        base = hsv.outputs[0]
    if not layer.light_normals:
        return base

    def node(kind, label, dx, y):
        return add(kind, p+"light "+label, x + dx, y, label)

    tex = node("TexImage", "normals", -920, 3360)
    tex.image = layer.light_normals
    unpack = node("VectorMath", "decode", -660, 3360)
    unpack.operation = "MULTIPLY_ADD"
    unpack.inputs[1].default_value = (2.,)*3
    unpack.inputs[2].default_value = (-1.,)*3
    link(tex.outputs[0], unpack.inputs[0])
    unit = node("VectorMath", "normalize", -450, 3360)
    unit.operation = "NORMALIZE"
    link(unpack.outputs[0], unit.inputs[0])
    angle = node("VectorMath", "angle", -260, 3370)
    angle.operation = "DOT_PRODUCT"
    link(unit.outputs[0], angle.inputs[0])
    shade = node("Math", "diffuse", -50, 3370)
    shade.operation = "MULTIPLY_ADD"
    shade.inputs[1].default_value = .31
    shade.inputs[2].default_value = .74
    link(angle.outputs["Value"], shade.inputs[0])
    lit = node("VectorMath", "reflectance", -150, 3030)
    lit.operation = "MULTIPLY_ADD"
    link(base, lit.inputs[0])
    link(shade.outputs[0], lit.inputs[1])
    color = lit.outputs[0]
    if layer.light_ao:
        ao = node("TexImage", "ambient occlusion", -710, 3030)
        ao.image = layer.light_ao
        occlude = node("MixRGB", "occlusion", -440, 3030)
        occlude.blend_type = "MULTIPLY"
        link(color, occlude.inputs[1])
        link(ao.outputs[0], occlude.inputs[2])
        color = occlude.outputs[0]
    exposure = node("VectorMath", "exposure", 90, 3030)
    exposure.operation = "SCALE"
    link(color, exposure.inputs[0])
    result = node("MixRGB", "amount", 290, 3030)
    link(base, result.inputs[1])
    link(exposure.outputs[0], result.inputs[2])
    return result.outputs[0]


def update(nodes, p, layer):
    if not layer.light_normals:
        return
    angle = nodes.get(p+"light angle")
    if not angle:
        return
    yaw = layer.light_yaw - .85
    tilt = layer.light_tilt + .83
    c = math.cos(tilt)
    angle.inputs[1].default_value = (c*math.sin(yaw), math.sin(tilt), c*math.cos(yaw))
    nodes[p+"light reflectance"].inputs[2].default_value = (layer.light_reflection,)*3
    nodes[p+"light exposure"].inputs["Scale"].default_value = 2.**layer.light_exposure
    nodes[p+"light amount"].inputs[0].default_value = layer.light_amount if layer.light_enable else 0
    occlusion = nodes.get(p+"light occlusion")
    if occlusion:
        occlusion.inputs[0].default_value = layer.light_occlusion


def draw(layout, layer):
    if not layer.folder:
        return
    layout.prop(layer, "adjust", text="Adjust folder color")
    if layer.adjust:
        for key in ("hue", "saturation", "value"):
            layout.prop(layer, key, slider=True)
    if not layer.light_normals:
        layout.operator("spp.folder_light", text="Add baked lighting", icon="LIGHT_SUN")
        return
    row = layout.row(align=True)
    row.prop(layer, "light_enable", text="Baked lighting", toggle=True, icon="LIGHT_SUN")
    row.operator("spp.folder_light", text="", icon="FILE_REFRESH").action = "REFRESH"
    row.operator("spp.folder_light", text="", icon="X").action = "REMOVE"
    if layer.light_enable:
        layout.prop(layer, "light_amount", slider=True)
        layout.prop(layer, "light_exposure")
        row = layout.row(align=True)
        row.prop(layer, "light_yaw")
        row.prop(layer, "light_tilt")
        layout.prop(layer, "light_reflection", slider=True)
        if layer.light_ao:
            layout.prop(layer, "light_occlusion", slider=True)
        layout.label(text="Included in Base Color export", icon="INFO")


class SPP_OT_folder_light(bpy.types.Operator):
    bl_idname = "spp.folder_light"
    bl_label = "Baked Lighting"
    bl_options = {"UNDO"}
    bl_description = "Approximate lighting using UV object normals and optional AO. Use the folder switch to disable"
    action: EnumProperty(items=[("ADD","Add light",""), ("REFRESH","Refresh maps",""),
                                ("REMOVE","Remove effect","")], options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        mat = ob.active_material if ob and ob.type == "MESH" else None
        layer = graph.selected(mat) if mat and mat.spp_ready else None
        return bool(layer and layer.folder and context.mode == "OBJECT")

    @classmethod
    def description(cls, context, props):
        if props.action == "REMOVE":
            return "Remove lighting without changing the folder contents"
        if props.action == "REFRESH":
            return "Use the most recent object normal and AO maps, or regenerate normals from this object"
        return cls.bl_description

    def execute(self, context):
        ob = context.active_object
        mat = ob.active_material
        layer = graph.selected(mat)
        refs = (None, None)
        try:
            if self.action != "REMOVE":
                refs = data(mat, ob.data, ob.active_material_index, int(mat.spp_size))
        except (ValueError, RuntimeError) as exc:
            self.report({"WARNING"}, str(exc)[:180])
            return {"CANCELLED"}
        mat.spp_ready = False
        try:
            layer.light_normals, layer.light_ao = refs
            layer.light_enable = True
        finally:
            mat.spp_ready = True
        graph.build(mat)
        return {"FINISHED"}
