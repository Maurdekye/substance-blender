"""Texture set selection, viewport-only visibility and UV coverage diagnostics."""
import bpy
import numpy as np
from bpy_extras import view3d_utils as views
from bpy.props import EnumProperty, IntProperty
from . import graph, workspace, targets

_TAG = "_spp_texture_set_view"


def modifier(obj):
    return next((m for m in obj.modifiers if m.type == "NODES" and m.node_group
                 and m.node_group.get(_TAG) == 1), None)


def state(obj):
    mod = modifier(obj)
    if not mod:
        return set(), -1
    return set(mod.node_group.get("_spp_hidden", ())), mod.node_group.get("_spp_solo", -1)


def visible(obj, slot):
    hidden, solo = state(obj)
    return slot == solo if solo >= 0 else slot not in hidden


def visibility(obj, hidden=(), solo=-1):
    """Do not mutate shared materials, face assignments, edit mode or final renders."""
    if not obj.is_editable:
        raise ValueError("Choose a local editable object")
    n = len(obj.material_slots)
    hidden = sorted(set(i for i in hidden if 0 <= i < n))
    solo = solo if 0 <= solo < n else -1
    old = modifier(obj)
    prior = old.node_group if old else None
    if not hidden and solo < 0:
        if old:
            obj.modifiers.remove(old)
            if not prior.users:
                bpy.data.node_groups.remove(prior)
        return
    if len(hidden) > 256 and solo < 0:
        raise ValueError("Use Solo on objects with more than 256 hidden slots")
    tree = bpy.data.node_groups.new("Painter • Texture Set Visibility", "GeometryNodeTree")
    try:
        tree[_TAG] = 1
        if hidden:
            tree["_spp_hidden"] = hidden
        tree["_spp_solo"] = solo
        for io in ("INPUT", "OUTPUT"):
            tree.interface.new_socket(name="Geometry", in_out=io, socket_type="NodeSocketGeometry")
        a = tree.nodes.new("NodeGroupInput")
        b = tree.nodes.new("NodeGroupOutput")
        index = tree.nodes.new("GeometryNodeInputMaterialIndex")
        delete = tree.nodes.new("GeometryNodeDeleteGeometry")
        delete.domain = "FACE"
        delete.mode = "ALL"
        index.location = (-650, -180)
        a.location = (-400, 90)
        delete.location = (120, 90)
        b.location = (390, 90)
        link = tree.links.new
        link(a.outputs[0], delete.inputs["Geometry"])
        link(delete.outputs[0], b.inputs[0])
        selected = None
        for j, value in enumerate([solo] if solo >= 0 else hidden):
            test = tree.nodes.new("FunctionNodeCompare")
            test.data_type = "INT"
            test.operation = "NOT_EQUAL" if solo >= 0 else "EQUAL"
            test.location = (-400, -160 - j * 200)
            link(index.outputs[0], next(i for i in test.inputs if i.enabled and i.name == "A"))
            next(i for i in test.inputs if i.enabled and i.name == "B").default_value = value
            if selected is None:
                selected = test.outputs[0]
            else:
                combine = tree.nodes.new("FunctionNodeBooleanMath")
                combine.operation = "OR"
                combine.location = (-160, -160 - j * 200)
                link(selected, combine.inputs[0])
                link(test.outputs[0], combine.inputs[1])
                selected = combine.outputs[0]
        link(selected, delete.inputs["Selection"])
        mod = old or obj.modifiers.new("Painter • View sets", "NODES")
        mod.show_render = False
        mod.show_in_editmode = False
        mod.node_group = tree
        if prior and not prior.users:
            bpy.data.node_groups.remove(prior)
    except Exception:
        if not tree.users:
            bpy.data.node_groups.remove(tree)
        raise


def uv_audit(obj):
    """Record a per-slot warning at import. An explicit refresh rechecks edited UVs."""
    mesh = obj.data
    if not mesh.uv_layers.active:
        obj["_spp_bad_uv"] = list(range(len(obj.material_slots)))
        return set(range(len(obj.material_slots)))
    mesh.calc_loop_triangles()
    triangles = mesh.loop_triangles
    loops = np.empty((len(triangles), 3), np.int32)
    triangles.foreach_get("loops", loops.ravel())
    polys = np.empty(len(triangles), np.int32)
    triangles.foreach_get("polygon_index", polys)
    slots = np.empty(len(mesh.polygons), np.int32)
    mesh.polygons.foreach_get("material_index", slots)
    coords = np.empty((len(mesh.loops), 2), np.float32)
    mesh.uv_layers.active.uv.foreach_get("vector", coords.ravel())
    u, v, w = coords[loops].transpose(1, 0, 2)
    a = v - u
    b = w - u
    area = np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0])
    available = slots[polys]
    bad = set(map(int, available)) - set(map(int, available[np.isfinite(area) & (area > 1e-14)]))
    if bad:
        obj["_spp_bad_uv"] = sorted(bad)
    elif "_spp_bad_uv" in obj:
        del obj["_spp_bad_uv"]
    return bad


def choose(context, obj, i):
    from .ui import end_paint
    if not 0 <= i < len(obj.material_slots):
        raise ValueError("That texture set no longer exists")
    old = context.active_object
    painting = context.mode == "PAINT_TEXTURE"
    if painting or context.scene.spp_paint.owner:
        end_paint(context)
    if old != obj:
        if not obj.visible_get(view_layer=context.view_layer) or obj.hide_select:
            raise ValueError("This part is not selectable")
        for part in context.selected_objects:
            part.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj
    obj.active_material_index = i
    mat = obj.active_material
    hidden, solo = state(obj)
    if solo >= 0 and solo != i:
        visibility(obj, hidden, i)
    elif solo < 0 and i in hidden:
        visibility(obj, hidden - {i})
    if mat and mat.spp_ready and painting and targets.current(mat)[0]:
        targets.select(context, mat, mat.spp_index, mat.spp_target, True)
    elif painting and mat and mat.spp_ready and not mat.spp_layers:
        from . import deck
        if deck.active(context):
            deck.start(context, undo=False)
    workspace.sync(context)


def pick_at(context, xy):
    if not context.area or context.area.type != "VIEW_3D" or not context.region_data:
        raise ValueError("Pick a texture set in the 3D view")
    r, rv = context.region, context.region_data
    origin = views.region_2d_to_origin_3d(r, rv, xy)
    direction = views.region_2d_to_vector_3d(r, rv, xy)
    depsgraph = context.evaluated_depsgraph_get()
    hit, point, _, face, obj, matrix = context.scene.ray_cast(depsgraph, origin, direction)
    if not hit or not obj or obj.type != "MESH" or face < 0:
        raise ValueError("Point at a mesh with a texture set")
    # A ray hit from scene.ray_cast may carry the original polygon ID. Recast
    # against the evaluated mesh's triangles for the visible material slot.
    from mathutils.bvhtree import BVHTree
    mesh = obj.evaluated_get(depsgraph).data
    verts = [v.co for v in mesh.vertices]
    tree = BVHTree.FromPolygons(verts, [p.vertices[:] for p in mesh.polygons])
    nearest = tree.find_nearest(matrix.inverted() @ point)
    if nearest[2] is None:
        raise ValueError("No texture set at that point")
    slot = mesh.polygons[nearest[2]].material_index
    if slot >= len(obj.material_slots) or not obj.material_slots[slot].material:
        raise ValueError("This face has no material")
    if not obj.material_slots[slot].material.spp_ready:
        raise ValueError("This face has no Painter material")
    choose(context, obj, slot)


class SPP_OT_set(bpy.types.Operator):
    bl_idname = "spp.texture_set"
    bl_label = "Texture Set"
    bl_options = {"UNDO"}
    action: EnumProperty(items=[("SELECT", "Select", "Work on this set"),
                                ("VISIBLE", "Toggle visibility", "Hide or show these faces in the viewport"),
                                ("SOLO", "Isolate texture set", "Show only this set, then restore the previous visibility"),
                                ("ALL", "Show all sets", "Remove the temporary viewport visibility modifier"),
                                ("CHECK", "Check UVs", "Find material slots with no UV surface area")],
                         options={"SKIP_SAVE"})
    slot: IntProperty(default=-1, options={"SKIP_SAVE"})

    @classmethod
    def description(cls, context, props):
        return cls.bl_rna.properties["action"].enum_items[props.action].description

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return bool(obj and obj.type == "MESH" and context.mode in {"OBJECT", "PAINT_TEXTURE"})

    def invoke(self, context, event):
        if self.action == "VISIBLE" and event.alt:
            self.action = "SOLO"
        return self.execute(context)

    def execute(self, context):
        obj = context.active_object
        i = self.slot if self.slot >= 0 else obj.active_material_index
        if i >= len(obj.material_slots):
            return {"CANCELLED"}
        try:
            hidden, solo = state(obj)
            if self.action == "CHECK":
                count = len(uv_audit(obj))
                self.report({"WARNING"} if count else {"INFO"},
                            f"{count} texture sets without usable UV area" if count else "UV area found on all used slots")
            elif self.action == "SELECT":
                choose(context, obj, i)
            elif self.action == "SOLO":
                was_solo = solo == i
                if obj.active_material_index != i:
                    choose(context, obj, i)
                visibility(obj, hidden, -1 if was_solo else i)
            elif self.action == "ALL":
                visibility(obj)
            else:
                if i == obj.active_material_index and context.mode == "PAINT_TEXTURE" and visible(obj, i):
                    from .ui import end_paint
                    end_paint(context)
                if solo >= 0:
                    hidden = set(range(len(obj.material_slots))) - {solo}
                visibility(obj, hidden ^ {i})
        except (ValueError, RuntimeError) as exc:
            self.report({"WARNING"}, str(exc)[:180])
            return {"CANCELLED"}
        return {"FINISHED"}


class SPP_UL_sets(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        mat = item.material
        name = (mat.spp_set or mat.name) if mat and mat.spp_ready else item.name or "Empty"
        shown = visible(data, index)
        row = layout.row(align=True)
        row.operator_context = "INVOKE_DEFAULT"
        op = row.operator("spp.texture_set", text="", icon="HIDE_OFF" if shown else "HIDE_ON", emboss=False)
        op.action = "VISIBLE"
        op.slot = index
        name_row = row.row(align=True)
        name_row.active = shown
        name_row.alignment = "LEFT"
        icon = "ERROR" if index in data.get("_spp_bad_uv", ()) else "MATERIAL" if mat and mat.spp_ready else "DOT"
        op = name_row.operator("spp.texture_set", text=name, icon=icon, emboss=False)
        op.action = "SELECT"
        op.slot = index
        if mat and mat.spp_ready:
            row.label(text=str(len(mat.spp_layers)), icon="RENDERLAYERS")


def draw(layout, obj):
    if not obj or obj.type != "MESH":
        return
    n = len(obj.material_slots)
    if not n:
        return
    hidden, solo = state(obj)
    i = obj.active_material_index
    mat = obj.active_material
    bar = layout.row(align=True)
    if n > 1:
        bar.prop(obj, "spp_show_sets", text="Texture Set List", emboss=False,
                 icon="TRIA_DOWN" if obj.spp_show_sets else "TRIA_RIGHT")
        bar.operator("spp.texture_set", text="Solo", icon="SOLO_ON" if solo >= 0 else "SOLO_OFF",
                     depress=solo >= 0).action = "SOLO"
    else:
        bar.label(text=(mat.spp_set or mat.name) if mat else "Empty set", icon="MATERIAL")
    if hidden or solo >= 0:
        bar.operator("spp.texture_set", text="Show all", icon="HIDE_OFF").action = "ALL"
    if n > 1 and obj.spp_show_sets:
        layout.template_list("SPP_UL_sets", "paint", obj, "material_slots", obj, "spp_set_index",
                             rows=min(3, n), maxrows=6)
    elif n > 1:
        layout.label(text=(mat.spp_set or mat.name) if mat else "Empty slot", icon="MATERIAL")
    if i in obj.get("_spp_bad_uv", ()):
        row = layout.row(align=True)
        row.alert = True
        row.label(text="No surface area in UVs", icon="ERROR")
        row.operator("spp.texture_set", text="", icon="FILE_REFRESH").action = "CHECK"
    if not visible(obj, i):
        layout.operator("spp.texture_set", text="Show active set", icon="HIDE_ON").action = "VISIBLE"


def get_index(obj):
    return int(obj.active_material_index)


def set_index(obj, value):
    if obj.active_material_index == value or not 0 <= value < len(obj.material_slots):
        return
    ctx = bpy.context
    if obj == ctx.active_object and ctx.mode in {"OBJECT", "PAINT_TEXTURE"}:
        try:
            choose(ctx, obj, value)
        except (RuntimeError, ValueError) as exc:
            print("Could not select Painter set:", exc)
